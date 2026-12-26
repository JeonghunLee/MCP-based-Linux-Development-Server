"""A bridge between USB and UART, with an instrument on each side."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.digilent.mock import MockDigilentController
from test_equipments.saleae.mock import MockSaleaeController
from test_interfaces.uart.mock import MockUARTInterface
from test_interfaces.usb.mock import MockUSBInterface

FIXTURE_META = {
    "fixture_id": "FIXTURE-007",
    "interfaces": ["USB-UART", "USB"],
    "equipments": ["Saleae", "Digilent"],
    "functions": {"USB": ["(bulk transfer)"]},
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture007:
    uart: MockUARTInterface
    usb: MockUSBInterface
    saleae: MockSaleaeController
    digilent: MockDigilentController
    mode: str


@pytest.fixture
def fixture_007(request: pytest.FixtureRequest) -> Iterator[Fixture007]:
    mode = effective_fixture_mode(request)
    uart = MockUARTInterface()
    usb = MockUSBInterface()
    saleae = MockSaleaeController(uart)
    digilent = MockDigilentController(usb)
    with connected(uart, usb, saleae, digilent):
        yield Fixture007(uart=uart, usb=usb, saleae=saleae, digilent=digilent, mode=mode)
