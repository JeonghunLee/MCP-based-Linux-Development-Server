"""The pattern generator of the Digilent drives pins, and its logic analyzer records them."""

from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from single_parts import Digilent

FIXTURE_META = {
    "fixture_id": "FIXTURE-028",
    "interfaces": [],
    "equipments": ["Digilent"],
    "functions": {"Digilent": ["Pattern Generator", "Logic Analyzer"]},
    "instrument": "digilent",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture028:
    digilent: Digilent
    mode: str


@pytest.fixture
def fixture_028(request: pytest.FixtureRequest, digilent: Digilent) -> Fixture028:
    return Fixture028(digilent=digilent, mode=effective_fixture_mode(request))
