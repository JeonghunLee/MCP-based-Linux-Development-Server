import math
import zipfile

import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_025_kicad import Fixture025, fixture_025
from test_tools.pcb_tools import read_drill, ring

SIZE = (30.0, 20.0)  # mm
NEEDED = {"filter-F_Cu.gbr", "filter-B_Cu.gbr", "filter-F_Mask.gbr", "filter-B_Mask.gbr", "filter-Edge_Cuts.gbr", "filter.drl"}
RING = 0.2  # mm of copper around each hole
SWEEP = """* The circuit diagram of KiCad; ngspice takes GND as 0
V1 IN 0 DC 0 AC 1
{parts}
.control
ac dec 50 10 1meg
wrdata result.txt vdb(OUT)
.endc
.end
"""


@pytest.mark.ct(
    test_id="CT-PCB-007",
    category="functional",
    fixture_id="FIXTURE-025",
    fixture_mode="mock",
    description="Make the files for the factory with KiCad, and check them with Gerbv: all layers, size, and holes",
    picture="The board that KiCad has exported: blue is the copper on the front, and white are the holes. The holes must be in the middle of their pads, and everything must lie inside the black frame. This is what the manufacturer would get.",
    terms=["Gerber", "Drill file", "Ring", "Layout"],
    why="KiCad makes the files, and another program, Gerbv, reads them. If KiCad checked its own files, both could have the same mistake. This is the last check before an order.",
    measured="`files` is the number of files in the archive, `width_mm` and `height_mm` the size, `holes` their number, and `ring_mm` the narrowest copper around a hole.",
)
def test_kicad_factory_files(fixture_025: Fixture025, ct_result: CTResultRecorder) -> None:
    kicad, pcb = fixture_025.kicad, fixture_025.pcb
    folder = kicad.factory_files(kicad.project("filter") / "filter.kicad_pcb")
    with zipfile.ZipFile(folder / "filter.zip") as archive:
        names = set(archive.namelist())
    ct_result.metrics["files"] = len(names)
    with ct_result.sub_test("The archive has all files", pcb.drawing(folder, "filter")):
        assert not NEEDED - names
    left, lower, right, upper = pcb.layer(folder / "filter-Edge_Cuts.gbr", SIZE).box()
    ct_result.metrics.update({"width_mm": round(right - left, 2), "height_mm": round(upper - lower, 2)})
    with ct_result.sub_test("Size of the board"):
        assert (right - left, upper - lower) == pytest.approx(SIZE, abs=0.2)
    holes = read_drill(folder / "filter.drl")
    smallest = min(ring(hole, pcb.layer(folder / f"filter-{side}_Cu.gbr", SIZE)) for side in "FB" for hole in holes)
    ct_result.metrics.update({"holes": len(holes), "ring_mm": round(smallest, 2)})
    with ct_result.sub_test("Copper around each hole"):
        assert len(holes) == 3 and smallest >= RING


@pytest.mark.ct(
    test_id="CT-PCB-008",
    category="functional",
    fixture_id="FIXTURE-025",
    fixture_mode="mock",
    description="Simulate the circuit diagram of KiCad itself with ngspice, and check its cutoff frequency",
    picture="How much of a signal passes the circuit that is drawn in KiCad. The line should be flat on the left and be 3 dB lower at 1592 Hz. If not, the diagram has a wrong value or connection.",
    terms=["Circuit diagram", "Netlist", "Simulation", "Cutoff frequency"],
    why="Often a circuit is simulated in one file and drawn again in another one, and the two become different. Here the diagram itself is simulated, so what is tested is also what is built.",
    measured="`parts` is the number of simulated parts. `cutoff_hz` must be near 1592 Hz, the value of the formula for 1 kOhm and 100 nF.",
)
def test_kicad_simulation(fixture_025: Fixture025, ct_result: CTResultRecorder) -> None:
    kicad = fixture_025.kicad
    parts = kicad.parts(kicad.project("filter") / "filter.kicad_sch")
    curve = fixture_025.pcb.calculate(SWEEP.format(parts="\n".join(parts)))
    cutoff = curve.crossing(10 * math.log10(0.5))
    ct_result.metrics.update({"parts": len(parts), "cutoff_hz": round(cutoff, 1)})
    picture = line_chart("Circuit diagram of KiCad", "Frequency (Hz)", "Output (dB)", [("OUT", curve.x, curve.y)], log_x=True)
    with ct_result.sub_test("Slow signals pass", picture):
        assert abs(curve.y[0]) < 0.1
    with ct_result.sub_test("Cutoff frequency"):
        assert cutoff == pytest.approx(1 / (2 * math.pi * 1000 * 100e-9), rel=0.01)
