"""The tests in mcp/pytest: all of them in mock mode, and what protects real hardware in hil mode."""

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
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


def test_all_tests_pass_with_mock(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(SOURCE)
    from profilers.boot_chart import missing_program as missing_systemd
    from profilers.iperf import missing_program as missing_iperf
    from sub_mcp.boards.known_tests import read_tests
    from test_tools import boards, copper, fields, radio, stackup, xyce
    from test_tools.fpga_simulation import missing_program
    from test_tools.kicad import missing_program as missing_kicad
    from test_tools.pcb_tools import missing_program as missing_pcb

    no_circuits = missing_pcb()
    large_tools = {  # fixture: what is missing, how many tests, also in CI
        "035": (copper.missing_program() or no_circuits, 2, False),
        "036": (radio.missing_program() or no_circuits, 1, True),
        "037": (xyce.missing_program() or no_circuits, 1, True),
        "038": (fields.missing_program() or copper.missing_program(), 1, True),
        "039": (stackup.missing_program() or not boards.folder_of("AM62A7"), 2, True),
    }
    groups = {test["test_id"].rpartition("-")[0] + "-*" for test in read_tests(SOURCE)}
    with ThreadPoolExecutor(2) as pool:  # those of the PCB tools calculate for a long time
        runs = list(pool.map(lambda wanted: start(tmp_path, "--test-id", wanted), ("CT-PCB-*", ",".join(groups - {"CT-PCB-*"}))))
    assert [code for code, _ in runs] == [0, 0], "\n".join(output for _, output in runs)
    results = [json.loads(path.read_text()) for path in (tmp_path / "test").glob("*.json")]
    count = sum(path.read_text(encoding="utf-8").count("test_id=") for path in SOURCE.glob("test_cases/test_*.py"))
    skipped = 0
    if missing_program() and "CI" not in os.environ:  # the simulation of an FPGA needs Icarus Verilog
        skipped, results = skipped + 5, [result for result in results if result["fixture_id"] != "FIXTURE-022"]
    if missing_pcb() and "CI" not in os.environ:
        skipped, results = skipped + 4, [result for result in results if result["fixture_id"] != "FIXTURE-024"]
    if (missing_kicad() or missing_pcb()) and "CI" not in os.environ:
        skipped, results = skipped + 6, [result for result in results if result["fixture_id"] != "FIXTURE-025"]
    for number, (missing, tests, everywhere) in large_tools.items():  # CI has only the small ones
        if missing and (everywhere or "CI" not in os.environ):
            skipped, results = skipped + tests, [result for result in results if result["fixture_id"] != f"FIXTURE-{number}"]
    if missing_iperf() and "CI" not in os.environ:
        skipped, results = skipped + 2, [result for result in results if result["test_id"] not in ("CT-PROFILE-007", "CT-PROFILE-008")]
    if missing_systemd() and "CI" not in os.environ:
        skipped, results = skipped + 1, [result for result in results if result["test_id"] != "CT-PROFILE-009"]
    count -= skipped
    assert skipped == sum(int(found) for _, output in runs for found in re.findall(r"(\d+) skipped", output))
    assert len(results) == count >= 52 and {(result["status"], result["mode"]) for result in results} == {("PASS", "mock")}
    assert (tmp_path / "test" / "CT-DIGILENT-002-1.svg").read_text().startswith("<svg")
    pattern = (tmp_path / "test" / "CT-DIGILENT-004-1.vcd").read_text()
    assert "$var wire 1 ! DIO_0 $end" in pattern and pattern.count("\n1!") > 30
    known = {test["test_id"]: test for test in read_tests(SOURCE)}
    with_picture = {result["test_id"] for result in results if any("capture" in entry for entry in result["sub_tests"])}
    assert len(with_picture) > 30 and not [name for name in with_picture if not known[name].get("picture")]  # each is explained
    assert not [name for name, test in known.items() if name.startswith("CT-PCB-") and not (test["terms"] and test.get("why") and test.get("measured"))]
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
    assert "CT-FTDI-012" not in output and output.count("::") == 16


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
from test_cases.test_jtag_chip_number import test_jtag_chip_number as check

def run(numbers):
    result = CTResultRecorder()
    try:
        check(SimpleNamespace(read_idcodes=lambda count: numbers), result)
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


def test_every_ftdi_chip_with_mpsse(monkeypatch):
    monkeypatch.syspath_prepend(SOURCE)
    from test_equipments.ftdi.mock import MockFTDIController

    for chip, channels, pins in (("FT2232H", "AB", 16), ("FT4232H", "AB", 8), ("FT232H", "A", 16)):
        ftdi = MockFTDIController(chip)
        ftdi.connect()
        assert ftdi.channels == tuple(f"{chip} {letter}" for letter in channels)
        last = ftdi.channels[-1]
        assert len(ftdi.pin_names(last)) == pins and ftdi.pin_names(last)[0] == f"{channels[-1]}DBUS0"
        assert ftdi.loopback(last, b"abc") == b"abc"
        with ftdi.gpio(last) as gpio:
            gpio.write(0x55, outputs=0xFF)
            assert gpio.read() == (0x55 if pins == 8 else 0xFF55)


def test_the_adapter_of_a_test_is_the_one_that_is_locked(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(SOURCE)
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(tmp_path / "devices.toml"))
    monkeypatch.delenv("EQUIPMENTS", raising=False)
    from main_mcp.config import load_tests
    from test_equipments.settings import instrument

    (tmp_path / "mcp" / "pytest").mkdir(parents=True)
    (tmp_path / "mcp" / "pytest" / "tests.toml").write_text('[uses_hil]\n"CT-FTDI-*" = ["ft4232"]\n')
    (tmp_path / "devices.toml").write_text(f'[folders]\nmcp = "{tmp_path / "mcp"}"\n')
    (tmp_path / "pytest.test_equipments.ftdi.toml").write_text(
        '[equipment.ft2232]\nusb_id = "0403:6010"\n[equipment.ft4232]\nusb_id = "0403:6011"\n[equipment.uart]\nusb_id = "0403:6001"\n'
    )
    (tmp_path / "pytest.test_equipments.digilent.toml").write_text('[equipment.scope]\ndigilent = "auto"\nusb_id = "0403:6014"\n')
    with pytest.raises(RuntimeError, match="not 2. With several"):
        instrument("ftdi")
    chosen = load_tests("CT-FTDI-001", "hil").variables["EQUIPMENTS"]
    monkeypatch.setenv("EQUIPMENTS", chosen)
    assert chosen == "ft4232" and instrument("ftdi")[0] == "ft4232" and instrument("digilent")[0] == "scope"


def test_an_analog_discovery_is_not_taken_for_an_ft232h(tmp_path, monkeypatch):
    from sub_mcp.equipment import usb

    for name, maker, number in (("1-1", "Digilent", "7"), ("1-2", "FTDI", "8")):
        (tmp_path / name).mkdir()
        for file, text in (("manufacturer", maker), ("busnum", "1"), ("devnum", number)):
            (tmp_path / name / file).write_text(text + "\n")
    monkeypatch.setattr(usb, "SYSFS", tmp_path)
    assert usb.digilent_addresses() == {(1, 7)}


def test_read_a_waveform_of_a_simulator():
    from sub_mcp.equipment.capture_vcd import read_vcd, vcd

    text = """$timescale 1ps $end
$scope module top $end $var wire 1 ! clk $end $var reg 4 " count [3:0] $end
$scope module part $end $var wire 1 ! clk_in $end $upscope $end $upscope $end
$enddefinitions $end
#0 $dumpvars x! bx " $end
#1500 1! b101 "
#2000 0!
"""
    assert read_vcd(text) == {"clk": [(0, None), (1.5, 1), (2, 0)], "count": [(0, None), (1.5, 5)]}
    assert read_vcd(vcd([("D0", [0, 1, 1])], 1e6, digital=True)) == {"D0": [(0, 0), (1000, 1)]}
