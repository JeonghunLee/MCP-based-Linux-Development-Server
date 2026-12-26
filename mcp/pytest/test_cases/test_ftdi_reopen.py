import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-011",
    category="functional",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Open and close each channel 10 times",
)
def test_ftdi_reopen(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    count = 10
    for channel in ftdi.channels:
        with ct_result.sub_test(channel):
            for index in range(count):
                data = bytes([index]) * 16
                assert ftdi.loopback(channel, data) == data, f"open {index + 1}"
    ct_result.metrics["opens_per_channel"] = count
