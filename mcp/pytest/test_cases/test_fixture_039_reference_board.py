import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_039_reference_board import Fixture039, fixture_039
from test_tools.boards import groups
from test_tools.stackup import RULES


@pytest.mark.ct(
    test_id="CT-PCB-016",
    category="functional",
    fixture_id="FIXTURE-039",
    fixture_mode="mock",
    sources="[Processor AM62A7](https://www.ti.com/product/AM62A7), [board SK-AM62A-LP](https://www.ti.com/tool/SK-AM62A-LP), [design files SPRR491](https://www.ti.com/lit/zip/SPRR491) of Texas Instruments",
    description="Check our impedance calculation with the reference board of TI for the AM62A7: USB, HDMI, camera, and LPDDR4 tracks",
    picture="Each point is one kind of track of the reference board. The calculated impedance should lie on the line of the value that TI has ordered. The board works, so a point far away means that our calculation is wrong.",
    terms=["Impedance", "Cross section", "Differential pair", "LPDDR4"],
    why="The small examples show only that a tool works, not that it is right for a real board. TI has built this board, it works, and TI has published which impedance it ordered from the factory. So it is a yardstick for **our calculation**. The board itself is not judged. If our calculation is right here, it can be used for an own board.",
    measured="`largest_difference_percent` is the largest difference between our calculation and the value of TI, over 9 kinds of tracks. The factory itself allows about 10 %.",
)
def test_reference_impedance(fixture_039: Fixture039, ct_result: CTResultRecorder) -> None:
    rules = sorted(RULES, key=lambda rule: (rule.ohm, rule.outside))
    ohms = fixture_039.section.impedances(rules)
    wanted = [rule.ohm for rule in rules]
    ct_result.metrics["largest_difference_percent"] = round(max(abs(ohm / rule.ohm - 1) * 100 for ohm, rule in zip(ohms, rules)), 1)
    picture = line_chart("Tracks of the AM62A7 board of TI", "Ordered by TI (ohm)", "Impedance (ohm)", [("Ordered by TI", wanted, wanted), ("Calculated", wanted, ohms)])
    with ct_result.sub_test("All kinds of tracks are calculated", picture):
        assert len(ohms) == len(RULES)
    for rule, ohm in zip(rules, ohms):
        with ct_result.sub_test(f"{rule.use}: {rule.ohm} ohm"):
            assert ohm == pytest.approx(rule.ohm, abs=rule.tolerance)


@pytest.mark.ct(
    test_id="CT-PCB-017",
    category="functional",
    fixture_id="FIXTURE-039",
    fixture_mode="mock",
    sources="[Processor AM62A7](https://www.ti.com/product/AM62A7), [board SK-AM62A-LP](https://www.ti.com/tool/SK-AM62A-LP), [design files SPRR491](https://www.ti.com/lit/zip/SPRR491) of Texas Instruments",
    description="Check the import of KiCad with the reference board of TI for the AM62A7: every connection is the same as in the list of TI",
    terms=["Allegro", "Layout", "Netlist", "IPC-D-356"],
    why="To start with a board that works and change it, KiCad must first read it without a mistake. The board of TI was made with another program, Allegro. TI also publishes a list of all connections for the test in the factory, so every single pin can be compared. Two pins are exchanged on purpose, to show that a mistake would be found.",
    measured="`pins` is the number of compared pins, and `connections` the number of groups of pins that belong together.",
)
def test_reference_import(fixture_039: Fixture039, ct_result: CTResultRecorder) -> None:
    layout, original = fixture_039.board.connections(), fixture_039.board.factory_connections()
    ct_result.metrics.update({"pins": len(original), "connections": len(groups(original))})
    with ct_result.sub_test("No pin is lost"):
        assert layout.keys() == original.keys() and len(original) > 5000
    with ct_result.sub_test("Every connection is the same"):
        assert not groups(layout) ^ groups(original)
    with ct_result.sub_test("Two exchanged pins are found"):
        one, two = (next(pin for pin, net in layout.items() if net == name) for name in ("SOC_USB0_DP", "SOC_USB0_DM"))
        layout[one], layout[two] = layout[two], layout[one]
        assert groups(layout) ^ groups(original)
