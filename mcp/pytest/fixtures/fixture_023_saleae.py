"""A Saleae logic analyzer alone, through its program Logic 2."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.saleae.hil import HILLogic2Controller
from test_equipments.saleae.mock.mock_logic2 import MockLogic2
from test_equipments.settings import instrument

FIXTURE_META = {
    "fixture_id": "FIXTURE-023",
    "interfaces": [],
    "equipments": ["Saleae"],
    "instrument": "saleae",
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture023:
    saleae: MockLogic2 | HILLogic2Controller
    mode: str


@pytest.fixture
def fixture_023(request: pytest.FixtureRequest) -> Iterator[Fixture023]:
    mode = effective_fixture_mode(request)
    saleae = HILLogic2Controller(*instrument("saleae")) if mode == "hil" else MockLogic2()
    with connected(saleae):
        yield Fixture023(saleae=saleae, mode=mode)
