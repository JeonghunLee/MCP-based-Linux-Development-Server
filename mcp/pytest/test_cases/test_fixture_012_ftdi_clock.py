from time import perf_counter

import pytest

from sub_mcp.equipment.capture_svg import line_chart
from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-006",
    category="timing",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Measure the MPSSE shift clock from the transfer time",
    picture="The clock that was asked for, and the one that was measured. The two lines should lie on each other. The measured one is a little lower, because the time of USB is included.",
)
def test_ftdi_clock(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    data = bytes(range(256)) * 4
    requested = (50_000, 100_000, 200_000)
    measured = []
    with fixture_012.ftdi.session(fixture_012.ftdi.channels[0]) as session:
        for frequency in requested:
            session.set_clock(frequency)
            start = perf_counter()
            assert session.loopback(data) == data
            measured.append(8 * len(data) / (perf_counter() - start))
            ct_result.metrics[f"clock_{frequency}hz"] = measured[-1]
    series = [("Requested", requested, requested), ("Measured", requested, measured)]
    svg = line_chart("MPSSE shift clock", "Requested clock (Hz)", "Clock (Hz)", series)
    with ct_result.sub_test("Clock", svg):
        assert measured == pytest.approx(requested, rel=0.2)
