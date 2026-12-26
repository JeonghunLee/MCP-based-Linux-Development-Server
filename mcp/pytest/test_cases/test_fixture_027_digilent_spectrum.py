import pytest

from conftest import CTResultRecorder
from fixtures.fixture_027_digilent_wave_scope import Fixture027, fixture_027
from test_equipments.digilent.captures import scope_waves, spectrum_svg


@pytest.mark.ct(
    test_id="CT-DIGILENT-008",
    category="functional",
    fixture_id="FIXTURE-027",
    fixture_mode="mock",
    description="Check the level and distortion of a sine wave with the spectrum analyzer",
    picture="The first picture shows which frequencies are in the signal: one high peak at 1 kHz is right, and more peaks at 2 or 3 kHz are distortion. The second picture shows the same signal over time.",
    outputs="W1",
    wiring="W1 to 1+, GND to 1-",
)
def test_digilent_spectrum(fixture_027: Fixture027, ct_result: CTResultRecorder) -> None:
    fixture_027.digilent.start_wave(frequency=1_000, amplitude=1.0)
    capture = fixture_027.digilent.capture_scope()
    level = capture.level(0, 1_000)
    ct_result.metrics["level_v"] = level
    ct_result.statistics.update({"wiring": "W1 to 1+, GND to 1-"})
    with ct_result.sub_test("Level at 1 kHz", spectrum_svg(capture, "Spectrum of W1, 1 kHz sine wave")):
        assert level == pytest.approx(1.0, rel=0.1)
    distortion = capture.distortion(0, 1_000)
    ct_result.metrics["distortion"] = distortion
    with ct_result.sub_test("Distortion", scope_waves(capture, "W1 sine wave, 1 kHz, 1 V", (0,))):
        assert distortion < 0.02
