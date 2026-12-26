import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-025",
    category="timing",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Measure one 100 kHz pattern at four logic sample rates",
    picture="The same signal of 100 kHz, sampled at different rates. The period is always 10 µs. With a lower rate, the edges are less exact, which is normal.",
    outputs="DIO 0",
)
def test_digilent_logic_rates(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    fixture_028.digilent.start_patterns({0: 100_000})
    for rate in (1_000_000, 5_000_000, 20_000_000, 50_000_000):
        capture = fixture_028.digilent.capture_logic(sample_rate=rate)
        name = f"{rate // 1_000_000} MHz"
        ct_result.metrics[f"frequency_at_{rate // 1_000_000}mhz"] = capture.frequency(0)
        with ct_result.sub_test(name, logic_waves(capture, f"100 kHz pattern sampled at {name}", (0,))):
            assert capture.sample_rate == pytest.approx(rate, rel=0.01)
            assert capture.frequency(0) == pytest.approx(100_000, rel=0.02)
