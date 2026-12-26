import pytest

from sub_mcp.equipment.capture_svg import heat_map

from conftest import CTResultRecorder
from fixtures.fixture_013_thermal_camera import Fixture013, fixture_013


@pytest.mark.ct(
    test_id="CT-THERMAL-002",
    category="functional",
    fixture_id="FIXTURE-013",
    fixture_mode="mock",
    description="Check the temperature of each part of the board under load",
    picture="The board under load, with a frame around each part that is checked. The processor may be the darkest one. A dark place outside of the frames is a part that nobody checks yet.",
)
def test_thermal_parts(fixture_013: Fixture013, ct_result: CTResultRecorder) -> None:
    camera = fixture_013.camera
    limits = {"cpu": 85.0, "power": 70.0, "memory": 60.0}
    camera.wait(300)
    image = camera.capture()
    areas = [(area.name, area.x, area.y, area.width, area.height) for area in camera.areas]
    picture = heat_map("Board under load", image.rows, areas)
    for index, area in enumerate(camera.areas):
        highest = image.part(area).hottest()[0]
        ct_result.metrics[area.name] = highest
        with ct_result.sub_test(area.name, "" if index else picture):
            assert highest < limits[area.name]
