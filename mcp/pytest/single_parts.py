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
from test_interfaces.jtag.hil import HILChipNumber, HILProcessor
from test_interfaces.jtag.mock import MockChipNumber, MockProcessor
from test_interfaces.network.mock import MockNetworkInterface
from test_interfaces.uart.hil import HILBoardUART
from test_interfaces.uart.mock import MockBoardUART

# It is read without starting a test. hil tells whether real hardware works, and board what devices.toml has to describe.
# JTAG has no "instrument": allow_outputs = true would also allow every other test to drive pins. Its permission is a channel
# with only "jtag" in pytest.test_equipments.ftdi.toml, or a board with openocd.
PARTS = {
    "USB-UART": {"field": "interface", "hil": True, "board": ["serial"]},
    "USB-JTAG": {"field": "interface", "hil": True, "board": ["openocd"]},
    "USB-JTAG chain": {"field": "interface", "hil": True},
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
BoardUart = MockBoardUART | HILBoardUART
Processor = MockProcessor | HILProcessor
JtagChain = MockChipNumber | HILChipNumber


@pytest.fixture
def uart(request: pytest.FixtureRequest) -> Iterator[BoardUart]:
    part = HILBoardUART() if effective_fixture_mode(request) == "hil" else MockBoardUART()
    with connected(part):
        yield part


@pytest.fixture
def processor(request: pytest.FixtureRequest) -> Iterator[Processor]:
    part = HILProcessor() if effective_fixture_mode(request) == "hil" else MockProcessor()
    with connected(part):
        yield part


@pytest.fixture
def chip(request: pytest.FixtureRequest) -> Iterator[JtagChain]:
    part = HILChipNumber() if effective_fixture_mode(request) == "hil" else MockChipNumber()
    with connected(part):
        yield part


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
