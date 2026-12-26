"""The Digilent supplies the pull-up resistors, and is the master of the I2C bus."""

from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from single_parts import Digilent

FIXTURE_META = {
    "fixture_id": "FIXTURE-030",
    "interfaces": [],
    "equipments": ["Digilent"],
    "functions": {"Digilent": ["Power Supply", "I2C"]},
    "instrument": "digilent",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture030:
    digilent: Digilent
    mode: str


@pytest.fixture
def fixture_030(request: pytest.FixtureRequest, digilent: Digilent) -> Fixture030:
    return Fixture030(digilent=digilent, mode=effective_fixture_mode(request))
