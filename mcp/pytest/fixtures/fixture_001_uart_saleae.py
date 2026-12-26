"""A UART of the board, with a Saleae logic analyzer that measures its timing."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.saleae.mock import MockSaleaeController
from test_interfaces.uart.mock import MockUARTInterface

FIXTURE_META = {
    "fixture_id": "FIXTURE-001",
    "interfaces": ["USB-UART"],
    "equipments": ["Saleae"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture001:
    uart: MockUARTInterface
    saleae: MockSaleaeController
    mode: str


@pytest.fixture
def fixture_001(request: pytest.FixtureRequest) -> Iterator[Fixture001]:
    mode = effective_fixture_mode(request)
    uart = MockUARTInterface()
    saleae = MockSaleaeController(uart)
    with connected(uart, saleae):
        yield Fixture001(uart=uart, saleae=saleae, mode=mode)
