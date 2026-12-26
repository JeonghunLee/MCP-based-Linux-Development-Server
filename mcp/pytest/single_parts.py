"""Parts that a test uses alone. It names the part in its ct marker, such as equipment="Digilent", and needs no fixture number.

A combination of two or more parts for a custom test belongs in fixtures/.
"""

from collections.abc import Iterator

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from profilers.iperf import Iperf, missing_program
from test_equipments.digilent.hil import HILWaveFormsController
from test_equipments.digilent.mock import MockWaveFormsController
from test_equipments.ftdi.hil import HILFTDIController
from test_equipments.ftdi.mock import MockFTDIController
from test_equipments.saleae.hil import HILLogic2Controller
from test_equipments.saleae.mock.mock_logic2 import MockLogic2
from test_equipments.settings import instrument
from test_equipments.thermal_camera.mock import MockThermalCamera
from test_interfaces.network.mock import MockNetworkInterface

PARTS = {  # it is read without starting a test; hil tells whether real hardware works
    "Network": {"field": "interface", "hil": False},
    "Digilent": {"field": "equipment", "hil": True, "instrument": "digilent"},
    "FT2232H": {"field": "equipment", "hil": True, "instrument": "ftdi"},
    "Saleae": {"field": "equipment", "hil": True, "instrument": "saleae"},
    "Thermal Camera": {"field": "equipment", "hil": False},
    "iperf3": {"field": "profiler", "hil": False},
    "systemd-analyze": {"field": "profiler", "hil": False},
}

Digilent = MockWaveFormsController | HILWaveFormsController
Ftdi = MockFTDIController | HILFTDIController
Saleae = MockLogic2 | HILLogic2Controller


@pytest.fixture
def network() -> Iterator[MockNetworkInterface]:
    part = MockNetworkInterface()
    with connected(part):
        yield part


@pytest.fixture
def digilent(request: pytest.FixtureRequest) -> Iterator[Digilent]:
    part = HILWaveFormsController() if effective_fixture_mode(request) == "hil" else MockWaveFormsController()
    with connected(part):
        yield part


@pytest.fixture
def ftdi(request: pytest.FixtureRequest) -> Iterator[Ftdi]:
    part = HILFTDIController() if effective_fixture_mode(request) == "hil" else MockFTDIController()
    with connected(part):
        yield part


@pytest.fixture
def saleae(request: pytest.FixtureRequest) -> Iterator[Saleae]:
    part = HILLogic2Controller(*instrument("saleae")) if effective_fixture_mode(request) == "hil" else MockLogic2()
    with connected(part):
        yield part


@pytest.fixture
def camera() -> Iterator[MockThermalCamera]:
    part = MockThermalCamera()
    with connected(part):
        yield part


@pytest.fixture
def iperf() -> Iterator[Iperf]:
    if missing := missing_program():
        pytest.skip(missing)
    part = Iperf()
    with connected(part):
        yield part
