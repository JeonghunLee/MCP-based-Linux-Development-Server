import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-005",
    category="communication",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Loop back 1 to 8 single bits",
)
def test_ftdi_bits(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    values = 0
    for channel in ftdi.channels:
        with ct_result.sub_test(channel), ftdi.session(channel) as session:
            for count in range(1, 9):
                for value in {0, 1, (1 << count) - 1, 0xA5 & (1 << count) - 1}:
                    assert session.loopback_bits(value, count) == value, f"{count} bits"
                    values += 1
    ct_result.metrics["values"] = values
