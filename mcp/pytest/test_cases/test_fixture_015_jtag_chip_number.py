import pytest

from conftest import CTResultRecorder
from fixtures.fixture_015_jtag_ftdi import Fixture015, fixture_015

READS = 10
NO_ANSWER = (0, 0xFFFFFFFF)  # TDO stays low or high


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
    # Which reads failed tells more than that one failed: only the first, or any of them.
    silent = [position for position, number in enumerate(numbers, 1) if number in NO_ANSWER]
    answers = [number for number in numbers if number not in NO_ANSWER]
    ct_result.metrics.update({"reads": len(numbers), "no_answer": len(silent), "different": len(set(answers))})
    if silent:
        ct_result.metrics["first_no_answer"] = silent[0]
    with ct_result.sub_test("A chip answers"):
        assert answers, "no answer at all: check the power of the board and the JTAG cable"
    with ct_result.sub_test("The number is valid"):
        # IEEE 1149.1: bit 0 is always 1, and 0x7F is no manufacturer.
        assert all(number & 1 and number >> 1 & 0x7FF != 0x7F for number in answers), [hex(number) for number in numbers]
    with ct_result.sub_test("Every answer is the same"):
        assert len(set(answers)) == 1, [hex(number) for number in numbers]
    with ct_result.sub_test("Every read has an answer"):
        assert not silent, f"no answer in read {silent} of {len(numbers)}: {[hex(number) for number in numbers]}"
