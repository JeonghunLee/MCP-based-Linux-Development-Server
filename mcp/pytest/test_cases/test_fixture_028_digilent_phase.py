import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-022",
    category="timing",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Generate two signals with a 90 degree phase and measure the shift",
    picture="Two square waves of 10 kHz. DIO 1 changes a quarter of a period, 25 µs, before DIO 0. Without this shift, both would change at the same time.",
    outputs="DIO 0 and 1",
)
def test_digilent_phase(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    fixture_028.digilent.start_pulses(10_000, {0: (0.5, 0.0), 1: (0.5, 0.25)})
    capture = fixture_028.digilent.capture_logic()
    first, second = capture.rising_edges(0), capture.rising_edges(1)
    period = capture.sample_rate / 10_000
    lead = (first[1] - second[0]) % period / period * 360
    ct_result.metrics["phase_deg"] = lead
    with ct_result.sub_test("Phase", logic_waves(capture, "DIO 1 leads DIO 0 by 90 degrees, 10 kHz", (0, 1))):
        assert lead == pytest.approx(90, abs=8)
