import pytest

from conftest import CTResultRecorder
from fixtures.fixture_027_digilent_wave_scope import Fixture027, fixture_027
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-013",
    category="functional",
    fixture_id="FIXTURE-027",
    fixture_mode="mock",
    description="Generate sine, square, and triangle waves on W1 and check their RMS values",
    picture="The same signal in three shapes: round for sine, flat tops for square, and straight lines for triangle. All have the same height and the same period.",
    outputs="W1",
    wiring="W1 to 1+, GND to 1-",
)
def test_digilent_shapes(fixture_027: Fixture027, ct_result: CTResultRecorder) -> None:
    expected = {"sine": 0.7071, "square": 1.0, "triangle": 0.5774}
    ct_result.statistics.update({"wiring": "W1 to 1+, GND to 1-"})
    for shape, rms in expected.items():
        fixture_027.digilent.start_wave(frequency=1_000, amplitude=1.0, shape=shape)
        capture = fixture_027.digilent.capture_scope(samples=8_000)
        measured = capture.voltage(0).ac_rms
        ct_result.metrics[f"{shape}_rms_v"] = measured
        with ct_result.sub_test(shape.capitalize(), scope_waves(capture, f"W1 {shape} wave, 1 kHz, 1 V", (0,))):
            assert measured == pytest.approx(rms, rel=0.05), shape
