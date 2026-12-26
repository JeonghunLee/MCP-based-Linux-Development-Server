import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_035_copper import Fixture035, fixture_035
from test_tools.copper import CONDUCTIVITY, LIGHT, THICKNESS, expected_impedance

HEIGHT = 0.2  # mm between the track and the copper below it
WIDTHS = (0.4, 1.0, 2.0)  # mm
VOLT = 3.3


@pytest.mark.ct(
    test_id="CT-PCB-011",
    category="functional",
    fixture_id="FIXTURE-035",
    fixture_mode="mock",
    description="Calculate the impedance of tracks from their inductance with FastHenry and their capacitance with FastCap",
    picture="The impedance of a track in air for three widths: calculated from its shape, and with a formula. Both lines should lie on each other and fall to the right, because a wider track has a lower impedance.",
)
def test_track_impedance(fixture_035: Fixture035, ct_result: CTResultRecorder) -> None:
    tracks = {width: fixture_035.copper.track(width, HEIGHT) for width in WIDTHS}
    formula = {width: expected_impedance(width, HEIGHT) for width in WIDTHS}
    lines = [("FastHenry and FastCap", list(tracks), [track.impedance for track in tracks.values()]), ("Formula", list(formula), list(formula.values()))]
    ct_result.metrics.update({f"ohm_{width}mm": round(track.impedance, 1) for width, track in tracks.items()})
    with ct_result.sub_test("A wider track has a lower impedance", line_chart("Impedance of a track, 0.2 mm above copper", "Width (mm)", "Impedance (ohm)", lines)):
        assert tracks[0.4].impedance > tracks[1.0].impedance > tracks[2.0].impedance
    for width, track in tracks.items():
        with ct_result.sub_test(f"Impedance with {width} mm"):
            assert track.impedance == pytest.approx(formula[width], rel=0.05)
        with ct_result.sub_test(f"Speed of a signal with {width} mm"):  # FastHenry and FastCap know nothing of each other
            assert track.speed == pytest.approx(LIGHT, rel=0.05)


@pytest.mark.ct(
    test_id="CT-PCB-012",
    category="functional",
    fixture_id="FIXTURE-035",
    fixture_mode="mock",
    description="Give the calculated track to ngspice: a fast edge overshoots, and a resistor that fits the track stops it",
    picture="The voltage at the end of a track after a fast edge. Without a fitting resistor the line jumps far above 3.3 V and swings; with it, the line rises once and stays. A large peak disturbs or damages the chip at the end.",
)
def test_fast_edge(fixture_035: Fixture035, ct_result: CTResultRecorder) -> None:
    copper, pcb = fixture_035.copper, fixture_035.pcb
    length, width = 100.0, 0.2  # mm
    resistance = copper.resistance(length, width)
    ct_result.metrics["resistance_mohm"] = round(resistance * 1000, 1)
    with ct_result.sub_test("Resistance of a thin track"):
        assert resistance == pytest.approx(length / 1000 / (CONDUCTIVITY * width * THICKNESS * 1e-6), rel=0.01)
    track = copper.track(1.0, HEIGHT)
    values = {"z0": f"{track.impedance:.3f}", "td": f"{length / 1000 / track.speed:.4g}"}
    curves = {"10 ohm": pcb.simulate("fast_edge", rs="10", **values), "Fits the track": pcb.simulate("fast_edge", rs=f"{track.impedance:.3f}", **values)}
    peaks = {name: max(curve.y) for name, curve in curves.items()}
    ct_result.metrics.update({"impedance_ohm": round(track.impedance, 1), "peak_v_10ohm": round(peaks["10 ohm"], 2), "peak_v_fitting": round(peaks["Fits the track"], 2)})
    picture = line_chart("End of a track of 100 mm", "Time (ns)", "Voltage (V)", [(name, [x * 1e9 for x in curve.x], curve.y) for name, curve in curves.items()])
    with ct_result.sub_test("The overshoot is found", picture):
        assert peaks["10 ohm"] > VOLT * 1.3
    with ct_result.sub_test("A fitting resistor stops it"):
        assert peaks["Fits the track"] < VOLT * 1.03
