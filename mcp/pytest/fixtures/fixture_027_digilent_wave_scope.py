"""The wave generator of the Digilent makes a signal, and its oscilloscope measures it."""

from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from single_parts import Digilent

FIXTURE_META = {
    "fixture_id": "FIXTURE-027",
    "interfaces": [],
    "equipments": ["Digilent"],
    "functions": {"Digilent": ["Wave Generator", "Oscilloscope"]},
    "instrument": "digilent",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture027:
    digilent: Digilent
    mode: str


@pytest.fixture
def fixture_027(request: pytest.FixtureRequest, digilent: Digilent) -> Fixture027:
    return Fixture027(digilent=digilent, mode=effective_fixture_mode(request))
