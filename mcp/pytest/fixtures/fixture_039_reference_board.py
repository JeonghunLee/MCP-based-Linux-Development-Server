"""A reference board of TI, to check the PCB tools with known values. No hardware is needed."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools import boards, stackup

FIXTURE_META = {
    "fixture_id": "FIXTURE-039",
    "interfaces": [],
    "equipments": [],
    "tools": ["KiCad", "Cross Section"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture039:
    board: boards.Board
    section: stackup.CrossSection
    mode: str


@pytest.fixture
def fixture_039(request: pytest.FixtureRequest) -> Iterator[Fixture039]:
    mode = effective_fixture_mode(request)
    if missing := stackup.missing_program():
        pytest.skip(missing)
    if not boards.folder_of("AM62A7"):
        pytest.skip("The reference board of TI is missing: bash scripts/setup_pcb_tools.sh boards     # in the repository of the server")
    board, section = boards.Board("AM62A7"), stackup.CrossSection()
    with connected(board, section):
        yield Fixture039(board=board, section=section, mode=mode)
