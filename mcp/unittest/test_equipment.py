"""The Equipment MCP with a Digilent device and an SCPI power supply, both without hardware."""

import asyncio
import csv
import os
import shutil
import socketserver
import struct
import subprocess
import threading
from pathlib import Path
from xml.etree import ElementTree

import pytest

from main_mcp.config import ToolError, load_config
from sub_mcp.equipment.capture_files import important_part
from sub_mcp.equipment.digilent import describe

pytestmark = pytest.mark.skipif(not shutil.which("gcc") and "CI" not in os.environ, reason="not installed: gcc")


class Supply(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            command = line.decode().strip()
            self.server.commands.append(command)
            answers = {"SYST:ERR?": "0,No error", "MEAS:VOLT?": "+5.01E+00", "MEAS:CURR?": "0.25"}
            if command in answers:
                self.wfile.write(answers[command].encode() + b"\n")


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    folder = tmp_path_factory.mktemp("sdk")
    source = Path(__file__).with_name("fake_dwf.c")
    subprocess.run(["gcc", "-shared", "-fPIC", "-o", folder / "libdwf.so", source, "-lm"], check=True)
    return folder


@pytest.fixture
def bench(tmp_path, connect, library, monkeypatch):
    """Returns the folder that controls the fake device, and the commands that the power supply got."""
    supply = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Supply)
    supply.daemon_threads, supply.commands = True, []
    threading.Thread(target=supply.serve_forever, daemon=True).start()
    path = tmp_path / "devices.toml"
    path.write_text(
        f'result_dir = "{tmp_path}/result"\n{path.read_text()}\n[devices.scope]\ndigilent = "auto"\n'
        f'[devices.second]\ndigilent = "TEST1"\n[devices.psu]\nscpi = "127.0.0.1:{supply.server_address[1]}"\n'
    )
    # The Main MCP of the test gives its environment to the Equipment MCP.
    monkeypatch.setenv("LD_LIBRARY_PATH", str(library))
    monkeypatch.setenv("FAKE_DWF", str(tmp_path))
    yield tmp_path, supply.commands
    supply.shutdown()
    supply.server_close()


