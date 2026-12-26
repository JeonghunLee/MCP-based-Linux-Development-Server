import re
from pathlib import Path

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_025_kicad import Fixture025, fixture_025


def change(file: Path, pattern: str, new: str) -> Path:
    """Make a mistake in a copy of the design on purpose."""
    text, count = re.subn(pattern, new, file.read_text(encoding="utf-8"), flags=re.MULTILINE)
    assert count == 1, f"{count} places fit in {file.name}"
    file.write_text(text, encoding="utf-8")
    return file


@pytest.mark.ct(
    test_id="CT-PCB-005",
    category="functional",
    fixture_id="FIXTURE-025",
    fixture_mode="mock",
    description="ERC with KiCad: the circuit diagram has no mistake, and a pin without a connection is found",
    picture="The circuit diagram that is checked: a connector, a resistor, and a capacitor. Every pin should end at a line. A pin without a line is often forgotten, and the board then does not work.",
    terms=["ERC", "Circuit diagram"],
    why="A forgotten line in the diagram is also missing on the board, because the layout is made from the diagram. It is the cheapest moment to find it. The test removes a line on purpose, to show that the check really works.",
    measured="`mistakes` is the number that KiCad has found in the good diagram: it must be 0.",
)
def test_kicad_circuit_rules(fixture_025: Fixture025, ct_result: CTResultRecorder) -> None:
    kicad = fixture_025.kicad
    circuit = kicad.project("filter") / "filter.kicad_sch"
    mistakes = kicad.check_circuit(circuit)
    ct_result.metrics["mistakes"] = len(mistakes)
    with ct_result.sub_test("No mistake in the circuit diagram", kicad.drawing(circuit)):
        assert not mistakes
    with ct_result.sub_test("A forgotten line is found"):
        change(circuit, r"^  \(wire \(pts \(xy 55\.88 48\.26\).*$", "")
        assert "pin_not_connected" in {mistake.kind for mistake in kicad.check_circuit(circuit)}


@pytest.mark.ct(
    test_id="CT-PCB-006",
    category="functional",
    fixture_id="FIXTURE-025",
    fixture_mode="mock",
    description="DRC with KiCad: the layout has no mistake; two tracks that are too close and a missing track are found",
    terms=["DRC", "Layout", "Clearance"],
    why="Tracks that are too close can touch after production, and a missing track makes the board useless. Nobody finds this reliably by eye. The test makes both mistakes on purpose, and KiCad must find them.",
    measured="`mistakes` is the number that KiCad has found in the good layout: it must be 0.",
)
def test_kicad_board_rules(fixture_025: Fixture025, ct_result: CTResultRecorder) -> None:
    kicad = fixture_025.kicad
    mistakes = kicad.check_board(kicad.project("filter") / "filter.kicad_pcb")
    ct_result.metrics["mistakes"] = len(mistakes)
    with ct_result.sub_test("No mistake in the layout"):
        assert not mistakes
    with ct_result.sub_test("Tracks with a distance of 0.1 mm are found"):
        near = '\n  (segment (start 107 107.81) (end 112 107.81) (width 0.25) (layer "F.Cu") (net 3))\n)\n'
        board = change(kicad.project("filter") / "filter.kicad_pcb", r"\n\)\n\Z", near)
        assert "clearance" in {mistake.kind for mistake in kicad.check_board(board)}
    with ct_result.sub_test("A missing track is found"):
        board = change(kicad.project("filter") / "filter.kicad_pcb", r"^  \(segment \(start 105 107\.46\).*$", "")
        assert "unconnected_items" in {mistake.kind for mistake in kicad.check_board(board)}
