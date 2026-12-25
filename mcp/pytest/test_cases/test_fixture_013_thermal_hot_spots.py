import pytest

from conftest import CTResultRecorder
from fixtures.fixture_013_thermal_camera import Fixture013, fixture_013


@pytest.mark.ct(
    test_id="CT-THERMAL-003",
    category="functional",
    fixture_id="FIXTURE-013",
    fixture_mode="mock",
    description="Find the places that are much warmer than the board",
)
def test_thermal_hot_spots(fixture_013: Fixture013, ct_result: CTResultRecorder) -> None:
    camera = fixture_013.camera
    camera.wait(300)
    image = camera.capture()
    spots = image.hot_spots(limit=image.mean() + 15)
    ct_result.metrics["hot_spots"] = len(spots)
    for spot in spots:
        inside = [area.name for area in camera.areas if 0 <= spot.x - area.x < area.width and 0 <= spot.y - area.y < area.height]
        with ct_result.sub_test(f"{spot.highest:.1f} degree at x={spot.x} y={spot.y}"):
            assert inside, "A place gets hot where no part is expected"
    assert spots
