"""A bench: a board with its power supply, a Saleae logic analyzer, a Digilent, and other instruments with SCPI."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.bench import HILBench, MockBench

FIXTURE_META = {
    "fixture_id": "FIXTURE-005",
    "interfaces": [],
    "equipments": ["Power Supply", "Saleae", "Digilent", "SCPI"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture005:
    bench: MockBench | HILBench
    mode: str


@pytest.fixture
def fixture_005(request: pytest.FixtureRequest) -> Iterator[Fixture005]:
    mode = effective_fixture_mode(request)
    bench = HILBench() if mode == "hil" else MockBench()
    with connected(bench):
        yield Fixture005(bench=bench, mode=mode)
