"""An ESP32-S3 with the firmware wifisniffer that listens to the Wi-Fi of the target board."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.wifi_sniffer.frames import Frame
from test_equipments.wifi_sniffer.hil import HILWiFiSniffer
from test_equipments.wifi_sniffer.mock import MockWiFiSniffer
from test_interfaces.uart.hil import HILBoardUART
from test_interfaces.uart.mock import MockBoardUART

FIXTURE_META = {
    "fixture_id": "FIXTURE-026",
    "interfaces": ["USB-UART"],
    "equipments": ["Wi-Fi Sniffer"],
    "board": ["serial"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture026:
    sniffer: MockWiFiSniffer | HILWiFiSniffer
    uart: MockBoardUART | HILBoardUART
    mode: str

    def listen(self) -> list[Frame]:
        """Let the board send 100 frames to everyone and 100 to an address that nobody has, and return all that is heard."""
        self.uart.write(b"!test radio\n")
        frames = self.sniffer.listen(7)
        self.uart.wait_for(b"radio error=0 ", 5)
        return frames


@pytest.fixture
def fixture_026(request: pytest.FixtureRequest) -> Iterator[Fixture026]:
    mode = effective_fixture_mode(request)
    sniffer = HILWiFiSniffer() if mode == "hil" else MockWiFiSniffer()
    uart = HILBoardUART() if mode == "hil" else MockBoardUART()
    with connected(sniffer, uart):
        yield Fixture026(sniffer=sniffer, uart=uart, mode=mode)
