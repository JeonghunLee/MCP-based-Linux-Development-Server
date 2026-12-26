"""UART and JTAG of the target board together, with a profiler of its firmware."""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from conftest import effective_fixture_mode
from fixtures.compose import connected
from profilers import FirmwareProfiler, MockFirmwareProfiler
from test_interfaces.jtag.hil import HILProcessor
from test_interfaces.jtag.mock import MockProcessor
from test_interfaces.uart.hil import HILBoardUART
from test_interfaces.uart.mock import MockBoardUART

FIXTURE_META = {
    "fixture_id": "FIXTURE-018",
    "interfaces": ["USB-UART", "USB-JTAG"],
    "equipments": [],
    "functions": {"USB-UART": ["(FT2232H channel B)"], "USB-JTAG": ["(FT2232H channel A)"]},
    "profilers": ["Firmware"],
    "board": ["serial", "openocd"],
    "modes": {
        "mock": {"enabled": True},
        "hil": {"enabled": True},
    },
}


@dataclass(frozen=True)
class Fixture018:
    uart: MockBoardUART | HILBoardUART
    processor: MockProcessor | HILProcessor  # not connected: only one program can use JTAG at a time
    profiler: MockFirmwareProfiler | FirmwareProfiler
    mode: str


@pytest.fixture
def fixture_018(request: pytest.FixtureRequest) -> Iterator[Fixture018]:
    mode = effective_fixture_mode(request)
    hil = mode == "hil"
    uart = HILBoardUART() if hil else MockBoardUART()
    processor = HILProcessor() if hil else MockProcessor()
    profiler = FirmwareProfiler() if hil else MockFirmwareProfiler()
    with connected(uart, profiler):
        yield Fixture018(uart=uart, processor=processor, profiler=profiler, mode=mode)
