import pytest

from conftest import CTResultRecorder
from fixtures.fixture_027_digilent_wave_scope import Fixture027, fixture_027
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-014",
    category="timing",
    fixture_id="FIXTURE-027",
    fixture_mode="mock",
    description="Generate two sine waves with a 90 degree phase and measure both channels",
    picture="Two sine waves of the same height. One is a quarter of a period ahead of the other, which is 90 degrees. Two equal lines mean that both inputs are on the same generator.",
    outputs="W1 and W2",
    wiring="W1 to 1+, W2 to 2+, GND to 1- and 2-",
)
def test_digilent_two_channels(fixture_027: Fixture027, ct_result: CTResultRecorder) -> None:
    fixture_027.digilent.start_wave_pair(frequency=1_000, amplitude=1.0, phase_degrees=90)
    capture = fixture_027.digilent.capture_scope(samples=8_000)
    levels = [capture.level(channel, 1_000) for channel in (0, 1)]
    ct_result.metrics.update({"ch1_level_v": levels[0], "ch2_level_v": levels[1]})
    ct_result.statistics.update({"wiring": "W1 to 1+, W2 to 2+, GND to 1- and 2-"})
    with ct_result.sub_test("Levels", scope_waves(capture, "W1 and W2, 1 kHz, 90 degree phase")):
        assert levels == pytest.approx([1.0, 1.0], rel=0.1)
    phase = capture.phase_degrees(1_000)
    ct_result.metrics["phase_deg"] = phase
    with ct_result.sub_test("Phase"):
        assert phase == pytest.approx(90, abs=3)
