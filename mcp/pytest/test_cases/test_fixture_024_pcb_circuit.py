import math

import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_024_pcb import Fixture024, fixture_024

OHM = 1000
VOLT = 3.3


@pytest.mark.ct(
    test_id="CT-PCB-001",
    category="functional",
    fixture_id="FIXTURE-024",
    fixture_mode="mock",
    description="Simulate a low-pass filter with ngspice, and check its cutoff frequency with two capacitors",
    picture="How much of a signal passes the filter: 0 dB is all of it. Each line should be flat on the left and fall on the right. The filter with the larger capacitor falls earlier. If a line falls at the wrong place, a resistor or capacitor has the wrong value.",
    terms=["Low-pass filter", "Cutoff frequency", "dB", "Simulation"],
    why="A filter with a wrong part looks fine on the board, but it lets noise through or cuts off the signal. The simulation shows this before the board is ordered. Two capacitors are used, because a test that always finds the same value would prove nothing.",
    measured="`cutoff_hz_...` is the frequency where the output has fallen by 3 dB, for each capacitor. A capacitor that is ten times larger gives a tenth of the frequency.",
)
def test_pcb_low_pass(fixture_024: Fixture024, ct_result: CTResultRecorder) -> None:
    parts = {"100 nF": ("100n", 100e-9), "220 nF": ("220n", 220e-9)}
    curves = {name: fixture_024.pcb.simulate("low_pass", c=value) for name, (value, _) in parts.items()}
    picture = line_chart("Low-pass filter, 1 kOhm", "Frequency (Hz)", "Output (dB)", [(name, curve.x, curve.y) for name, curve in curves.items()], log_x=True)  # fmt: skip
    with ct_result.sub_test("Slow signals pass", picture):
        assert all(abs(curve.y[0]) < 0.1 for curve in curves.values())
    for name, curve in curves.items():
        cutoff = curve.crossing(10 * math.log10(0.5))
        ct_result.metrics[f"cutoff_hz_{name.replace(' ', '')}"] = round(cutoff, 1)
        with ct_result.sub_test(f"Cutoff frequency with {name}"):
            assert cutoff == pytest.approx(1 / (2 * math.pi * OHM * parts[name][1]), rel=0.01)


@pytest.mark.ct(
    test_id="CT-PCB-002",
    category="timing",
    fixture_id="FIXTURE-024",
    fixture_mode="mock",
    description="Simulate the start of a 3.3 V supply with ngspice: time, overshoot, and final voltage",
    picture="The voltage of a supply after it is switched on. The line should rise without a step back, and then stay at 3.3 V. A peak above 3.3 V can damage a chip; then use a slower start or another capacitor.",
    terms=["Overshoot", "Simulation"],
    why="When a board is switched on, its supply can rise too far for a moment. That is enough to damage a chip, and a multimeter is too slow to show it. A supply that rises too slowly lets a processor start wrongly.",
    measured="`ready_ms` is the time until the voltage is right, `highest_v` the highest voltage on the way, and `final_v` the voltage at the end.",
)
def test_pcb_supply_start(fixture_024: Fixture024, ct_result: CTResultRecorder) -> None:
    curve = fixture_024.pcb.simulate("supply_start")
    ready, highest, final = curve.crossing(0.95 * VOLT), max(curve.y), curve.y[-1]
    ct_result.metrics.update({"ready_ms": round(ready * 1000, 3), "highest_v": round(highest, 4), "final_v": round(final, 4)})
    picture = line_chart("Start of the 3.3 V supply", "Time (ms)", "Output (V)", [("Output", [x * 1000 for x in curve.x], curve.y)])
    with ct_result.sub_test("The final voltage is right", picture):
        assert final == pytest.approx(VOLT, rel=0.03)
    with ct_result.sub_test("No dangerous overshoot"):
        assert highest < VOLT * 1.05
    with ct_result.sub_test("Ready within 2 ms"):
        assert ready < 0.002
    with ct_result.sub_test("A start that is too fast is found"):
        assert max(fixture_024.pcb.simulate("supply_start", ramp="1u").y) > VOLT * 1.05
