"""A circuit and the frequencies that it sends out. No board and no receiver are needed."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools import pcb_tools, radio

FIXTURE_META = {
    "fixture_id": "FIXTURE-036",
    "interfaces": [],
    "equipments": [],
    "tools": ["ngspice", "GNU Radio"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture036:
    radio: radio.Radio
    pcb: pcb_tools.PCBTools
    mode: str


@pytest.fixture
def fixture_036(request: pytest.FixtureRequest) -> Iterator[Fixture036]:
    mode = effective_fixture_mode(request)
    if missing := radio.missing_program() or pcb_tools.missing_program():
        pytest.skip(missing)
    receiver, pcb = radio.Radio(), pcb_tools.PCBTools()
    with connected(receiver, pcb):
        yield Fixture036(radio=receiver, pcb=pcb, mode=mode)
