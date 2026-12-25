import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012
from test_equipments.ftdi.mpsse import MAX_CLOCK_HZ


@pytest.mark.ct(
    test_id="CT-FTDI-007",
    category="communication",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Loop back data from 10 kHz to the 30 MHz maximum clock",
)
def test_ftdi_clock_range(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    data = bytes(range(256))
    for frequency in (10_000, 100_000, 1_000_000, 6_000_000, 15_000_000, MAX_CLOCK_HZ):
        with ct_result.sub_test(f"{frequency / 1e6:g} MHz"):
            for channel in ftdi.channels:
                with ftdi.session(channel) as session:
                    assert session.set_clock(frequency) == pytest.approx(frequency, rel=0.01)
                    assert session.loopback(data) == data, channel
    ct_result.metrics["max_clock_hz"] = MAX_CLOCK_HZ
