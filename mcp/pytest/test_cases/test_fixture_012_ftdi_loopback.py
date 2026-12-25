import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-001",
    category="communication",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Check both FT2232H channels with the loopback inside the chip",
)
def test_ftdi_loopback(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    pattern = bytes(range(256)) * 4
    assert len(ftdi.channels) == 2
    for channel in ftdi.channels:
        assert ftdi.loopback(channel, pattern) == pattern, channel
    ct_result.metrics.update({"channels": len(ftdi.channels), "bytes_per_channel": len(pattern), "integrity_error": 0.0})
    ct_result.statistics.update({"channel_names": ", ".join(ftdi.channels)})
