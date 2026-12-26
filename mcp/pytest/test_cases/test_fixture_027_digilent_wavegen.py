import pytest

from conftest import CTResultRecorder
from fixtures.fixture_027_digilent_wave_scope import Fixture027, fixture_027
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-005",
    category="timing",
    fixture_id="FIXTURE-027",
    fixture_mode="mock",
    description="Generate a sine wave on W1 and measure it on oscilloscope channel 1",
    picture="One sine wave of 1 kHz from the generator, measured by the oscilloscope. It should reach 1 V up and down, without flat tops. A flat line: check the wire from W1 to 1+.",
    outputs="W1",
    wiring="W1 to 1+, GND to 1-",
)
def test_digilent_wavegen(fixture_027: Fixture027, ct_result: CTResultRecorder) -> None:
    fixture_027.digilent.start_wave(frequency=1_000, amplitude=1.0)
    capture = fixture_027.digilent.capture_scope()
    ct_result.metrics.update({"frequency_hz": capture.frequency(0), "amplitude_v": capture.amplitude(0)})
    ct_result.statistics.update({"wiring": "W1 to 1+, GND to 1-"})
    with ct_result.sub_test("Sine wave", scope_waves(capture, "W1 sine wave, 1 kHz, 1 V", (0,))):
        assert capture.frequency(0) == pytest.approx(1_000, rel=0.02)
        assert capture.amplitude(0) == pytest.approx(1.0, rel=0.1)
