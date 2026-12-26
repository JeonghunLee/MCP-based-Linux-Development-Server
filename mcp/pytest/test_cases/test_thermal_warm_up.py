import pytest

from sub_mcp.equipment.capture_svg import line_chart
from sub_mcp.equipment.thermal import final_temperature

from conftest import CTResultRecorder
from test_equipments.thermal_camera.mock import MockThermalCamera


@pytest.mark.ct(
    test_id="CT-THERMAL-005",
    category="timing",
    equipment="Thermal Camera",
    fixture_mode="mock",
    description="Predict the final temperature of the processor from its warm-up",
    picture="The temperature of the processor while it warms up. It rises fast at first, and then more and more slowly to its final value. A line that keeps rising straight has no sufficient cooling.",
)
def test_thermal_warm_up(camera: MockThermalCamera, ct_result: CTResultRecorder) -> None:
    seconds, area = 5, camera.areas[0]
    temperatures = []
    for _ in range(18):
        temperatures.append(camera.capture().part(area).mean())
        camera.wait(seconds)
    final, time_constant = final_temperature(temperatures, seconds)
    ct_result.metrics.update({"final": final, "time_constant_s": time_constant})
    times = [index * seconds for index in range(len(temperatures))]
    series = [("Measured", times, temperatures), ("Final", times, [final] * len(times))]
    with ct_result.sub_test("Warm-up", line_chart("Warm-up of the processor", "Time (s)", "Temperature (°C)", series)):
        assert temperatures[-1] < final < 85
        assert time_constant < 120
