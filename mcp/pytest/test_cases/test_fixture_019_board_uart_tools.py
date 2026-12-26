import time

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_019_board_uart_tools import Fixture019, fixture_019
from fixtures.compose import connected

DATA = bytes(range(64))
TIMES = 100


def talk(uart, mode: str) -> int:
    """Send and receive for about 3 seconds, and return how many answers were wrong."""
    begin, wrong = time.monotonic(), 0
    for _ in range(TIMES):
        uart.write(DATA)
        wrong += uart.read(len(DATA)) != DATA
    if mode == "hil":  # vmstat needs some seconds
        time.sleep(max(0, 3.5 - (time.monotonic() - begin)))
    return wrong


@pytest.mark.ct(
    test_id="CT-TOOL-001",
    category="functional",
    fixture_id="FIXTURE-019",
    fixture_mode="mock",
    description="Count with strace what the test asks the kernel for while it talks to the UART",
)
def test_strace(fixture_019: Fixture019, ct_result: CTResultRecorder) -> None:
    with connected(fixture_019.strace):
        wrong = talk(fixture_019.uart, fixture_019.mode)
        lines = fixture_019.strace.stop()
    calls = {words[-1]: int(words[3]) for line in lines if len(words := line.split()) >= 5 and words[3].isdigit()}
    ct_result.metrics.update({"wrong_answers": wrong, "write_calls": calls.get("write", 0), "read_calls": calls.get("read", 0)})
    with ct_result.sub_test("The answers are right"):
        assert not wrong
    with ct_result.sub_test("Each message needs one call of write"):
        assert calls.get("write") == TIMES, lines


@pytest.mark.ct(
    test_id="CT-TOOL-002",
    category="functional",
    fixture_id="FIXTURE-019",
    fixture_mode="mock",
    description="Measure with vmstat how busy the server is while the test talks to the UART",
)
def test_vmstat(fixture_019: Fixture019, ct_result: CTResultRecorder) -> None:
    with connected(fixture_019.vmstat):
        wrong = talk(fixture_019.uart, fixture_019.mode)
        lines = fixture_019.vmstat.stop()
    ct_result.statistics["load"] = "; ".join(lines)
    ct_result.metrics["wrong_answers"] = wrong
    with ct_result.sub_test("The answers are right"):
        assert not wrong
    with ct_result.sub_test("The load was measured"):
        assert lines and lines[0].startswith("Processor: ")


@pytest.mark.ct(
    test_id="CT-PROFILE-002",
    category="timing",
    fixture_id="FIXTURE-019",
    fixture_mode="mock",
    description="Find with perf the functions of the test that need the most CPU time",
)
def test_perf(fixture_019: Fixture019, ct_result: CTResultRecorder) -> None:
    with connected(fixture_019.perf):
        wrong = talk(fixture_019.uart, fixture_019.mode)
        lines = fixture_019.perf.stop()
    ct_result.statistics["functions"] = "; ".join(lines[:5])
    ct_result.metrics["wrong_answers"] = wrong
    with ct_result.sub_test("The answers are right"):
        assert not wrong
    with ct_result.sub_test("The functions have names"):
        assert lines and "%" in lines[0]
