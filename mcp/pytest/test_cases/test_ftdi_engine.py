import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-002",
    category="functional",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Check that the MPSSE engine of each channel answers invalid commands",
)
def test_ftdi_engine(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    ct_result.metrics["channels"] = len(ftdi.channels)
    assert ftdi.channels
    commands = (0xAA, 0xAB, 0xFF)
    for channel in ftdi.channels:
        with ct_result.sub_test(channel), ftdi.session(channel) as session:
            for command in commands:
                session.check_engine(command)
    ct_result.statistics.update({"channel_names": ", ".join(ftdi.channels), "commands_per_channel": len(commands)})
