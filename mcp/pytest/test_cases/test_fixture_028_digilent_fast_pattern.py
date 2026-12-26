import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-023",
    category="timing",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Generate 1 MHz and sample it at 100 MHz",
    picture="A square wave of 1 MHz: one period takes 1 µs. Every period should look the same. Single longer or shorter parts are errors of the sampling.",
    outputs="DIO 0",
)
def test_digilent_fast_pattern(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    fixture_028.digilent.start_patterns({0: 1_000_000})
    capture = fixture_028.digilent.capture_logic(sample_rate=100e6)
    ct_result.metrics.update({"frequency_hz": capture.frequency(0), "duty": capture.duty(0)})
    ct_result.statistics["sample_rate"] = capture.sample_rate
    with ct_result.sub_test("1 MHz", logic_waves(capture, "Pattern on DIO 0, 1 MHz", (0,))):
        assert capture.sample_rate == pytest.approx(100e6)
        assert capture.frequency(0) == pytest.approx(1_000_000, rel=0.005)
        assert capture.duty(0) == pytest.approx(0.5, abs=0.03)
