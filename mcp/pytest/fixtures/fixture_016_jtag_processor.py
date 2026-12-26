"""The processor of the target board, controlled by OpenOCD through JTAG."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_interfaces.jtag.hil import HILProcessor
from test_interfaces.jtag.mock import MockProcessor

# No "instrument", as in FIXTURE-015. The permission is a board with openocd in devices.toml.
FIXTURE_META = {
    "fixture_id": "FIXTURE-016",
    "interfaces": ["JTAG"],
    "equipments": ["FT2232H"],
    "board": ["openocd"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture016:
    processor: MockProcessor | HILProcessor
    mode: str


@pytest.fixture
def fixture_016(request: pytest.FixtureRequest) -> Iterator[Fixture016]:
    mode = effective_fixture_mode(request)
    processor = HILProcessor() if mode == "hil" else MockProcessor()
    with connected(processor):
        yield Fixture016(processor=processor, mode=mode)
