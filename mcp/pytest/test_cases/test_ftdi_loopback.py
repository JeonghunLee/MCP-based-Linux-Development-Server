import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-001",
    category="communication",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Check each MPSSE channel with the loopback inside the chip",
)
def test_ftdi_loopback(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    pattern = bytes(range(256)) * 4
    assert ftdi.channels
    for channel in ftdi.channels:
        assert ftdi.loopback(channel, pattern) == pattern, channel
    ct_result.metrics.update({"channels": len(ftdi.channels), "bytes_per_channel": len(pattern), "integrity_error": 0.0})
    ct_result.statistics.update({"channel_names": ", ".join(ftdi.channels)})
