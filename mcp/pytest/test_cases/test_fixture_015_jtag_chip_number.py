import pytest

from conftest import CTResultRecorder
from fixtures.fixture_015_jtag_ftdi import Fixture015, fixture_015

READS = 10


@pytest.mark.ct(
    test_id="CT-JTAG-001",
    category="communication",
    fixture_id="FIXTURE-015",
    fixture_mode="mock",
    description="Read the chip number of the target board 10 times through JTAG",
    outputs="TCK, TDI, and TMS of the JTAG channel",
)
def test_jtag_chip_number(fixture_015: Fixture015, ct_result: CTResultRecorder) -> None:
    numbers = fixture_015.chip.read_idcodes(READS)
    ct_result.metrics.update({"reads": len(numbers), "different": len(set(numbers))})
    with ct_result.sub_test("A chip answers"):
        assert not set(numbers) & {0, 0xFFFFFFFF}, "no answer: check the power of the board and the JTAG cable"
    with ct_result.sub_test("The number is valid"):
        # IEEE 1149.1: bit 0 is always 1, and 0x7F is no manufacturer.
        assert all(number & 1 and number >> 1 & 0x7FF != 0x7F for number in numbers), [hex(number) for number in numbers]
    with ct_result.sub_test("Every read is the same"):
        assert len(set(numbers)) == 1, [hex(number) for number in numbers]
