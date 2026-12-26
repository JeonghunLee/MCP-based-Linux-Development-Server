"""All interfaces and instruments together."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.digilent.mock import MockDigilentController
from test_equipments.fpga.mock import MockFPGAController
from test_equipments.saleae.mock import MockSaleaeController
from test_interfaces.jtag.mock import MockJTAGInterface
from test_interfaces.network.mock import MockNetworkInterface
from test_interfaces.uart.mock import MockUARTInterface
from test_interfaces.usb.mock import MockUSBInterface

FIXTURE_META = {
    "fixture_id": "FIXTURE-010",
    "interfaces": ["USB-UART", "USB", "Network", "USB-JTAG"],
    "equipments": ["FPGA", "Saleae", "Digilent"],
    "functions": {"USB": ["(bulk transfer)"]},
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture010:
    uart: MockUARTInterface
    usb: MockUSBInterface
    network: MockNetworkInterface
    jtag: MockJTAGInterface
    fpga: MockFPGAController
    saleae: MockSaleaeController
    digilent: MockDigilentController
    mode: str


@pytest.fixture
def fixture_010(request: pytest.FixtureRequest) -> Iterator[Fixture010]:
    mode = effective_fixture_mode(request)
    uart = MockUARTInterface()
    usb = MockUSBInterface()
    network = MockNetworkInterface()
    jtag = MockJTAGInterface()
    fpga = MockFPGAController()
    saleae = MockSaleaeController(uart)
    digilent = MockDigilentController(usb)
    with connected(uart, usb, network, jtag, fpga, saleae, digilent):
        yield Fixture010(
            uart=uart,
            usb=usb,
            network=network,
            jtag=jtag,
            fpga=fpga,
            saleae=saleae,
            digilent=digilent,
            mode=mode,
        )
