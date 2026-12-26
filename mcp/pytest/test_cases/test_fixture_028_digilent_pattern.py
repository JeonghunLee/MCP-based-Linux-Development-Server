import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-004",
    category="timing",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Drive DIO 0 with the pattern generator and read it with the logic analyzer",
    picture="A square wave of 10 kHz: one period takes 100 µs, and the high and low parts have the same length. A line that stays on one level: something else holds the pin.",
    outputs="DIO 0",
)
def test_digilent_pattern(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    fixture_028.digilent.start_patterns({0: 10_000})
    capture = fixture_028.digilent.capture_logic()
    frequency = capture.frequency(0)
    ct_result.metrics.update({"frequency_hz": frequency, "duty": capture.duty(0)})
    with ct_result.sub_test("DIO 0", logic_waves(capture, "Pattern on DIO 0, 10 kHz", (0,))):
        assert frequency == pytest.approx(10_000, rel=0.01)
        assert capture.duty(0) == pytest.approx(0.5, abs=0.03)
