import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-021",
    category="timing",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Generate four duty cycles and measure them on the same pins",
    picture="Four pins with the same period, but each is high for a different part of it. The edges must be sharp and repeat in every period.",
    outputs="DIO 0 to 3",
)
def test_digilent_pwm(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    duties = {0: 0.10, 1: 0.25, 2: 0.75, 3: 0.90}
    fixture_028.digilent.start_pulses(10_000, {pin: (duty, 0.0) for pin, duty in duties.items()})
    capture = fixture_028.digilent.capture_logic(samples=4_000)
    waves = logic_waves(capture, "PWM with 10, 25, 75 and 90 % duty, 10 kHz", list(duties))
    with ct_result.sub_test("PWM", waves):
        for pin, duty in duties.items():
            ct_result.metrics[f"dio{pin}_duty"] = capture.duty(pin)
            assert capture.frequency(pin) == pytest.approx(10_000, rel=0.01)
            assert capture.duty(pin) == pytest.approx(duty, abs=0.01)
