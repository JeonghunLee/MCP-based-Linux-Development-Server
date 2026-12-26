import pytest

from conftest import CTResultRecorder
from fixtures.fixture_032_digilent_mixed_signal import Fixture032, fixture_032
from test_equipments.digilent.captures import scope_waves

PINS = range(8)


@pytest.mark.ct(
    test_id="CT-DIGILENT-029",
    category="functional",
    fixture_id="FIXTURE-032",
    fixture_mode="mock",
    description="Supply 3.3 V, switch eight pins, and check that the pins are right and the supply stays stable",
    picture="The supply V+ while eight pins switch. A flat line at 3.3 V is right. Dips at each edge mean that the circuit needs a capacitor at its supply.",
    outputs="V+, DIO 0 to 7",
    wiring="V+ to 2+, GND to 2-",
)
def test_digilent_mixed_signal(fixture_032: Fixture032, ct_result: CTResultRecorder) -> None:
    digilent = fixture_032.digilent
    digilent.start_supply(3.3)
    quiet = digilent.capture_scope()
    digilent.start_patterns({pin: 1_000 for pin in PINS})
    logic, busy = digilent.capture_logic(), digilent.capture_scope()
    ct_result.metrics.update({"supply_v": busy.mean(1), "drop_v": quiet.mean(1) - busy.mean(1), "noise_v": busy.noise(1)})
    with ct_result.sub_test("All pins switch"):
        assert [round(logic.frequency(pin)) for pin in PINS] == [pytest.approx(1_000, rel=0.01)] * len(PINS)
    with ct_result.sub_test("The supply stays stable", scope_waves(busy, "V+ while eight pins switch", (1,))):
        assert busy.mean(1) == pytest.approx(3.3, abs=0.15) and abs(quiet.mean(1) - busy.mean(1)) < 0.05
