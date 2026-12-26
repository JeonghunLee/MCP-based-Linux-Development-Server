"""The tests in mcp/pytest: all of them in mock mode, and what protects real hardware in hil mode."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).parents[1] / "pytest"
FTDI = """
[equipment.ft2232]
usb_id = "0403:6010"
board = "ESP-Prog"
{}
[equipment.ft2232.input_only_pins]
ADBUS2 = "TDO"
"""


def start(tmp_path, *arguments, ftdi="", devices=""):
    config = tmp_path / "devices.toml"
    config.write_text(devices)
    (tmp_path / "pytest.test_equipments.ftdi.toml").write_text(FTDI.format(ftdi))
    clean = {key: value for key, value in os.environ.items() if not key.startswith("PYTEST")}
    command = [sys.executable, "-m", "pytest", "-q", str(SOURCE / "test_cases"), *arguments]
    environment = {**clean, "LNXDEV_MCP_CONFIG": str(config), "RUN_DIR": str(tmp_path)}
    process = subprocess.run(command, cwd=tmp_path, env=environment, capture_output=True, text=True, timeout=90)
    return process.returncode, process.stdout + process.stderr


def test_all_tests_pass_with_mock(tmp_path):
    code, output = start(tmp_path, "--test-id", "CT-*")
    assert code == 0, output
    results = [json.loads(path.read_text()) for path in (tmp_path / "test").glob("*.json")]
    count = sum(path.read_text(encoding="utf-8").count("test_id=") for path in SOURCE.glob("test_cases/test_*.py"))
    assert len(results) == count >= 52 and {(result["status"], result["mode"]) for result in results} == {("PASS", "mock")}
    assert (tmp_path / "test" / "CT-DIGILENT-002-1.svg").read_text().startswith("<svg")
    pattern = (tmp_path / "test" / "CT-DIGILENT-004-1.vcd").read_text()
    assert "$var wire 1 ! DIO_0 $end" in pattern and pattern.count("\n1!") > 30
    result = json.loads((tmp_path / "test" / "CT-DIGILENT-004.json").read_text())
    assert result["sub_tests"] == [
        {"name": "DIO 0", "status": "PASS", "capture": "CT-DIGILENT-004-1.svg", "waveform": "CT-DIGILENT-004-1.vcd"}
    ]


def test_a_group_leaves_out_what_the_settings_do_not_allow(tmp_path):
    arguments = ("--test-id", "CT-FTDI-*", "--fixture-mode", "hil", "--collect-only")
    output = start(tmp_path, *arguments)[1]
    assert "NOT RUN CT-FTDI-012 needs allow_outputs = true" in output and "NOT RUN CT-FTDI-016 needs wires" in output
    assert output.count("::") == 11
    output = start(tmp_path, *arguments, ftdi="allow_outputs = true")[1]
    assert "CT-FTDI-012" not in output and output.count("::") == 15


def test_several_test_ids(tmp_path):
    output = start(tmp_path, "--test-id", "CT-UART-001,CT-THERMAL-*", "--collect-only")[1]
    assert output.count("::") == 6 and "uart_timing" in output


def test_outputs_and_input_only_pins_are_protected(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(SOURCE)
    config = tmp_path / "devices.toml"
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(config))
    pytest.importorskip("usb")
    from test_equipments.ftdi.buses import GPIO
    from test_equipments.ftdi.hil import HILFTDIController
    from test_equipments.ftdi.mock.mock_ftdi import MockMPSSEChannel
    from test_equipments.ftdi.mpsse import MPSSESession

    start(tmp_path, "--collect-only")
    ftdi = HILFTDIController()
    ftdi.channels, ftdi._input_only = ("A", "B"), {"ADBUS2": "TDO", "BDBUS0": "used"}
    with pytest.raises(PermissionError, match="allow_outputs"):
        ftdi._check("FTDI GPIO", "A", 0)
    start(tmp_path, "--collect-only", ftdi="allow_outputs = true")
    ftdi._check("FTDI SPI", "A", 0x0B)
    with pytest.raises(PermissionError, match="input_only_pins"):
        ftdi._check("FTDI SPI", "B", 0x0B)
    gpio = GPIO(MPSSESession(MockMPSSEChannel()), ftdi._forbidden("A"))
    gpio.write(0, outputs=0xFFFB)
    with pytest.raises(PermissionError, match="input_only_pins"):
        gpio.write(0, outputs=0xFFFF)


def test_jtag_needs_a_channel_of_its_own(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(SOURCE)
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(tmp_path / "devices.toml"))
    pytest.importorskip("usb")
    from test_interfaces.jtag.hil.hil_chip_number import jtag_channel

    for channels in ("", '[equipment.ft2232.channels]\nA = ["jtag", "spi"]\nB = ["uart"]'):
        start(tmp_path, "--collect-only", ftdi="allow_outputs = true", devices="")
        (tmp_path / "pytest.test_equipments.ftdi.toml").write_text('[equipment.ft2232]\nusb_id = "0403:6010"\n' + channels)
        with pytest.raises(PermissionError, match="one channel for JTAG alone"):
            jtag_channel()
    (tmp_path / "pytest.test_equipments.ftdi.toml").write_text(
        '[equipment.ft2232]\nusb_id = "0403:6010"\n[equipment.ft2232.channels]\nA = ["jtag"]\nB = ["uart"]\n'
    )
    assert jtag_channel() == "A"  # without allow_outputs, which would also allow the other tests


def test_jtag_reports_which_read_has_no_answer(tmp_path):
    script = tmp_path / "check.py"
    script.write_text(f"""
import sys
sys.path.insert(0, {str(SOURCE)!r})
import pytest
from types import SimpleNamespace
from conftest import CTResultRecorder
from test_cases.test_fixture_015_jtag_chip_number import test_jtag_chip_number as check

def run(numbers):
    result = CTResultRecorder()
    try:
        check(SimpleNamespace(chip=SimpleNamespace(read_idcodes=lambda count: numbers)), result)
    except AssertionError as exc:
        return str(exc), result.metrics
    return "", result.metrics

good, none = 0x4BA00477, 0xFFFFFFFF
assert run([good] * 10)[0] == ""
text, metrics = run([good, good, none] + [good] * 7)
assert "read [3] of 10" in text and (metrics["no_answer"], metrics["first_no_answer"]) == (1, 3), text
assert "no answer at all" in run([none] * 10)[0]
assert run([good] * 9 + [0x120034E5])[0] and run([0x4BA00476] * 10)[0]
""")
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
