"""A network connection to the board."""

from dataclasses import dataclass
from collections.abc import Iterator

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_interfaces.network.mock import MockNetworkInterface

FIXTURE_META = {
    "fixture_id": "FIXTURE-003",
    "interfaces": ["Network"],
    "equipments": [],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture003:
    network: MockNetworkInterface
    mode: str


@pytest.fixture
def fixture_003(request: pytest.FixtureRequest) -> Iterator[Fixture003]:
    mode = effective_fixture_mode(request)
    network = MockNetworkInterface()
    with connected(network):
        yield Fixture003(network=network, mode=mode)
