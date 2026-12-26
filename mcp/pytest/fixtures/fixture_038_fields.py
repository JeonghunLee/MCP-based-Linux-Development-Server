"""The same track in three programs that calculate fields. No board is needed."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools import copper, fields

FIXTURE_META = {
    "fixture_id": "FIXTURE-038",
    "interfaces": [],
    "equipments": [],
    "tools": ["openEMS", "FastHenry", "FastCap"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture038:
    fields: fields.Fields
    copper: copper.Copper
    mode: str


@pytest.fixture
def fixture_038(request: pytest.FixtureRequest) -> Iterator[Fixture038]:
    mode = effective_fixture_mode(request)
    if missing := fields.missing_program() or copper.missing_program():
        pytest.skip(missing)
    space, tracks = fields.Fields(), copper.Copper()
    with connected(space, tracks):
        yield Fixture038(fields=space, copper=tracks, mode=mode)
