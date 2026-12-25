import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-015",
    category="communication",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Shift JTAG data through the TAP states with the loopback inside the chip",
    outputs="ADBUS0, 1, and 3, and BDBUS0, 1, and 3",
)
def test_ftdi_jtag(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    patterns = (b"\x00", b"\xff", b"\x80\x01", bytes(range(256)))
    for channel in ftdi.channels:
        with ct_result.sub_test(channel), ftdi.jtag(channel, loopback=True) as jtag:
            for data in patterns:
                assert jtag.scan_dr(data) == data, f"{len(data)} bytes"
    ct_result.metrics["patterns"] = len(patterns)
