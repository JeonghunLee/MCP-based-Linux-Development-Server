import pytest

from conftest import CTResultRecorder
from fixtures.fixture_029_digilent_supply_scope import Fixture029, fixture_029
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-018",
    category="functional",
    fixture_id="FIXTURE-029",
    fixture_mode="mock",
    description="Set the V- supply to -3.3 V and measure it on oscilloscope channel 2",
    picture="The supply V-, set to -3.3 V. A flat line at -3.3 V is right. A line at 0 V: check the wire from V- to 2+.",
    outputs="V-",
    wiring="V- to 2+, GND to 2-",
)
def test_digilent_negative_supply(fixture_029: Fixture029, ct_result: CTResultRecorder) -> None:
    fixture_029.digilent.start_supply(-3.3)
    capture = fixture_029.digilent.capture_scope()
    ct_result.metrics.update({"supply_v": capture.mean(1), "noise_v": capture.noise(1)})
    ct_result.statistics.update({"wiring": "V- to 2+, GND to 2-"})
    with ct_result.sub_test("V- supply", scope_waves(capture, "V- supply, set to -3.3 V", (1,))):
        assert capture.mean(1) == pytest.approx(-3.3, abs=0.15)
