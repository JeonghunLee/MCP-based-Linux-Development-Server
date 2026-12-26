"""The same circuit in two simulators. No board is needed."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools import pcb_tools, xyce

FIXTURE_META = {
    "fixture_id": "FIXTURE-037",
    "interfaces": [],
    "equipments": [],
    "tools": ["ngspice", "Xyce"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture037:
    pcb: pcb_tools.PCBTools
    xyce: xyce.Xyce
    mode: str


@pytest.fixture
def fixture_037(request: pytest.FixtureRequest) -> Iterator[Fixture037]:
    mode = effective_fixture_mode(request)
    if missing := xyce.missing_program() or pcb_tools.missing_program():
        pytest.skip(missing)
    pcb, second = pcb_tools.PCBTools(), xyce.Xyce()
    with connected(pcb, second):
        yield Fixture037(pcb=pcb, xyce=second, mode=mode)
