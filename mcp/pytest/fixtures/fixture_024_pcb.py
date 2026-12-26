"""A circuit board that is still a file. No board is needed."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools.pcb_tools import PCBTools, missing_program

FIXTURE_META = {
    "fixture_id": "FIXTURE-024",
    "interfaces": [],
    "equipments": [],
    "tools": ["ngspice", "Gerbv"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture024:
    pcb: PCBTools
    mode: str


@pytest.fixture
def fixture_024(request: pytest.FixtureRequest) -> Iterator[Fixture024]:
    mode = effective_fixture_mode(request)
    if missing := missing_program():
        pytest.skip(missing)
    pcb = PCBTools()
    with connected(pcb):
        yield Fixture024(pcb=pcb, mode=mode)
