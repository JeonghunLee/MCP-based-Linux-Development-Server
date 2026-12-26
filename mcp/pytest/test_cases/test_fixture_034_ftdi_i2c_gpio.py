import pytest

from conftest import CTResultRecorder
from fixtures.fixture_034_ftdi_i2c_gpio import Fixture034, fixture_034


@pytest.mark.ct(
    test_id="CT-FTDI-018",
    category="functional",
    fixture_id="FIXTURE-034",
    fixture_mode="mock",
    description="Switch a pin on one channel, as if it enabled a chip, and scan the I2C bus on the other one each time",
    outputs="ADBUS0 and ADBUS1, and one free pin of BDBUS",
)
def test_ftdi_i2c_and_gpio(fixture_034: Fixture034, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_034.ftdi
    first, second = ftdi.channels
    names = ftdi.pin_names(second)
    pin = next(number for number, name in enumerate(names) if name not in ftdi.input_only())
    ct_result.statistics["pin"] = names[pin]
    with ftdi.gpio(second) as gpio, ftdi.i2c(first) as i2c:
        gpio.write(0, outputs=0)
        assert gpio.read() & 1 << pin, f"{names[pin]} is low although nothing drives it, so the test stopped"
        for level, name in ((0, "off"), (1, "on")):
            gpio.write(level << pin, outputs=1 << pin)
            found = i2c.scan()
            ct_result.metrics[f"devices_{name}"] = len(found)
            with ct_result.sub_test(f"Chip {name}"):
                assert i2c.is_idle() and len(found) < 112, "SCL or SDA is stuck low"
                assert gpio.read() >> pin & 1 == level, "The I2C bus has changed the pin"
