import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-011",
    category="functional",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Open and close each channel 10 times",
)
def test_ftdi_reopen(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    count = 10
    for channel in ftdi.channels:
        with ct_result.sub_test(channel):
            for index in range(count):
                data = bytes([index]) * 16
                assert ftdi.loopback(channel, data) == data, f"open {index + 1}"
    ct_result.metrics["opens_per_channel"] = count
