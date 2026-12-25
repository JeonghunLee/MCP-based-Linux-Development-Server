import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-002",
    category="functional",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Check that the MPSSE engine of both channels answers invalid commands",
)
def test_ftdi_engine(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    ct_result.metrics["channels"] = len(ftdi.channels)
    assert len(ftdi.channels) == 2
    commands = (0xAA, 0xAB, 0xFF)
    for channel in ftdi.channels:
        with ct_result.sub_test(channel), ftdi.session(channel) as session:
            for command in commands:
                session.check_engine(command)
    ct_result.statistics.update({"channel_names": ", ".join(ftdi.channels), "commands_per_channel": len(commands)})
