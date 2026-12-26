"""JTAG of the target board, through an FT2232H such as the one of an ESP-Prog."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_interfaces.jtag.hil import HILChipNumber
from test_interfaces.jtag.mock import MockChipNumber

# No "instrument": allow_outputs = true would also allow every other test to drive pins. The channel with only "jtag" in
# pytest.test_equipments.ftdi.toml is the permission.
FIXTURE_META = {
    "fixture_id": "FIXTURE-015",
    "interfaces": ["JTAG"],
    "equipments": ["FT2232H"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture015:
    chip: MockChipNumber | HILChipNumber
    mode: str


@pytest.fixture
def fixture_015(request: pytest.FixtureRequest) -> Iterator[Fixture015]:
    mode = effective_fixture_mode(request)
    chip = HILChipNumber() if mode == "hil" else MockChipNumber()
    with connected(chip):
        yield Fixture015(chip=chip, mode=mode)
