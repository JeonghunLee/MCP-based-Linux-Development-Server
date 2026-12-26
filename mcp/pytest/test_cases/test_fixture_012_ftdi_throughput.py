from statistics import fmean
from time import perf_counter

import pytest

from sub_mcp.equipment.capture_svg import line_chart
from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012
from test_equipments.ftdi.mpsse import MAX_CLOCK_HZ


@pytest.mark.ct(
    test_id="CT-FTDI-008",
    category="timing",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Measure the loopback throughput at the maximum clock",
    picture="The speed of each block of 1 KiB. The line goes up and down, because USB shares its time with other devices. Single low points are normal; a low line as a whole points to the USB connection.",
)
def test_ftdi_throughput(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    data = bytes(range(256)) * 4
    blocks = 64
    for channel in ftdi.channels:
        rates = []
        with ftdi.session(channel) as session:
            session.set_clock(MAX_CLOCK_HZ)
            for _ in range(blocks):
                start = perf_counter()
                assert session.loopback(data) == data
                rates.append(len(data) / (perf_counter() - start) / 1024)
        rate = fmean(rates)
        ct_result.metrics[f"{channel}_kib_per_s"] = rate
        order = range(1, blocks + 1)
        svg = line_chart(f"Throughput, {channel}", "Block of 1 KiB", "Rate (KiB/s)", [(channel, order, rates)])
        with ct_result.sub_test(channel, svg):
            assert rate > 50
    ct_result.statistics["bytes_per_channel"] = blocks * len(data)
