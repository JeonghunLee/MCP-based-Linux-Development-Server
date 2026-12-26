import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_037_simulators import Fixture037, fixture_037

PIECES = 300  # of the line; each one is a resistor and a capacitor
OHM, FARAD = 1000.0, 1e-9  # of the whole line
SECONDS = 5e-6
DELAY = 0.379  # until half of the voltage at the end of an even line, times its resistance and capacitance


def long_line() -> list[str]:
    """A long line of small resistors and capacitors, as many circuits of a chip have it."""
    parts = ["V1 n0 0 PULSE(0 1 0 1n 1n 1 2)"]
    for number in range(PIECES):
        parts += [f"R{number} n{number} n{number + 1} {OHM / PIECES:.6g}", f"C{number} n{number + 1} 0 {FARAD / PIECES:.6g}"]
    return parts


@pytest.mark.ct(
    test_id="CT-PCB-014",
    category="functional",
    fixture_id="FIXTURE-037",
    fixture_mode="mock",
    description="Calculate a line of 600 parts with ngspice and with Xyce: both must give the same delay",
    picture="The voltage at the end of a long line after a step at its start. Both lines should lie on each other. If they differ, one of the simulators has a wrong setting, and neither result should be trusted.",
    terms=["Simulation", "Step"],
    why="A simulator can be wrong, for example because of a wrong setting. ngspice and Xyce were written by different people. If both give the same result and a formula agrees, it can be trusted. Xyce is made for very large circuits.",
    measured="`delay_ns_ngspice` and `delay_ns_xyce` are the time until half of the step has arrived at the end of the line.",
)
def test_same_result(fixture_037: Fixture037, ct_result: CTResultRecorder) -> None:
    parts, end = long_line(), f"n{PIECES}"
    commands = [".control", f"tran {SECONDS / 1000:g} {SECONDS:g}", f"wrdata result.txt v({end})", ".endc", ".end", ""]
    curves = {
        "ngspice": fixture_037.pcb.calculate("\n".join(["* a long line", *parts, *commands])),
        "Xyce": fixture_037.xyce.start(parts, SECONDS, end),
    }
    delays = {name: curve.crossing(0.5) for name, curve in curves.items()}
    ct_result.metrics.update({f"delay_ns_{name.lower()}": round(delay * 1e9, 1) for name, delay in delays.items()})
    lines = [(name, [x * 1e6 for x in curve.x], curve.y) for name, curve in curves.items()]
    with ct_result.sub_test("Both simulators agree", line_chart("End of a long line", "Time (us)", "Voltage (V)", lines)):
        assert delays["Xyce"] == pytest.approx(delays["ngspice"], rel=0.01)
    with ct_result.sub_test("The delay is that of the formula"):
        assert delays["Xyce"] == pytest.approx(DELAY * OHM * FARAD, rel=0.02)
