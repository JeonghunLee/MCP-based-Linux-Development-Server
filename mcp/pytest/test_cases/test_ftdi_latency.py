from statistics import median
from time import perf_counter

import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi
from sub_mcp.equipment.capture_svg import line_chart
from test_equipments.ftdi.mpsse import MAX_CLOCK_HZ


@pytest.mark.ct(
    test_id="CT-FTDI-009",
    category="timing",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Measure the round trip time of one byte",
    picture="The time for one byte to the chip and back, 100 times. Most points should be at the same height. Single peaks come from USB and the operating system, not from the chip.",
)
def test_ftdi_latency(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    count = 100
    times = []
    with ftdi.session(ftdi.channels[0]) as session:
        session.set_clock(MAX_CLOCK_HZ)
        for index in range(count):
            data = bytes([index])
            start = perf_counter()
            assert session.loopback(data) == data
            times.append((perf_counter() - start) * 1e3)
    typical = median(times)
    ct_result.metrics.update({"median_ms": typical, "max_ms": max(times)})
    ct_result.statistics["round_trips"] = count
    svg = line_chart("Round trip of one byte", "Transfer", "Time (ms)", [("Time", range(1, count + 1), times)])
    with ct_result.sub_test("Round trip", svg):
        assert typical < 20
