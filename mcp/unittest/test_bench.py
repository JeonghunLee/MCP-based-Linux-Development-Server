"""The bench of FIXTURE-005 in hil mode, with a power supply on a local port and a fake Logic 2."""

import json
import socketserver
import sys
import textwrap
import threading
from pathlib import Path

import pytest

from test_board_tests import SOURCE, start

sys.path.insert(0, str(SOURCE))

SALEAE = """
import pathlib

class Any:
    def __init__(self, *arguments, **values): self.__dict__.update(values)

class Capture(Any):
    def wait(self, timeout_seconds): pass
    def close(self): pathlib.Path(LOG).open("a").write("capture closed\\n")
    def export_raw_data_csv(self, directory, *, digital_channels, analog_channels):
        if digital_channels:
            rows = ["Time [s],Channel 0", "0.0,0"] + [f"{0.25 + n * 0.0005:.7f},{1 - n % 2}" for n in range(400)] + ["0.6,X"]
            pathlib.Path(directory, "digital.csv").write_text("\\n".join(rows))
        if analog_channels:
            rows = ["Time [s],Channel 1"] + [f"{n / 1000},{min(3.3, n / 10)}" for n in range(100)]
            pathlib.Path(directory, "analog.csv").write_text("\\n".join(rows))

class Manager:
    @classmethod
    def connect(cls, *, address, port, connect_timeout_seconds):
        assert (address, port) == ("127.0.0.1", 10430)
        return cls()
    def get_devices(self, *, include_simulation_devices): return [Any(device_id="F4241")]
    def start_capture(self, *, device_id, device_configuration, capture_configuration): return Capture()
    def close(self): pathlib.Path(LOG).open("a").write("manager closed\\n")

LogicDeviceConfiguration = CaptureConfiguration = TimedCaptureMode = Any
"""


@pytest.fixture
def instrument(tmp_path):
    """A power supply that is also a voltmeter. Each has its own connection."""
    state, log = {"on": True, "amperes": 0.12}, []

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            for line in self.rfile:
                command = line.decode().strip()
                log.append(command)
                if command.startswith("OUTP "):
                    state["on"] = command == "OUTP ON"
                answers = {
                    "SYST:ERR?": '0,"No error"',
                    "MEAS:VOLT?": "3.3" if state["on"] else "0.01",
                    "MEAS:CURR?": str(state["amperes"]) if state["on"] else "0",
                    "MEAS:VOLT:DC?": "+1.80000E+00" if state["on"] else "0",
                }
                if command in answers:
                    self.wfile.write(answers[command].encode() + b"\n")

    class Server(socketserver.ThreadingTCPServer):
        daemon_threads = True

    with Server(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        package = tmp_path / "packages" / "saleae"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("")
        (package / "automation.py").write_text(f"LOG = {str(tmp_path / 'saleae.log')!r}\n" + textwrap.dedent(SALEAE))
        address = f"127.0.0.1:{server.server_address[1]}"
        (tmp_path / "pytest.test_equipments.power_supply.toml").write_text(
            f'[equipment.psu-1]\nscpi = "{address}"\n[equipment.dmm-1]\nscpi = "{address}"\nquery = "MEAS:VOLT:DC?"\n'
        )
        (tmp_path / "pytest.test_equipments.saleae.toml").write_text('[equipment.saleae]\nlogic2 = "127.0.0.1:10430"\ncapture_seconds = 0.5\n')
        yield state, log
        server.shutdown()


BOARD = """
[devices.board-a]
power = { supply = "psu-1", channel = 1, max_current = 0.5 }
[devices.board-a.limits]
"""
ALL = """
voltage = { min = 3.2, max = 3.4 }
current = { min = 0.05, max = 0.3 }
D0_hertz = { min = 990, max = 1010 }
D0_first_edge = { max = 0.3 }
A1_max = { min = 3.2, max = 3.4 }
dmm-1 = { min = 1.7, max = 1.9 }
"""


def bench(tmp_path, monkeypatch, limits, test_id="CT-BENCH-*"):
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "packages"))
    return start(tmp_path, "--test-id", test_id, "--fixture-mode", "hil", devices=BOARD + limits)


def test_all_measurements_with_the_real_controllers(instrument, tmp_path, monkeypatch):
    state, log = instrument
    code, output = bench(tmp_path, monkeypatch, ALL)
    assert code == 0 and "5 passed" in output, output
    result = json.loads((tmp_path / "test" / "CT-BENCH-002.json").read_text())
    assert result["statistics"]["D0_hertz"] == pytest.approx(1000) and result["sub_tests"][0]["capture"]
    assert "INST:NSEL 1" in log and not state["on"]  # off at the end
    closed = (tmp_path / "saleae.log").read_text()
    assert closed.count("capture closed") == 7 and closed.count("manager closed") == 5


def test_only_what_has_limits_runs(instrument, tmp_path, monkeypatch):
    code, output = bench(tmp_path, monkeypatch, "voltage = { min = 3.4 }\n")
    assert code == 1 and "voltage = 3.3 is not from 3.4 to inf" in output
    assert "NOT RUN CT-BENCH-002 needs a limit of board-a in devices.toml: D0_edges" in output and "1 failed" in output


def test_too_much_current_switches_off(instrument, tmp_path, monkeypatch):
    state, log = instrument
    state["amperes"] = 0.9
    code, output = bench(tmp_path, monkeypatch, ALL, "CT-BENCH-001")
    assert code == 1 and "more than max_current = 0.5. Switched off." in output and not state["on"]


def test_exports_of_logic2_that_cannot_be_used(tmp_path):
    from test_equipments.saleae.captures import read_capture

    path = tmp_path / "digital.csv"
    for text, reason in (
        ("Time [s],clock\n0,1\n", "no column 'Channel 0'"),
        ("Time [s],Channel 0\n1,1\n0,0\n", "not in the order"),
        ("Time [s],Channel 0\n0,X\n", "no levels"),
        ("Time [s],Channel 0\nnan,1\n", "instead of a number"),
    ):
        path.write_text(text)
        with pytest.raises(ValueError, match=reason):
            read_capture(tmp_path, [0], [], 1)
    path.write_text("\ufeffTime [s],Channel 0\n0,0\n0.1,1\n0.2,1\n", encoding="utf-8")
    capture = read_capture(tmp_path, [0], [], 1)
    assert capture.metrics() == {"D0_edges": 1, "D0_first_edge": 0.1} and capture.level(0, 0.15) == 1
