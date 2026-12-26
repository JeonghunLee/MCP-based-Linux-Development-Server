import pytest

from conftest import CTResultRecorder
from fixtures.fixture_024_pcb import Fixture024, fixture_024
from test_tools.pcb_tools import FOLDER, read_drill, ring

BOARD = FOLDER / "example"
SIZE = (50.0, 30.0)  # mm
EDGE = 0.3  # mm that copper must stay away from the edge
RING = 0.2  # mm of copper around each hole
COPPER = {"front": "board-F_Cu.gbr", "back": "board-B_Cu.gbr"}


@pytest.mark.ct(
    test_id="CT-PCB-003",
    category="functional",
    fixture_id="FIXTURE-024",
    fixture_mode="mock",
    description="Read the files for the factory with Gerbv: every layer, the size of the board, and copper near the edge",
    picture="The board as the factory gets it: blue is the copper on the front, orange on the back, and white are the holes. All layers must lie inside the black frame and fit on each other. A layer that is moved or missing means that the files were exported wrongly.",
    terms=["Gerber", "Layout", "Clearance"],
    why="The factory builds exactly what is in these files, not what the PCB program shows. A missing or moved layer is noticed only when the finished boards arrive. Copper too close to the edge is cut by the milling machine.",
    measured="`width_mm` and `height_mm` are the size of the board. `..._to_edge_mm` is the smallest distance between copper and the edge.",
)
def test_pcb_layers(fixture_024: Fixture024, ct_result: CTResultRecorder, tmp_path) -> None:
    pcb = fixture_024.pcb
    left, lower, right, upper = pcb.layer(BOARD / "board-Edge_Cuts.gbr", SIZE).box()
    ct_result.metrics.update({"width_mm": round(right - left, 2), "height_mm": round(upper - lower, 2)})
    with ct_result.sub_test("Size of the board", pcb.drawing(BOARD)):
        assert (right - left, upper - lower) == pytest.approx(SIZE, abs=0.2)  # the line itself is 0.1 mm wide
    for name, file in COPPER.items():
        box = pcb.layer(BOARD / file, SIZE).box()
        distance = min(box[0] - left, box[1] - lower, right - box[2], upper - box[3])
        ct_result.metrics[f"{name}_to_edge_mm"] = round(distance, 2)
        with ct_result.sub_test(f"Copper on the {name} stays inside"):
            assert distance >= EDGE
    with ct_result.sub_test("A broken file is found"):
        (broken := tmp_path / "broken.gbr").write_text("no layer\n")
        with pytest.raises(RuntimeError, match="cannot read"):
            pcb.layer(broken, SIZE)


@pytest.mark.ct(
    test_id="CT-PCB-004",
    category="functional",
    fixture_id="FIXTURE-024",
    fixture_mode="mock",
    description="Compare the holes with the copper on both sides, and find a drill file that is moved by 0.5 mm",
    picture="The holes, in white, on the copper of both sides. Each hole should be in the middle of its round pad. If all are moved in the same direction, the drill file has another origin than the layers.",
    terms=["Drill file", "Ring", "Gerber"],
    why="The holes are in another file than the copper. If both do not have the same origin, every hole is beside its pad, and the whole order is waste. So the test also moves the holes by 0.5 mm on purpose and must find it.",
    measured="`holes` is their number. `..._ring_mm` is the narrowest copper around a hole on this side.",
)
def test_pcb_holes(fixture_024: Fixture024, ct_result: CTResultRecorder) -> None:
    pcb, holes = fixture_024.pcb, read_drill(BOARD / "board.drl")
    ct_result.metrics["holes"] = len(holes)
    with ct_result.sub_test("There are holes", pcb.drawing(BOARD)):
        assert holes
    for name, file in COPPER.items():
        copper = pcb.layer(BOARD / file, SIZE)
        smallest = min(ring(hole, copper) for hole in holes)
        ct_result.metrics[f"{name}_ring_mm"] = round(smallest, 2)
        with ct_result.sub_test(f"Copper around each hole on the {name}"):
            assert smallest >= RING
        with ct_result.sub_test(f"Moved holes are found on the {name}"):
            assert min(ring(hole, copper, x=0.5) for hole in holes) < RING
