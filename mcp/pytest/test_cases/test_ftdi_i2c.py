import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-014",
    category="communication",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Check the I2C lines and scan the bus for devices",
    outputs="ADBUS0 and ADBUS1",
)
def test_ftdi_i2c(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    with ftdi.i2c(ftdi.channels[0]) as i2c:
        with ct_result.sub_test("Bus idle"):
            assert i2c.is_idle(), "SCL or SDA is low"
        found = i2c.scan()
        ct_result.metrics["devices"] = len(found)
        ct_result.statistics["addresses"] = ", ".join(f"0x{address:02X}" for address in found) or "None"
        with ct_result.sub_test("Bus idle after the scan"):
            assert i2c.is_idle(), "SCL or SDA is low"
        with ct_result.sub_test("Scan"):
            assert len(found) < 112, "SDA is stuck low"
