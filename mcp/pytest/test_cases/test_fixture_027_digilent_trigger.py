import pytest

from conftest import CTResultRecorder
from fixtures.fixture_027_digilent_wave_scope import Fixture027, fixture_027
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-009",
    category="timing",
    fixture_id="FIXTURE-027",
    fixture_mode="mock",
    description="Start the oscilloscope capture on a rising edge at 0.5 V",
    picture="The recording starts where the signal rises through 0.5 V, so this point must be at the time 0 in the middle. If it is somewhere else, the trigger did not work.",
    outputs="W1",
    wiring="W1 to 1+, GND to 1-",
)
def test_digilent_trigger(fixture_027: Fixture027, ct_result: CTResultRecorder) -> None:
    fixture_027.digilent.start_wave(frequency=1_000, amplitude=1.0)
    capture = fixture_027.digilent.capture_scope(trigger_level=0.5)
    samples = capture.channels[0]
    middle = len(samples) // 2
    slope = samples[middle + 20] - samples[middle - 20]
    ct_result.metrics.update({"trigger_v": samples[middle], "slope_v": slope})
    ct_result.statistics.update({"wiring": "W1 to 1+, GND to 1-"})
    title = "Rising edge trigger at 0.5 V, trigger at 0 ms"
    with ct_result.sub_test("Rising edge", scope_waves(capture, title, (0,), center=True)):
        assert samples[middle] == pytest.approx(0.5, abs=0.05)
        assert slope > 0
