import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-027",
    category="timing",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Capture both open oscilloscope channels at four sample rates",
    picture="The noise of both open inputs at different sample rates. All pictures should be close to 0 V. A wave of 50 or 60 Hz comes from the mains and a wire that is still connected.",
)
def test_digilent_scope_rates(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    for rate in (100_000, 1_000_000, 10_000_000, 100_000_000):
        capture = fixture_011.digilent.capture_scope(samples=4_096, sample_rate=rate)
        name = f"{rate / 1e6:g} MHz"
        ct_result.metrics[f"rate_{rate}"] = capture.sample_rate
        with ct_result.sub_test(name, scope_waves(capture, f"Open inputs sampled at {name}")):
            assert capture.sample_rate == pytest.approx(rate, rel=0.01)
            for channel in (0, 1):
                assert len(capture.channels[channel]) == 4_096
                assert abs(capture.mean(channel)) < 0.2
