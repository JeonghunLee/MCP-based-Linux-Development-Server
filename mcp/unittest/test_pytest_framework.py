"""The tests of boards in mcp/pytest: their fixtures, modes, and results."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).parents[1] / "pytest"
CASE = "test_cases/test_fixture_001_uart_timing.py"


@pytest.fixture
def run(tmp_path):
    folder = tmp_path / "pytest"
    shutil.copytree(SOURCE, folder, ignore=shutil.ignore_patterns("__pycache__"))
    for path in [*folder.glob("test_cases/test_*.py"), *folder.glob("fixtures/fixture_*.py")]:
        if "fixture_001" not in path.name:  # the other tests are in test_board_tests.py
            path.unlink()

    def _run(*arguments, **environment):
        # As in a pipeline: from another directory, here with settings of another pytest.
        (tmp_path / "project").mkdir(exist_ok=True)
        (tmp_path / "project" / "pytest.ini").write_text("[pytest]\naddopts = --does-not-exist\n")
        command = [sys.executable, "-m", "pytest", str(folder), *arguments]
        clean = {key: value for key, value in os.environ.items() if not key.startswith("PYTEST")}
        process = subprocess.run(
            command, cwd=tmp_path / "project", env={**clean, **environment}, capture_output=True, text=True, timeout=60
        )
        return process.returncode, process.stdout + process.stderr

    return folder, _run


def change(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def test_mock_and_result(run, tmp_path):
    _, start = run
    (tmp_path / "run").mkdir()
    code, output = start("--test-id", "CT-UART-*", RUN_DIR=str(tmp_path / "run"))
    assert code == 0 and "PASS CT-UART-001 MOCK" in output, output
    result = json.loads((tmp_path / "run" / "test" / "CT-UART-001.json").read_text())
    assert (result["status"], result["mode"], result["equipments"]) == ("PASS", "mock", ["Saleae"])
    assert f"jitter {result['metrics']['jitter']}" in output


def test_failure_with_sub_test(run, tmp_path):
    folder, start = run
    change(folder / CASE, "    uart = fixture_001.uart\n", """    uart = fixture_001.uart
    with ct_result.sub_test("first", "<svg/>"):
        pass
    with ct_result.sub_test("second"):
        assert False
""")
    (tmp_path / "run").mkdir()
    code, output = start(RUN_DIR=str(tmp_path / "run"))
    assert code == 1 and "FAIL CT-UART-001 MOCK" in output, output
    result = json.loads((tmp_path / "run" / "test" / "CT-UART-001.json").read_text())
    assert [(entry["name"], entry["status"]) for entry in result["sub_tests"]] == [("first", "PASS"), ("second", "FAIL")]
    assert (tmp_path / "run" / "test" / result["sub_tests"][0]["capture"]).read_text() == "<svg/>"


def test_real_hardware_is_never_replaced_by_mock(run):
    folder, start = run
    code, output = start("--fixture-mode", "hil")
    assert code == 4 and "has no hil mode" in output
    fixture = folder / "fixtures" / "fixture_001_uart_saleae.py"
    change(fixture, '"hil": {"enabled": False}', '"hil": {"enabled": True}')
    change(fixture, "    uart = MockUARTInterface()", "    assert mode == 'mock', 'selected ' + mode\n    uart = MockUARTInterface()")
    assert start("--fixture-mode", "mock")[0] == 0
    code, output = start("--fixture-mode", "hil")
    assert code == 1 and "selected hil" in output


@pytest.mark.parametrize(
    "file, old, new, message",
    [
        (CASE, 'category="timing"', 'category=""', "needs category"),
        (CASE, 'fixture_id="FIXTURE-001"', 'fixture_id="FIXTURE-002"', "not in fixtures/"),
        (CASE, 'fixture_id="FIXTURE-001"', 'wiring=""', "either fixture_id"),
        (CASE, 'fixture_id="FIXTURE-001"', 'fixture_id="FIXTURE-001", profiler="perf"', "either fixture_id"),
        (CASE, 'fixture_id="FIXTURE-001"', 'profiler="iperf3"', "has no fixture"),
        (CASE, 'fixture_id="FIXTURE-001"', 'equipment="iperf3"', "not in single_parts.py"),
        (CASE, 'fixture_mode="mock"', 'fixture_mode="none"', "mock or hil"),
        ("fixtures/fixture_001_uart_saleae.py", '"FIXTURE-001"', '"FIXTURE-009"', "FIXTURE_META"),
        ("fixtures/fixture_001_uart_saleae.py", '"equipments": ["Saleae"]', '"equipments": []', "two or more functions"),
    ],
)
def test_mistakes_stop_before_the_first_test(run, file, old, new, message):
    folder, start = run
    change(folder / file, old, new)
    code, output = start()
    assert code == 4 and message in output, output


def test_names_and_ids(run):
    folder, start = run
    assert start("--test-id", "CT-NONE-1")[0] == 4
    shutil.copy(folder / CASE, folder / "test_cases" / "test_fixture_001_copy.py")
    code, output = start()
    assert code == 4 and "used twice" in output
    (folder / "test_cases" / "test_fixture_001_copy.py").rename(folder / "test_cases" / "test_fixture_002_copy.py")
    (folder / CASE).unlink()
    code, output = start()
    assert code == 4 and "same number" in output


def test_usb_and_jtag_interfaces(run):
    folder, start = run
    (folder / "test_cases" / "test_usb.py").write_text("""
import pytest
from fixtures.compose import connected
from test_interfaces.jtag import HILJTAGInterface, MockJTAGInterface
from test_interfaces.usb import HILUSBInterface, MockUSBInterface


def test_mock():
    usb = MockUSBInterface(endpoint=2, max_packet_size=64)
    with pytest.raises(RuntimeError, match="not connected"):
        usb.write(b"x")
    with connected(usb):
        assert usb.write(bytes(65)) == 65
        assert usb.read(60) + usb.read() == bytes(65)
    assert (usb.transfers[0].endpoint, usb.transfers[0].packet_count) == (2, 2)


def test_mock_jtag():
    with connected(jtag := MockJTAGInterface()):
        assert jtag.write(b"abc") == 3 and jtag.read(1) + jtag.read() == b"abc"


@pytest.mark.parametrize("interface", [HILUSBInterface, HILJTAGInterface])
def test_hil_uses_only_what_it_is_given(interface):
    calls = []
    usb = interface(lambda: calls.append("open"), lambda: calls.append("close"), lambda size: b"ok", len)
    with connected(usb):
        assert (usb.write(b"abc"), usb.read()) == (3, b"ok")
    assert calls == ["open", "close"]
""")
    code, output = start("-k", "test_usb")
    assert code == 0 and "4 passed" in output, output
