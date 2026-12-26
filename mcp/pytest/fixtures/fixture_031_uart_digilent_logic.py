"""A UART, with the logic analyzer of the Digilent at its TX pin."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.digilent.mock import MockUARTLogic
from test_interfaces.uart.mock import MockUARTInterface

FIXTURE_META = {
    "fixture_id": "FIXTURE-031",
    "interfaces": ["USB-UART"],
    "equipments": ["Digilent"],
    "functions": {"Digilent": ["Logic Analyzer"]},
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture031:
    uart: MockUARTInterface
    digilent: MockUARTLogic
    mode: str


@pytest.fixture
def fixture_031(request: pytest.FixtureRequest) -> Iterator[Fixture031]:
    mode = effective_fixture_mode(request)
    uart = MockUARTInterface(baudrate=115_200)
    digilent = MockUARTLogic(uart)
    with connected(uart, digilent):
        yield Fixture031(uart=uart, digilent=digilent, mode=mode)
