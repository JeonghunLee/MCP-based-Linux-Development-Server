"""The copper of a board and the circuit that uses it. No board is needed."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools import copper, pcb_tools

FIXTURE_META = {
    "fixture_id": "FIXTURE-035",
    "interfaces": [],
    "equipments": [],
    "tools": ["FastHenry", "FastCap", "ngspice"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture035:
    copper: copper.Copper
    pcb: pcb_tools.PCBTools
    mode: str


@pytest.fixture
def fixture_035(request: pytest.FixtureRequest) -> Iterator[Fixture035]:
    mode = effective_fixture_mode(request)
    if missing := copper.missing_program() or pcb_tools.missing_program():
        pytest.skip(missing)
    tracks, pcb = copper.Copper(), pcb_tools.PCBTools()
    with connected(tracks, pcb):
        yield Fixture035(copper=tracks, pcb=pcb, mode=mode)
