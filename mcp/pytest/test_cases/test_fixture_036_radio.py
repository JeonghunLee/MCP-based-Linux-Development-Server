import math

import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_036_radio import Fixture036, fixture_036
from test_tools.pcb_tools import Curve

CLOCK = 10e6  # Hz
EDGES = {"1 ns": 1e-9, "10 ns": 10e-9}
POINTS = 20_000  # 20 periods of the clock, 0.1 ns each


def expected(number: int, edge: float) -> float:
    """The size of a harmonic of a clock from 0 to 1 V, half of the time high: known from mathematics."""
    part = math.pi * number * edge * CLOCK
    return 2 / (math.pi * number) * abs(math.sin(math.pi * number / 2)) * abs(math.sin(part) / part)


@pytest.mark.ct(
    test_id="CT-PCB-013",
    category="functional",
    fixture_id="FIXTURE-036",
    fixture_mode="mock",
    description="Simulate a clock with ngspice, and show with GNU Radio which frequencies it sends out with fast and slow edges",
    picture="The frequencies inside a clock of 10 MHz, up to 210 MHz. Slower edges have less at high frequencies, so the board disturbs radios less. If both lines are the same, the edges are not really slower.",
    terms=["Edge", "Harmonics", "dB"],
    why="A clock of 10 MHz also sends at much higher frequencies and can disturb radio and Wi-Fi. Then a product is not allowed to be sold. Slower edges help without a slower clock, and the simulation shows how much.",
    measured="`less_at_90mhz_db` tells how much smaller the signal at 90 MHz becomes with slow edges.",
)
def test_clock_spectrum(fixture_036: Fixture036, ct_result: CTResultRecorder) -> None:
    harmonics, sizes = range(1, 22, 2), {}
    for name, edge in EDGES.items():
        signal = fixture_036.pcb.simulate("clock", edge=f"{edge:g}")
        spectrum = fixture_036.radio.spectrum(Curve(signal.x[:POINTS], signal.y[:POINTS]))
        step = spectrum.x[1]
        sizes[name] = {number: spectrum.y[round(number * CLOCK / step)] for number in harmonics}
    lines = [(f"Edges of {name}", [number * CLOCK / 1e6 for number in harmonics], [20 * math.log10(max(size, 1e-5)) for size in values.values()]) for name, values in sizes.items()]
    with ct_result.sub_test("Slow edges have less at 90 MHz", line_chart("Frequencies of a clock of 10 MHz", "Frequency (MHz)", "Size (dB of 1 V)", lines)):
        less = 20 * math.log10(sizes["1 ns"][9] / sizes["10 ns"][9])
        ct_result.metrics["less_at_90mhz_db"] = round(less, 1)
        assert less > 15
    for name, edge in EDGES.items():
        with ct_result.sub_test(f"Harmonics with edges of {name}"):
            for number in (1, 3, 5, 7, 9):
                assert sizes[name][number] == pytest.approx(expected(number, edge), rel=0.03)
