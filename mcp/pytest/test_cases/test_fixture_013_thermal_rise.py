import pytest

from sub_mcp.equipment.capture_svg import heat_map

from conftest import CTResultRecorder
from fixtures.fixture_013_thermal_camera import Fixture013, fixture_013


@pytest.mark.ct(
    test_id="CT-THERMAL-004",
    category="functional",
    fixture_id="FIXTURE-013",
    fixture_mode="mock",
    description="Compare the board before and under load, and find what warms up",
    picture="Only the difference between before and under load. Light places have not changed. The dark ones have become warmer, and so belong to the work that was started.",
)
def test_thermal_rise(fixture_013: Fixture013, ct_result: CTResultRecorder) -> None:
    camera = fixture_013.camera
    before = camera.capture()
    camera.wait(300)
    rise = camera.capture().rise_since(before)
    highest, x, y = rise.hottest()
    ct_result.metrics.update({"highest_rise": highest, "x": x, "y": y})
    with ct_result.sub_test("Rise", heat_map("Rise under load", rise.rows, unit="K")):
        assert highest < 60
        assert rise.lowest() > -1, "The camera or the board has moved"
