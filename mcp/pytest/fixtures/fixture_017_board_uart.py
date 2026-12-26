"""The UART of the target board, through an FT2232H."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_interfaces.uart.hil import HILBoardUART
from test_interfaces.uart.mock import MockBoardUART

FIXTURE_META = {
    "fixture_id": "FIXTURE-017",
    "interfaces": ["UART"],
    "equipments": ["FT2232H"],
    "board": ["serial"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture017:
    uart: MockBoardUART | HILBoardUART
    mode: str


@pytest.fixture
def fixture_017(request: pytest.FixtureRequest) -> Iterator[Fixture017]:
    mode = effective_fixture_mode(request)
    uart = HILBoardUART() if mode == "hil" else MockBoardUART()
    with connected(uart):
        yield Fixture017(uart=uart, mode=mode)
