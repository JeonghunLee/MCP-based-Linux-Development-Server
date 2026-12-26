"""The network of the target board, with its packets and the CPU time of the test."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_interfaces.network.hil import HILBoardNetwork
from test_interfaces.network.mock import MockBoardNetwork
from test_tools import MockRecorder, Recorder

FIXTURE_META = {
    "fixture_id": "FIXTURE-014",
    "interfaces": ["Network"],
    "equipments": [],
    "tools": ["tcpdump"],
    "profilers": ["perf"],
    "board": ["ssh"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture014:
    network: MockBoardNetwork | HILBoardNetwork
    tcpdump: MockRecorder | Recorder
    perf: MockRecorder | Recorder
    mode: str


@pytest.fixture
def fixture_014(request: pytest.FixtureRequest) -> Iterator[Fixture014]:
    mode = effective_fixture_mode(request)
    network = HILBoardNetwork() if mode == "hil" else MockBoardNetwork()
    recorder = Recorder if mode == "hil" else MockRecorder
    tcpdump, perf = recorder("tcpdump", packets=f"host {network.host} and tcp port {network.port}"), recorder("perf")
    with connected(tcpdump, perf, network):  # the tools first, so that they also see the connection being made
        yield Fixture014(network=network, tcpdump=tcpdump, perf=perf, mode=mode)
