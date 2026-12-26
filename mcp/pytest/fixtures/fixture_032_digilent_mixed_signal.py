"""Four functions of the Digilent at the same time, such as for a small circuit."""

from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from single_parts import Digilent

FIXTURE_META = {
    "fixture_id": "FIXTURE-032",
    "interfaces": [],
    "equipments": ["Digilent"],
    "functions": {"Digilent": ["Power Supply", "Pattern Generator", "Logic Analyzer", "Oscilloscope"]},
    "instrument": "digilent",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture032:
    digilent: Digilent
    mode: str


@pytest.fixture
def fixture_032(request: pytest.FixtureRequest, digilent: Digilent) -> Fixture032:
    return Fixture032(digilent=digilent, mode=effective_fixture_mode(request))
