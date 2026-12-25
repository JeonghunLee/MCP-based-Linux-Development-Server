import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011


@pytest.mark.ct(
    test_id="CT-DIGILENT-011",
    category="functional",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Measure a 1 kOhm resistor with the impedance analyzer",
    outputs="W1",
    wiring="1 kOhm resistors on W1, 1+, and 2+",
)
def test_digilent_impedance(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    impedance = fixture_011.digilent.measure_impedance(frequency=1_000, reference=1_000)
    ct_result.metrics.update({"impedance_ohm": impedance.magnitude, "phase_deg": impedance.phase_degrees})
    ct_result.statistics.update({"wiring": "W1 and 1+ to DUT 1 kOhm to 2+ to reference 1 kOhm to GND, GND to 1- and 2-"})
    assert impedance.magnitude == pytest.approx(1_000, rel=0.1)
    assert abs(impedance.phase_degrees) < 5
