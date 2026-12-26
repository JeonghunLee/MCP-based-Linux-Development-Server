"""The UART of the target board, with tools that show what the server does meanwhile."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_interfaces.uart.hil import HILBoardUART
from test_interfaces.uart.mock import MockBoardUART
from test_tools import MockRecorder, Recorder

FIXTURE_META = {
    "fixture_id": "FIXTURE-019",
    "interfaces": ["USB-UART"],
    "equipments": [],
    "functions": {"USB-UART": ["(FT2232H channel B)"]},
    "tools": ["strace", "vmstat"],
    "profilers": ["perf"],
    "board": ["serial"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture019:
    uart: MockBoardUART | HILBoardUART
    strace: MockRecorder | Recorder  # the test connects the one that it needs: together, they would measure each other
    vmstat: MockRecorder | Recorder
    perf: MockRecorder | Recorder
    mode: str


@pytest.fixture
def fixture_019(request: pytest.FixtureRequest) -> Iterator[Fixture019]:
    mode = effective_fixture_mode(request)
    uart = HILBoardUART() if mode == "hil" else MockBoardUART()
    recorder = Recorder if mode == "hil" else MockRecorder
    with connected(uart):
        yield Fixture019(uart=uart, strace=recorder("strace"), vmstat=recorder("vmstat"), perf=recorder("perf"), mode=mode)