async def ok(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


async def refused(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert result.is_error, result.structured_content
    return result.content[0].text


def read_mat(path):
    """Read a MAT-file of level 4, as its description says."""
    data, position, variables = Path(path).read_bytes(), 0, {}
    while position < len(data):
        kind, rows, columns, imaginary, length = struct.unpack_from("<5i", data, position)
        assert (kind, columns, imaginary) == (0, 1, 0)
        position += 20
        name = data[position : position + length - 1].decode()
        variables[name] = list(struct.unpack_from(f"<{rows}d", data, position + length))
        position += length + 8 * rows
    return variables


def test_measure_and_capture(connect, bench, main_mcp):
    folder, _ = bench

    async def scenario():
        async with connect("claude") as client:
            assert "not locked" in await refused(client, "measure_voltage", device="scope")
            assert not (folder / "calls").exists()
            await ok(client, "lock_device", device="scope", purpose="test")
            assert not (folder / "calls").exists()  # a lock alone does not touch the device
            voltage = await ok(client, "measure_voltage", device="scope")
            assert voltage == {"volts": 3.3, "minimum": 3.3, "maximum": 3.3, "out_of_range": False}
            assert main_mcp.sub_mcps.boards["scope"].process._process.poll() is None

            waveform = await ok(
                client, "capture_waveform", device="scope", channels=[1, 2], trigger_channel=2, trigger_level=1.5
            )
            first, second = waveform["channels"]
            assert first["frequency_hz"] is None and first["mean"] == 3.3
            assert second["frequency_hz"] == 1000 and (second["minimum"], second["maximum"]) == (0, 3)
            with open(waveform["file"], newline="") as file:
                rows = list(csv.reader(file))
            assert rows[0] == ["Time (s)", "Channel 1 (V)", "Channel 2 (V)"] and len(rows) == 8001
            assert rows[1] == ["0", "3.3", "3"]
            picture = ElementTree.parse(waveform["svg"]).getroot()
            assert picture.tag.endswith("svg") and len(picture.findall("{*}polyline")) == 2
            assert "Time (ms)" in Path(waveform["svg"]).read_text()
            variables = read_mat(waveform["mat"])
            assert list(variables) == ["sample_rate_hz", "seconds", "channel_1_volt", "channel_2_volt"]
            assert variables["sample_rate_hz"] == [1_000_000] and variables["seconds"][:2] == [0, 1e-6]
            assert len(variables["channel_2_volt"]) == 8000 and variables["channel_2_volt"][0] == 3

            lines = Path(waveform["vcd"]).read_text().splitlines()
            assert "$var real 64 ! Channel_1_(V) $end" in lines and lines[lines.index("#0") + 1 :][:2] == ["r3.3 !", 'r3 "']
            assert lines[-1] == "#8000000" and lines.count("r3.3 !") == 1  # nanoseconds, and only changes

            small = await ok(client, "capture_waveform", device="scope", range_volts=5)
            assert small["channels"][0]["out_of_range"]
            assert small["svg"] is None and Path(small["mat"]).exists()  # nothing to see in a constant voltage
            assert (folder / "calls").read_text().split("\n") == ["open 0", ""]  # it stays open
            await ok(client, "unlock_device", device="scope")
            assert (folder / "calls").read_text().split("\n") == ["open 0", "close", ""]

    asyncio.run(scenario())
    assert (folder / "sub_mcp" / "equipment" / "scope" / "log.txt").exists() and not (folder / "sub_mcp" / "boards" / "scope").exists()


def test_what_cannot_be_measured(connect, bench):
    folder, _ = bench

    async def scenario():
        async with connect("claude") as client:
            await ok(client, "lock_device", device="scope", purpose="test")
            for name, reason in (("absent", "No Digilent"), ("used", "Another program"), ("two", "Set the serial number")):
                (folder / name).touch()
                assert reason in await refused(client, "measure_voltage", device="scope")
                (folder / name).unlink()
            assert not (folder / "calls").exists()

            for arguments, reason in (
                ({"trigger_level": 1.5, "trigger_timeout_seconds": 0.1}, "no rising edge at 1.5 V"),
                ({"channels": [3]}, "channels 1 to 2"),
                ({"samples": 9000}, "16 to 8192 samples"),
                ({"channels": [1, 1]}, "once"),
                ({"channels": [1], "trigger_channel": 2, "trigger_level": 1}, "one of channels"),
                ({"sample_rate": 10}, "at most 15 seconds"),
            ):
                assert reason in await refused(client, "capture_waveform", device="scope", **arguments)
            assert "Only instruments with scpi" in await refused(client, "measure_current", device="scope")

            (folder / "broken").touch()
            assert "device lost" in await refused(client, "measure_voltage", device="scope")
            (folder / "broken").unlink()
            assert (await ok(client, "measure_voltage", device="scope"))["volts"] == 3.3  # opened again
            assert (folder / "calls").read_text().split() == ["open", "0", "close", "open", "0"]

            await ok(client, "lock_device", device="board-a", purpose="test")
            assert "not an instrument" in await refused(client, "capture_waveform", device="board-a")

    asyncio.run(scenario())


def test_serial_number(connect, bench):
    folder, _ = bench
    (folder / "two").touch()

    async def scenario():
        async with connect("claude") as client:
            await ok(client, "lock_device", device="second", purpose="test")
            await ok(client, "measure_voltage", device="second", channel=2)
            assert (folder / "calls").read_text() == "open 1\n"

    asyncio.run(scenario())


def test_a_power_supply_is_only_measured(connect, bench):
    _, commands = bench

    async def scenario():
        async with connect("claude") as client:
            await ok(client, "lock_device", device="psu", purpose="test")
            assert (await ok(client, "measure_voltage", device="psu", channel=2))["volts"] == 5.01
            assert (await ok(client, "measure_current", device="psu"))["result"] == 0.25

    asyncio.run(scenario())
    assert "INST:NSEL 2" in commands and not any(command.startswith("OUTP") for command in commands)


@pytest.mark.parametrize("entry", ['digilent = "a b"', "digilent = 210321", 'digilent = "auto"\nserial = "/dev/x"'])
def test_wrong_configuration(tmp_path, monkeypatch, entry):
    path = tmp_path / "devices.toml"
    path.write_text(f"[devices.scope]\n{entry}\n")
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(path))
    with pytest.raises(ToolError, match="digilent|Digilent"):
        load_config()


def test_noise_has_no_frequency():
    noise = [0.01 * (-1) ** index for index in range(100)]
    assert describe(1, noise, 1000, 5).frequency_hz is None
    result = describe(1, [2.0, 2.0, 0.0, 0.0] * 25, 1000, 5)
    assert (result.frequency_hz, result.mean, result.rms) == (250, 1, 1.4142)


def test_only_the_important_part_is_drawn():
    def part(*columns, frequencies=(None,)):
        return important_part(list(columns), list(frequencies), 1000, 0.1)

    flat = [3.3 + 0.01 * (index % 2) for index in range(2000)]
    square = [float(index // 50 % 2) for index in range(2000)]
    assert part(flat) is None
    assert part(square, frequencies=(10.0,)) == range(400)  # four periods
    assert part(flat, square, frequencies=(None, 10.0)) == range(400)

    peak = list(flat)
    peak[1500:1504] = [5.0] * 4
    drop = [3.3] * 700 + [0.0] * 1300
    for values, place in ((peak, 1500), (drop, 700), ([3.3] * 1995 + [0.0] * 5, 1995)):
        found = part(values)
        assert len(found) == 200 and place in found and found.stop <= 2000
    assert part([index / 2000 for index in range(2000)]) == range(2000)  # a slow change
    assert len(part([0.0, 1.0] * 8, frequencies=(1.0,))) == 16  # not more than there is
