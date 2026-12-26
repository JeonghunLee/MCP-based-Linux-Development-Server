import pytest

from sub_mcp.equipment.capture_svg import heat_map

from conftest import CTResultRecorder
from test_equipments.thermal_camera.mock import MockThermalCamera


@pytest.mark.ct(
    test_id="CT-THERMAL-001",
    category="functional",
    equipment="Thermal Camera",
    fixture_mode="mock",
    description="Take a thermal image of the board and check its range",
    picture="The temperatures of the board without a load: light is cold, dark is hot. The colors should be even. A dark spot already here is a part that gets warm without work.",
)
def test_thermal_image(camera: MockThermalCamera, ct_result: CTResultRecorder) -> None:
    image = camera.capture()
    highest = image.hottest()[0]
    ct_result.metrics.update({"highest": highest, "mean": image.mean(), "lowest": image.lowest()})
    with ct_result.sub_test("Image", heat_map("Board without load", image.rows)):
        assert image.width >= 80 and image.height >= 60
        assert -20 < image.lowest() <= highest < 150
