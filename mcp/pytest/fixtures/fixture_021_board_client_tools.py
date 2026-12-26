"""A C program that talks to the UART of the target board, under a test tool or a profiler."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools import BoardClient, MockBoardClient

FIXTURE_META = {
    "fixture_id": "FIXTURE-021",
    "interfaces": ["USB-UART"],
    "equipments": [],
    "functions": {"USB-UART": ["(FT2232H channel B)"]},
    "tools": ["memcheck", "helgrind", "gdb", "ltrace"],
    "profilers": ["massif", "time"],
    "board": ["serial"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture021:
    client: MockBoardClient | BoardClient
    mode: str


@pytest.fixture
def fixture_021(request: pytest.FixtureRequest) -> Iterator[Fixture021]:
    mode = effective_fixture_mode(request)
    client = BoardClient() if mode == "hil" else MockBoardClient()
    with connected(client):
        yield Fixture021(client=client, mode=mode)
