import math

import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_025_kicad import Fixture025, fixture_025

FARAD = 100e-9
VALUES = {"1k": 1000, "2k": 2000, "10k": 10000}


@pytest.mark.ct(
    test_id="CT-PCB-009",
    category="functional",
    fixture_id="FIXTURE-025",
    fixture_mode="mock",
    description="Change a resistor in the circuit diagram of KiCad, and simulate it again with ngspice after each change",
    picture="The same circuit with three resistors. Each line should be flat on the left and fall on the right. A larger resistor makes it fall earlier. If all lines are the same, the change did not reach the simulation.",
    terms=["Circuit diagram", "Simulation", "Cutoff frequency", "dB"],
    why="Developing a circuit means: change a value, look at the result, and change it again. The test does this three times without a window, so an agent or a pipeline can do it as well.",
    measured="`cutoff_hz_...` is the cutoff frequency for each resistor. Twice the resistor gives half the frequency.",
)
def test_kicad_change_and_simulate(fixture_025: Fixture025, ct_result: CTResultRecorder) -> None:
    kicad = fixture_025.kicad
    circuit = kicad.project("simulation") / "simulation.kicad_sch"
    with ct_result.sub_test("No mistake in the circuit diagram", kicad.drawing(circuit)):
        assert not kicad.check_circuit(circuit)
    curves = {}
    for value in VALUES:
        kicad.set_value(circuit, "R1", value)
        curves[value] = fixture_025.pcb.sweep(kicad.netlist(circuit))
    lines = [(f"R1 = {value}", curve.x, curve.y) for value, curve in curves.items()]
    with ct_result.sub_test("Slow signals pass", line_chart("The same circuit with three resistors", "Frequency (Hz)", "Output (dB)", lines, log_x=True)):
        assert all(abs(curve.y[0]) < 0.1 for curve in curves.values())
    for value, curve in curves.items():
        cutoff = curve.crossing(10 * math.log10(0.5))
        ct_result.metrics[f"cutoff_hz_{value}"] = round(cutoff, 1)
        with ct_result.sub_test(f"Cutoff frequency with {value}"):
            assert cutoff == pytest.approx(1 / (2 * math.pi * VALUES[value] * FARAD), rel=0.01)


@pytest.mark.ct(
    test_id="CT-PCB-010",
    category="functional",
    fixture_id="FIXTURE-025",
    fixture_mode="mock",
    description="Compare the layout with the circuit diagram: a changed value, a forgotten part, and a wrong connection are found; list the parts to buy",
    terms=["Layout", "Circuit diagram", "Netlist", "BOM"],
    why="After a late change in the diagram, the layout is easily forgotten, and the factory builds the old version. The test makes three such mistakes on purpose, and each one must be found.",
    measured="`parts` is the number of parts to buy.",
)
def test_kicad_same_design(fixture_025: Fixture025, ct_result: CTResultRecorder) -> None:
    kicad = fixture_025.kicad

    def kinds(old: str, new: str, end: str = ".kicad_sch") -> set[str]:
        circuit = kicad.project("filter") / "filter.kicad_sch"
        file = circuit.with_suffix(end)
        text = file.read_text(encoding="utf-8")
        assert old in text
        file.write_text(text.replace(old, new), encoding="utf-8")
        return {mistake.kind for mistake in kicad.compare(circuit)}

    circuit = kicad.project("filter") / "filter.kicad_sch"
    bill = kicad.bill(circuit)
    ct_result.metrics["parts"] = sum(map(len, bill.values()))
    with ct_result.sub_test("The layout fits the circuit diagram"):
        assert not kicad.compare(circuit)
    with ct_result.sub_test("Parts to buy"):
        assert bill == {"1k": ["R1"], "100n": ["C1"], "Connector": ["J1"]}
    with ct_result.sub_test("A value that was changed only in the diagram is found"):
        assert "footprint_symbol_mismatch" in kinds('"Value" "1k"', '"Value" "2k"')
    with ct_result.sub_test("A part that is not on the board is found"):
        assert {"missing_footprint", "extra_footprint"} <= kinds('"R1"', '"R2"')
    with ct_result.sub_test("A wrong connection is found"):
        pad = '(net 2 "/OUT") (uuid "b4a62bae'
        assert "net_conflict" in kinds(pad, pad.replace('2 "/OUT"', '3 "/GND"'), ".kicad_pcb")
