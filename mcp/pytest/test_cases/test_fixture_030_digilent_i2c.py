import pytest

from conftest import CTResultRecorder
from fixtures.fixture_030_digilent_supply_i2c import Fixture030, fixture_030


@pytest.mark.ct(
    test_id="CT-DIGILENT-017",
    category="communication",
    fixture_id="FIXTURE-030",
    fixture_mode="mock",
    description="Check that the I2C bus is idle and scan it for devices",
    outputs="V+, DIO 5 and 6",
    wiring="DIO 5 and 6 with pull-up resistors",
)
def test_digilent_i2c(fixture_030: Fixture030, ct_result: CTResultRecorder) -> None:
    fixture_030.digilent.start_supply(3.3)
    found = fixture_030.digilent.i2c_scan(frequency=100_000, scl=5, sda=6)
    ct_result.metrics["devices_found"] = len(found)
    ct_result.statistics.update(
        {
            "wiring": "SCL DIO 5 and SDA DIO 6, each with 4.7 kOhm to V+",
            "addresses": ", ".join(f"0x{address:02X}" for address in found) or "none",
        }
    )
    # A bus without pull-up resistors fails in the scan. Every address answers only when SDA is stuck low.
    assert len(found) < 112
