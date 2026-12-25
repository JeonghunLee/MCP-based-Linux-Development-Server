"""A thermal camera that looks at the target board."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from test_equipments.thermal_camera.mock import MockThermalCamera

FIXTURE_META = {
    "fixture_id": "FIXTURE-013",
    "interfaces": [],
    "equipments": ["Thermal Camera"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": False},
    },
}


@dataclass(frozen=True)
class Fixture013:
    camera: MockThermalCamera
    mode: str


@pytest.fixture
def fixture_013(request: pytest.FixtureRequest) -> Iterator[Fixture013]:
    mode = effective_fixture_mode(request)
    camera = MockThermalCamera()
    with connected(camera):
        yield Fixture013(camera=camera, mode=mode)
