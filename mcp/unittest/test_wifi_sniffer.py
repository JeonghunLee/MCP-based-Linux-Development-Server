"""The bytes of the Wi-Fi sniffer. All addresses and names are made up."""

import shutil
import subprocess
from pathlib import Path

import pytest

PYTEST = Path(__file__).resolve().parents[1] / "pytest"
BOARD, OTHER = bytes.fromhex("020000000001"), bytes.fromhex("020000000002")


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(PYTEST))
    from test_equipments.wifi_sniffer import frames

    return frames


def record(module, content, *, magic=None, extra=0):
    prefix = module.PREFIX.pack(module.MAGIC if magic is None else magic, 7, 500_000, 6, -40, len(content))
    return module.START.pack(module.SYNC, len(prefix) + len(content) + extra) + prefix + content


def data_frame(sender, receiver, content=b"secret"):
    return b"\x08\x08\x00\x00" + receiver + sender + receiver + b"\x10\x00" + content


def test_every_way_to_cut_the_bytes(module):
    content = data_frame(BOARD, OTHER)
    data = b"\x00\xef\xbe" + record(module, content) + record(module, b"\xd4\x00\x00\x00" + BOARD) + record(module, b"")
    for size in range(1, len(data) + 1):
        reader = module.FrameReader()
        frames = [frame for start in range(0, len(data), size) for frame in reader.feed(data[start : start + size])]
        assert [frame.content for frame in frames] == [content, b"\xd4\x00\x00\x00" + BOARD, b""], size
        assert reader.skipped == 3
    first, ack, empty = frames
    assert (first.seconds, first.channel, first.signal, first.kind, first.repeated, first.sender) == (7.5, 6, -40, "data", True, BOARD)
    assert (ack.kind, ack.sender, empty.kind, empty.sender, empty.repeated) == ("control", b"", "empty", b"", False)


def test_damaged_records_do_not_hide_the_next_one(module):
    good = record(module, data_frame(BOARD, OTHER))
    for bad in (record(module, b"x" * 9, magic=1), record(module, b"x" * 9, extra=1), record(module, b"x" * 5000), good[:30]):
        reader = module.FrameReader()
        assert len(reader.feed(bad + good + good)) >= 1 and reader.skipped > 0


def test_nothing_of_other_devices_is_kept(module):
    reader = module.FrameReader()
    everyone = b"\xff" * 6
    contents = [data_frame(BOARD, OTHER), data_frame(OTHER, BOARD), data_frame(BOARD, everyone), b"\xd4\x00\x00\x00" + BOARD]
    kept = module.frames_of(reader.feed(b"".join(record(module, content) for content in contents)), BOARD)
    assert [frame.length for frame in kept] == [30, 30] and all(len(frame.content) == 24 for frame in kept)
    recording = module.pcap(kept)
    assert OTHER not in recording and b"secret" not in recording and recording.count(everyone) == 2


@pytest.mark.skipif(not shutil.which("tcpdump"), reason="tcpdump is missing")
def test_tcpdump_reads_the_recording(module, tmp_path):
    frames = module.frames_of(module.FrameReader().feed(record(module, data_frame(BOARD, OTHER))), BOARD)
    path = tmp_path / "board.pcap"
    path.write_bytes(module.pcap(frames))
    result = subprocess.run(["tcpdump", "-e", "-n", "-r", str(path)], capture_output=True, text=True)
    assert result.returncode == 0 and "IEEE802_11" in result.stderr and "02:00:00:00:00:01" in result.stdout, result


def test_a_real_sniffer_is_found_by_its_usb_id(module, tmp_path, monkeypatch):
    import serial
    from serial.tools import list_ports
    from test_equipments.wifi_sniffer.hil import HILWiFiSniffer, hil_wifi_sniffer

    config = tmp_path / "devices.toml"
    config.write_text("")
    (tmp_path / "pytest.test_equipments.wifi_sniffer.toml").write_text('[equipment.wifi-sniffer]\nusb_id = "303a:4001"\n')
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(config))
    monkeypatch.setattr(hil_wifi_sniffer, "OLD_FRAMES", 0.05)
    good = record(module, data_frame(BOARD, OTHER))

    class Port:
        def __init__(self, device, **_):
            assert device == "/dev/ttyACM0"
            self.parts = [good[20:]]  # an old frame of which the beginning was lost

        def read(self, _):
            return self.parts.pop() if self.parts else b""

        def close(self):
            pass

    ports = [type("P", (), {"device": "/dev/ttyACM0", "vid": 0x303A, "pid": 0x4001, "serial_number": "x"})]
    monkeypatch.setattr(list_ports, "comports", lambda: ports + [type("P", (), {"device": "/dev/ttyS0", "vid": None, "pid": None, "serial_number": None})])
    monkeypatch.setattr(serial, "Serial", Port)
    sniffer = HILWiFiSniffer()
    sniffer.connect()
    assert sniffer.reader.skipped == 0
    sniffer._port.parts = [good]
    assert len(sniffer.listen(0.05)) == 1
    sniffer.disconnect()
    ports.clear()
    with pytest.raises(RuntimeError, match="not 0. Is its port USB connected"):
        HILWiFiSniffer().connect()
