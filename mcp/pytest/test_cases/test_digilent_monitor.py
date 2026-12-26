import time

import pytest

from conftest import CTResultRecorder
from single_parts import Digilent
from sub_mcp.equipment.capture_svg import line_chart


@pytest.mark.ct(
    test_id="CT-DIGILENT-001",
    category="functional",
    equipment="Digilent",
    fixture_mode="mock",
    description="Read the USB supply and temperature of the Digilent device",
    picture="Ten readings of the instrument itself. The line should be almost flat; the axis is enlarged, so small steps are normal. A falling voltage points to the USB cable or the hub.",
)
def test_digilent_monitor(digilent: Digilent, ct_result: CTResultRecorder) -> None:
    samples = []
    for _ in range(20):
        samples.append(digilent.monitor())
        time.sleep(0.05)
    values = samples[-1]
    ct_result.metrics.update(values)
    ct_result.statistics.update({"device": digilent.device_name, "samples": len(samples)})
    order = list(range(1, len(samples) + 1))
    for name, title, unit, low, high in (
        ("usb_voltage", "USB voltage", "Voltage (V)", 4.4, 5.5),
        ("temperature", "Temperature", "Temperature (°C)", 0, 80),
    ):
        readings = [sample[name] for sample in samples]
        with ct_result.sub_test(title, line_chart(title, "Reading", unit, [(title, order, readings)])):
            assert all(low < reading < high for reading in readings)
