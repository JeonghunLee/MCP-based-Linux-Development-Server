import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-026",
    category="functional",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Trigger the logic analyzer on a rising edge of DIO 0",
    picture="A square wave of 1 kHz. The recording waits for a rising edge of DIO 0, so there must be one exactly in the middle, at 2000 µs. If it is somewhere else, the trigger did not work.",
    outputs="DIO 0",
)
def test_digilent_logic_trigger(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    fixture_028.digilent.start_patterns({0: 1_000})
    samples = 4_000
    capture = fixture_028.digilent.capture_logic(samples=samples, trigger_pin=0)
    middle = samples // 2
    nearest = min(capture.rising_edges(0), key=lambda edge: abs(edge - middle))
    ct_result.metrics["trigger_error_samples"] = nearest - middle
    waves = logic_waves(capture, "Rising edge trigger on DIO 0 at 2000 µs", (0,), samples=samples)
    with ct_result.sub_test("Trigger position", waves):
        assert abs(nearest - middle) <= 5
