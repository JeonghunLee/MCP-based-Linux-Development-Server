"""A USB device, with a Digilent instrument that measures its transfers."""

from dataclasses import dataclass
from collections.abc import Iterator

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.digilent.mock import MockDigilentController
from test_interfaces.usb.mock import MockUSBInterface

FIXTURE_META = {
    "fixture_id": "FIXTURE-002",
    "interfaces": ["USB"],
    "equipments": ["Digilent"],
    "functions": {"USB": ["(bulk transfer)"]},
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture002:
    usb: MockUSBInterface
    digilent: MockDigilentController
    mode: str


@pytest.fixture
def fixture_002(request: pytest.FixtureRequest) -> Iterator[Fixture002]:
    mode = effective_fixture_mode(request)
    usb = MockUSBInterface()
    digilent = MockDigilentController(usb)
    with connected(usb, digilent):
        yield Fixture002(usb=usb, digilent=digilent, mode=mode)
