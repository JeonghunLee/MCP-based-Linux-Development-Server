"""The Digilent supplies a voltage, and its oscilloscope measures it."""

from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from single_parts import Digilent

FIXTURE_META = {
    "fixture_id": "FIXTURE-029",
    "interfaces": [],
    "equipments": ["Digilent"],
    "functions": {"Digilent": ["Power Supply", "Oscilloscope"]},
    "instrument": "digilent",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture029:
    digilent: Digilent
    mode: str


@pytest.fixture
def fixture_029(request: pytest.FixtureRequest, digilent: Digilent) -> Fixture029:
    return Fixture029(digilent=digilent, mode=effective_fixture_mode(request))
