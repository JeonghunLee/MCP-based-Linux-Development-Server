"""The FT2232H alone, for example on an ESP-Prog."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.ftdi.hil import HILFTDIController
from test_equipments.ftdi.mock import MockFTDIController

FIXTURE_META = {
    "fixture_id": "FIXTURE-012",
    "interfaces": [],
    "equipments": ["FT2232H"],
    "instrument": "ftdi",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture012:
    ftdi: MockFTDIController | HILFTDIController
    mode: str


@pytest.fixture
def fixture_012(request: pytest.FixtureRequest) -> Iterator[Fixture012]:
    mode = effective_fixture_mode(request)
    ftdi = HILFTDIController() if mode == "hil" else MockFTDIController()
    with connected(ftdi):
        yield Fixture012(ftdi=ftdi, mode=mode)
