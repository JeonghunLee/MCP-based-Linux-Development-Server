import time

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_018_board_uart_jtag_profiler import Fixture018, fixture_018
from fixtures.compose import connected

TIMES = 3
SECONDS = 25


@pytest.mark.ct(
    test_id="CT-UART-004",
    category="communication",
    fixture_id="FIXTURE-018",
    fixture_mode="mock",
    description="Restart the target board through JTAG and wait for its first text on the UART, 3 times",
    outputs="the JTAG channel, and restarts the board",
)
def test_start(fixture_018: Fixture018, ct_result: CTResultRecorder) -> None:
    uart, processor, seconds = fixture_018.uart, fixture_018.processor, []
    with connected(processor):
        for number in range(1, TIMES + 1):
            processor.reset_and_halt()
            uart.read()  # what was sent before the restart
            begin = time.monotonic()
            processor.resume()
            with ct_result.sub_test(f"Start {number}"):
                uart.wait_for(b"boot\r\n", 5)
                seconds.append(time.monotonic() - begin)
                uart.wait_for(b"tick 1\r\n", 2)
    ct_result.metrics.update({"starts": len(seconds), "slowest_start_ms": round(1000 * max(seconds))})


@pytest.mark.ct(
    test_id="CT-PROFILE-001",
    category="timing",
    fixture_id="FIXTURE-018",
    fixture_mode="mock",
    description="Measure through JTAG where the firmware spends its time: a quarter in the function busy",
    outputs="the JTAG channel, and stops the processor for moments",
)
def test_profile(fixture_018: Fixture018, ct_result: CTResultRecorder) -> None:
    samples = fixture_018.profiler.profile(SECONDS)
    for name, functions in samples.items():
        top = ", ".join(f"{function} {100 * count / functions.total():.0f}%" for function, count in functions.most_common(3))
        ct_result.statistics[name] = top
    first, second = samples.values()
    share = 100 * second["busy"] / second.total()
    ct_result.metrics.update({"samples": second.total(), "busy_percent": round(share, 1)})
    with ct_result.sub_test("Enough samples"):
        assert second.total() >= 100
    with ct_result.sub_test("The second processor works for a quarter of its time"):
        assert 12 < share < 38, ct_result.statistics
    with ct_result.sub_test("The first processor never runs this function"):
        assert not first["busy"]
