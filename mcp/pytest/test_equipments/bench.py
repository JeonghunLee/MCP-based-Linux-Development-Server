"""A bench: a board, its power supply, a Saleae logic analyzer, and other instruments that measure one value.

The bench has no numbers of its own. The board in devices.toml has the limits, and each name says what is measured:

    voltage, current                       at the output of the power supply
    D0_edges, D0_hertz, D0_first_edge      channel 0 of the Saleae, digital; the first edge is the time after power on
    A0_min, A0_max                         channel 0 of the Saleae, analog
    DIO3                                   level of pin 3 of the Digilent, 0 or 1, after the pins in "drive" of the board
    dmm-1                                  the answer to "query" of the instrument with this name
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from contextlib import ExitStack
from fnmatch import fnmatchcase

from main_mcp.config import load_config
from sub_mcp.equipment.scpi import PowerSupply, Scpi

from .digilent.hil import HILWaveFormsController
from .saleae.captures import SaleaeCapture
from .saleae.hil import HILLogic2Controller

OFF_SECONDS = 1.0
SETTLE_SECONDS = 0.5
DRIVE_SECONDS = 0.05  # each level of a pin in "drive"
OFF_VOLTS = 0.5  # a board without power has less

Limits = dict[str, dict[str, float]]


def bench_board() -> tuple[str, Limits]:
    """Return the board with limits: the one of the pipeline, or else the only one in devices.toml."""
    boards = {name: entry.limits for name, entry in load_config().devices.items() if entry.limits}
    if (name := os.environ.get("DEVICE")) in boards:
        return name, boards[name]
    if len(boards) != 1:
        raise RuntimeError(f"devices.toml needs exactly one board with limits for these tests, not {len(boards)}.")
    return next(iter(boards.items()))


def missing_limit(pattern: str) -> str:
    """Return why a test of the bench cannot run, or "" if the board has a limit for it."""
    name, limits = bench_board()
    if select(limits, pattern):
        return ""
    example = "the name of an instrument with a query" if pattern == "other" else pattern.split("|")[0].replace("*", "0")
    return f"a limit of {name} in devices.toml: {example}"


def select(limits: Limits, pattern: str) -> Limits:
    """Return the limits whose name matches: "D*_hertz|D*_edges", or "other" for instruments with a query."""
    if pattern == "other":
        return {name: limit for name, limit in limits.items() if not re.fullmatch(r"voltage|current|[DA]\d+_\w+|DIO\d+", name)}
    return {name: limit for name, limit in limits.items() if any(fnmatchcase(name, one) for one in pattern.split("|"))}


class Bench:
    """Switches the board on when it is connected, and off at the end, also after a failure."""

    def __init__(self) -> None:
        self.limits: Limits = {}
        self.max_current = 0.0
        self.supply: PowerSupply | None = None
        self.saleae: HILLogic2Controller | None = None
        self.digilent: HILWaveFormsController | None = None
        self.drive: dict[str, list[int]] = {}
        self.meters: dict[str, Callable[[], float]] = {}
        self.pause: Callable[[float], None] = time.sleep

    def disconnect(self) -> None:
        if self.supply is not None:
            self.supply.switch(on=False)

    def power(self, on: bool) -> tuple[float, float]:
        """Switch the board, wait until the supply is stable, and return its voltage and current."""
        self.supply.switch(on)
        self.pause(SETTLE_SECONDS)
        volts, amperes = self.supply.measure()
        if on and amperes > self.max_current:
            self.supply.switch(on=False)
            raise AssertionError(f"The board needs {amperes:g} A, more than max_current = {self.max_current:g}. Switched off.")
        return volts, amperes

    def cycle(self) -> tuple[float, float]:
        self.supply.switch(on=False)
        self.pause(OFF_SECONDS)
        return self.power(on=True)

    def record(self, limits: Limits) -> SaleaeCapture:
        """Record the channels that have limits, beginning just before the board is switched on."""
        if self.saleae is None:
            raise RuntimeError("These tests need a Saleae with logic2 in pytest.test_equipments.saleae.toml.")
        channels = {kind: sorted({int(m[1]) for name in limits if (m := re.fullmatch(rf"{kind}(\d+)_\w+", name))}) for kind in "DA"}
        self.supply.switch(on=False)
        self.pause(OFF_SECONDS)
        return self.saleae.capture(channels["D"], channels["A"], during=lambda: self.supply.switch(on=True))

    def drive_and_read(self) -> dict[str, float]:
        """Give each pin in "drive" its levels one after another, and return the levels of the pins that have limits."""
        if self.digilent is None:
            raise RuntimeError("These tests need a Digilent in equipments of the board.")
        mask = sum(1 << int(name[3:]) for name in self.drive)
        levels = 0 if self.drive else self.digilent.drive_pins(0, 0)
        for step in range(max(map(len, self.drive.values()), default=0)):
            value = sum(values[min(step, len(values) - 1)] << int(name[3:]) for name, values in self.drive.items())
            levels = self.digilent.drive_pins(mask, value)
            self.pause(DRIVE_SECONDS)
        if self.drive:
            levels = self.digilent.drive_pins(mask, value)  # what the board answers after the last level
        return {name: levels >> int(name[3:]) & 1 for name in select(self.limits, "DIO*")}

    def measure_others(self) -> dict[str, float]:
        """Ask each instrument that has a limit."""
        names = select(self.limits, "other")
        if missing := [name for name in names if name not in self.meters]:
            raise RuntimeError(f"There is a limit for {missing[0]}, but no instrument of this name with scpi and query.")
        return {name: self.meters[name]() for name in names}

    def outside(self, values: dict[str, float], limits: Limits) -> list[str]:
        """Return what is missing or outside of its limits."""
        wrong = []
        for name, limit in limits.items():
            low, high = limit.get("min", float("-inf")), limit.get("max", float("inf"))
            if name not in values:
                wrong.append(f"{name} could not be measured")
            elif not low <= values[name] <= high:
                wrong.append(f"{name} = {values[name]:g} is not from {low:g} to {high:g}")
        return wrong


class HILBench(Bench):
    """The real bench. Each instrument is opened once and closed in the reverse order."""

    def connect(self) -> None:
        name, self.limits = bench_board()
        devices = load_config().devices
        power = devices[name].power
        if power is None:
            raise RuntimeError(f"{name} needs power = {{ supply = ..., max_current = ... }} in devices.toml.")
        self.max_current = power.max_current
        with ExitStack() as stack:
            supply = devices[power.supply]
            self.supply = PowerSupply(stack.enter_context(Scpi(supply.scpi, supply.baudrate)), power.channel)
            for other in select(self.limits, "other"):
                entry = devices.get(other)
                if entry is not None and entry.scpi and entry.query:
                    connection = stack.enter_context(Scpi(entry.scpi, entry.baudrate))
                    self.meters[other] = lambda ask=connection.query, query=entry.query: float(ask(query))
            analyzers = {key: entry for key, entry in devices.items() if entry.logic2}
            if len(analyzers) > 1:
                raise RuntimeError("Only one Saleae can have logic2 for these tests.")
            for key, entry in analyzers.items():
                if any(re.match(r"[DA]\d", limit) for limit in self.limits):
                    saleae = HILLogic2Controller(key, entry)
                    saleae.connect()
                    stack.callback(saleae.disconnect)
                    self.saleae = saleae
            self.drive = devices[name].drive
            if select(self.limits, "DIO*"):
                self.digilent = HILWaveFormsController()
                self.digilent.connect()
                stack.callback(self.digilent.disconnect)
            stack.push(lambda *_: self._off())
            self._stack = stack.pop_all()

    def _off(self) -> None:
        super().disconnect()

    def disconnect(self) -> None:
        self._stack.close()


class MockSupply:
    def __init__(self) -> None:
        self.on = False

    def switch(self, on: bool) -> None:
        self.on = on

    def measure(self) -> tuple[float, float]:
        return (3.31, 0.12) if self.on else (0.02, 0.0)


class MockLogic2Controller:
    """A board that starts 200 ms after power on: channel 0 is a clock of 1 kHz, analog channel 0 a supply that rises."""

    seconds = 0.5

    def capture(self, digital: list[int], analog: list[int], during: Callable[[], None]) -> SaleaeCapture:
        during()
        clock = [(0.0, 0)] + [(0.2 + number * 0.0005, 1 - number % 2) for number in range(600)]
        times = [number / 1000 for number in range(500)]
        volts = [min(3.3, 0.66 * number) for number in range(500)]
        return SaleaeCapture(self.seconds, dict.fromkeys(digital, clock), dict.fromkeys(analog, (times, volts)))


class MockPins:
    """A board that answers on DIO 1 with the level of DIO 0."""

    def drive_pins(self, mask: int, value: int) -> int:
        return value & mask | (value & 1) << 1


class MockBench(Bench):
    def connect(self) -> None:
        self.limits = {
            "voltage": {"min": 3.2, "max": 3.4},
            "current": {"min": 0.05, "max": 0.3},
            "D0_edges": {"min": 100},
            "D0_hertz": {"min": 990, "max": 1010},
            "D0_first_edge": {"max": 0.3},
            "A0_min": {"min": -0.1},
            "A0_max": {"min": 3.2, "max": 3.4},
            "DIO1": {"min": 1, "max": 1},
            "dmm-1": {"min": 1.7, "max": 1.9},
        }
        self.max_current = 0.5
        self.supply, self.saleae, self.digilent = MockSupply(), MockLogic2Controller(), MockPins()
        self.drive = {"DIO0": [0, 1]}
        self.meters = {"dmm-1": lambda: 1.8 if self.supply.on else 0.0}
        self.pause = lambda seconds: None
