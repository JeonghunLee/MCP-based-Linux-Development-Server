import math
from concurrent.futures import ThreadPoolExecutor

import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.fixture_038_fields import Fixture038, fixture_038
from test_tools.copper import expected_impedance
from test_tools.fields import expected_permittivity

WIDTH, HEIGHT = 3.0, 1.6  # mm: a usual board with two layers
FR4 = 4.4  # permittivity of the usual material


@pytest.mark.ct(
    test_id="CT-PCB-015",
    category="functional",
    fixture_id="FIXTURE-038",
    fixture_mode="mock",
    description="Calculate the impedance of a track with openEMS from 1 to 5 GHz, in air and on FR4, and compare it with FastHenry and FastCap",
    picture="The impedance of a track of 3 mm for each frequency. The lines should be nearly flat. On the board material (FR4) it is about 50 ohm, much lower than in air. A line that goes up and down means reflections: the track then disturbs its own signal.",
    terms=["Impedance", "FR4", "Effective permittivity", "Reflection"],
    why="FastHenry and FastCap look at a slow signal. openEMS calculates the fields around the track up to 5 GHz, as they are with USB 3 or Wi-Fi. Two ways that agree show that neither is used wrongly.",
    measured="`air_ohm` and `fr4_ohm` are the impedance in air and on the board. `effective_permittivity` tells how much FR4 slows the signal down. `air_ohm_fasthenry_fastcap` is the result of the other way.",
)
def test_track_field(fixture_038: Fixture038, ct_result: CTResultRecorder) -> None:
    with ThreadPoolExecutor(2) as pool:
        jobs = {name: pool.submit(fixture_038.fields.track, WIDTH, HEIGHT, permittivity) for name, permittivity in (("Air", 1.0), ("FR4", FR4))}
        fields = {name: job.result() for name, job in jobs.items()}
    ohms = {name: sum(row[1] for row in rows) / len(rows) for name, rows in fields.items()}
    effective = fields["FR4"][0][2]  # at 1 GHz; the formula is for slow signals
    ct_result.metrics.update({"air_ohm": round(ohms["Air"], 1), "fr4_ohm": round(ohms["FR4"], 1), "effective_permittivity": round(effective, 2)})
    lines = [(name, [row[0] / 1e9 for row in rows], [row[1] for row in rows]) for name, rows in fields.items()]
    formula = expected_impedance(WIDTH, HEIGHT)
    material = expected_permittivity(WIDTH, HEIGHT, FR4)
    with ct_result.sub_test("Impedance in air", line_chart("Track of 3 mm, 1.6 mm above copper", "Frequency (GHz)", "Impedance (ohm)", lines)):
        assert ohms["Air"] == pytest.approx(formula, rel=0.05)
    with ct_result.sub_test("Impedance on FR4"):
        assert ohms["FR4"] == pytest.approx(formula / math.sqrt(material), rel=0.05)
    with ct_result.sub_test("In air a signal is as fast as light"):
        assert fields["Air"][0][2] == pytest.approx(1, rel=0.05)
    with ct_result.sub_test("Speed on FR4"):
        assert effective == pytest.approx(material, rel=0.05)
    other = fixture_038.copper.track(WIDTH, HEIGHT).impedance
    ct_result.metrics["air_ohm_fasthenry_fastcap"] = round(other, 1)
    with ct_result.sub_test("FastHenry and FastCap give the same"):
        assert ohms["Air"] == pytest.approx(other, rel=0.07)
