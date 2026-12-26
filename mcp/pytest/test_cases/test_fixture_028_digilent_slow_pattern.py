import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-024",
    category="timing",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Generate 100 Hz and sample it at 50 kHz",
    picture="A square wave of 100 Hz: one period takes 10 ms, or 10000 µs. High and low parts have the same length.",
    outputs="DIO 0",
)
def test_digilent_slow_pattern(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    fixture_028.digilent.start_patterns({0: 100})
    capture = fixture_028.digilent.capture_logic(samples=4_000, sample_rate=50e3)
    ct_result.metrics.update({"frequency_hz": capture.frequency(0), "duty": capture.duty(0)})
    ct_result.statistics["sample_rate"] = capture.sample_rate
    with ct_result.sub_test("100 Hz", logic_waves(capture, "Pattern on DIO 0, 100 Hz", (0,), samples=4_000)):
        assert capture.frequency(0) == pytest.approx(100, rel=0.01)
        assert capture.duty(0) == pytest.approx(0.5, abs=0.03)
