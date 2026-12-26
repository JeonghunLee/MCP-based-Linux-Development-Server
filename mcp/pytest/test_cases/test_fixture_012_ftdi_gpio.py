import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-012",
    category="functional",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Drive the free GPIO pins of each MPSSE channel and read them back",
    outputs="All pins of each MPSSE channel, except those in input_only_pins",
)
def test_ftdi_gpio(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    input_only = ftdi.input_only()
    values = [1 << pin for pin in range(len(ftdi.pin_names(ftdi.channels[0])))] + [0x0000, 0xFFFF, 0x5555, 0xAAAA]
    driven = 0
    for channel in ftdi.channels:
        names = ftdi.pin_names(channel)
        outputs = sum(1 << pin for pin, name in enumerate(names) if name not in input_only)
        with ct_result.sub_test(channel), ftdi.gpio(channel) as gpio:
            gpio.write(0, outputs=0)
            levels = gpio.read()
            held = [name for pin, name in enumerate(names) if outputs & ~levels & 1 << pin]
            # An open input is high. Driving a pin that something else holds low would short two outputs.
            assert not held, f"Low although nothing drives it, so the test stopped: {', '.join(held)}"
            for value in values:
                gpio.write(value, outputs=outputs)
                levels = gpio.read() & outputs
                assert levels == value & outputs, f"0x{levels:04X} instead of 0x{value & outputs:04X}"
        driven += outputs.bit_count()
    ct_result.metrics.update({"driven_pins": driven, "values": len(values)})
    ct_result.statistics["pins_not_driven"] = "; ".join(f"{pin}: {why}" for pin, why in input_only.items()) or "None"
