"""The logic of an FPGA in a simulator. No board is needed, and every signal inside can be checked."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_tools.fpga_simulation import FPGASimulator, missing_program

FIXTURE_META = {
    "fixture_id": "FIXTURE-022",
    "interfaces": [],
    "equipments": [],
    "tools": ["cocotb", "Icarus Verilog"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture022:
    fpga: FPGASimulator
    mode: str


@pytest.fixture
def fixture_022(request: pytest.FixtureRequest) -> Iterator[Fixture022]:
    mode = effective_fixture_mode(request)
    if missing := missing_program():
        pytest.skip(missing)
    fpga = FPGASimulator()
    with connected(fpga):
        yield Fixture022(fpga=fpga, mode=mode)
