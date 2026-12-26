"""The tests inside the firmware of an ESP32, started through its UART, and the names of the functions after a crash."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_interfaces.uart.hil import HILBoardUART
from test_interfaces.uart.mock import MockBoardUART
from test_tools import Backtrace, MockBacktrace

FIXTURE_META = {
    "fixture_id": "FIXTURE-020",
    "interfaces": ["USB-UART"],
    "equipments": [],
    "functions": {"USB-UART": ["(FT2232H channel B)"]},
    "tools": ["Backtrace"],
    "board": ["serial"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture020:
    uart: MockBoardUART | HILBoardUART
    backtrace: MockBacktrace | Backtrace
    mode: str


@pytest.fixture
def fixture_020(request: pytest.FixtureRequest) -> Iterator[Fixture020]:
    mode = effective_fixture_mode(request)
    uart = HILBoardUART() if mode == "hil" else MockBoardUART()
    backtrace = Backtrace() if mode == "hil" else MockBacktrace()
    with connected(uart, backtrace):
        uart.restart()
        yield Fixture020(uart=uart, backtrace=backtrace, mode=mode)
