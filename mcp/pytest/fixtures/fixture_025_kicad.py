"""A design of KiCad, from the circuit diagram to the files for the factory. No board is needed."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools import kicad, pcb_tools

FIXTURE_META = {
    "fixture_id": "FIXTURE-025",
    "interfaces": [],
    "equipments": [],
    "tools": ["KiCad", "ngspice", "Gerbv"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture025:
    kicad: kicad.KiCad
    pcb: pcb_tools.PCBTools
    mode: str


@pytest.fixture
def fixture_025(request: pytest.FixtureRequest) -> Iterator[Fixture025]:
    mode = effective_fixture_mode(request)
    if missing := kicad.missing_program() or pcb_tools.missing_program():
        pytest.skip(missing)
    design, pcb = kicad.KiCad(), pcb_tools.PCBTools()
    with connected(design, pcb):
        yield Fixture025(kicad=design, pcb=pcb, mode=mode)
