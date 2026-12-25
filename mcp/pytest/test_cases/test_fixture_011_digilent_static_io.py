import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011


@pytest.mark.ct(
    test_id="CT-DIGILENT-020",
    category="functional",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Drive each digital pin and read the level of all pins back",
    outputs="DIO 0 to 15",
)
def test_digilent_static_io(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    pins = range(16)
    for name, values in {
        "Walking one": [1 << pin for pin in pins],
        "Walking zero": [0xFFFF ^ 1 << pin for pin in pins],
        "All pins": [0x0000, 0xFFFF, 0x5555, 0xAAAA],
    }.items():
        with ct_result.sub_test(name):
            for value in values:
                levels = fixture_011.digilent.drive_pins(0xFFFF, value)
                assert levels == value, f"0x{levels:04X} instead of 0x{value:04X}"
    ct_result.metrics["pins"] = len(pins)
