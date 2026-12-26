"""A gateway between USB and the network, with a Digilent instrument on USB."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.digilent.mock import MockDigilentController
from test_interfaces.network.mock import MockNetworkInterface
from test_interfaces.usb.mock import MockUSBInterface

FIXTURE_META = {
    "fixture_id": "FIXTURE-008",
    "interfaces": ["USB", "Network"],
    "equipments": ["Digilent"],
    "functions": {"USB": ["(bulk transfer)"]},
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture008:
    usb: MockUSBInterface
    network: MockNetworkInterface
    digilent: MockDigilentController
    mode: str


@pytest.fixture
def fixture_008(request: pytest.FixtureRequest) -> Iterator[Fixture008]:
    mode = effective_fixture_mode(request)
    usb = MockUSBInterface()
    network = MockNetworkInterface()
    digilent = MockDigilentController(usb)
    with connected(usb, network, digilent):
        yield Fixture008(usb=usb, network=network, digilent=digilent, mode=mode)
