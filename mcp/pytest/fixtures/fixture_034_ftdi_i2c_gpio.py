"""I2C on the first channel of an FT2232H, and GPIO pins on the other one."""

from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from single_parts import Ftdi

FIXTURE_META = {
    "fixture_id": "FIXTURE-034",
    "interfaces": [],
    "equipments": ["FT2232H"],
    "functions": {"FT2232H": ["I2C", "GPIO"]},
    "instrument": "ftdi",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture034:
    ftdi: Ftdi
    mode: str


@pytest.fixture
def fixture_034(request: pytest.FixtureRequest, ftdi: Ftdi) -> Fixture034:
    if len(ftdi.channels) < 2:
        pytest.skip(f"the {ftdi.chip} has only one channel")
    return Fixture034(ftdi=ftdi, mode=effective_fixture_mode(request))
