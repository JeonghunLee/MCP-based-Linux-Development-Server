"""Measure voltages with a Digilent device such as the Analog Discovery 2, through the WaveForms SDK.

It only measures. The functions of the SDK that drive outputs or supplies are not used here on purpose, because they
could damage a board. Even so, opening a device ends what another program has left running on it.
"""

import csv
import ctypes
import math
import time
from ctypes import byref, c_byte, c_double, c_int, c_ubyte
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

LIBRARY = "libdwf.so"
SETTLE_SECONDS = 2  # the inputs need this after opening the device and after a change of the range
RANGES = (5, 50)  # volt from the lowest to the highest value, so 50 is -25 V to +25 V
MIN_SAMPLES = 16

_DONE = 2  # DwfStateDone
_SINGLE = 0  # acqmodeSingle
_TRIGGER_NONE, _TRIGGER_ANALOG_IN = 0, 2
_EDGE = 0  # trigtypeEdge
_SLOPES = {"rising": 0, "falling": 1}


@dataclass
class Trigger:
    channel: int
    level: float  # in volt
    edge: str = "rising"
    timeout_seconds: float = 5


@dataclass
class ChannelResult:
    channel: int
    mean: float  # all in volt
    minimum: float
    maximum: float
    rms: float
    frequency_hz: float | None  # None without at least two full periods
    out_of_range: bool  # the real voltage may be higher or lower than the values


class Digilent:
    """One opened device. Its number is "auto" if only one is connected, or the serial number."""

    def __init__(self, number: str) -> None:
        try:
            self._sdk = ctypes.CDLL(LIBRARY)
        except OSError as exc:
            raise ToolError(f"The Digilent WaveForms SDK is not installed: {exc}") from exc
        self.failed = False  # then it has to be opened again, for example after the cable was unplugged
        index = self._find(number)
        self._handle = c_int()
        self._call("FDwfDeviceOpen", c_int(index), byref(self._handle))
        self._settings: tuple | None = None

    def close(self) -> None:
        self._sdk.FDwfDeviceClose(self._handle)

    def _call(self, function: str, *arguments: object) -> None:
        if not getattr(self._sdk, function)(*arguments):
            self.failed = True
            text = ctypes.create_string_buffer(512)
            self._sdk.FDwfGetLastErrorMsg(text)
            reason = " ".join(text.value.decode(errors="replace").split())
            raise ToolError(f"The Digilent device refused {function}: {reason or 'no reason given'}")

    def _find(self, number: str) -> int:
        count = c_int()
        self._call("FDwfEnum", c_int(0), byref(count))
        if count.value == 0:
            raise ToolError("No Digilent device is connected.")
        if number == "auto":
            if count.value > 1:
                raise ToolError(f"{count.value} Digilent devices are connected. Set the serial number in pytest.test_equipments.digilent.toml.")
            index = 0
        else:
            index = next((index for index in range(count.value) if self._number(index) == number), -1)
            if index < 0:
                raise ToolError("The Digilent device with the serial number in pytest.test_equipments.digilent.toml is not connected.")
        in_use = c_int()
        self._call("FDwfEnumDeviceIsOpened", c_int(index), byref(in_use))
        if in_use.value:
            raise ToolError("Another program uses the Digilent device, for example WaveForms. Close it first.")
        return index

    def _number(self, index: int) -> str:
        text = ctypes.create_string_buffer(32)
        self._call("FDwfEnumSN", c_int(index), text)
        return text.value.decode(errors="replace").removeprefix("SN:")

    def capture(
        self, channels: list[int], sample_rate: float, samples: int, range_volts: int, trigger: Trigger | None = None
    ) -> tuple[float, list[list[float]]]:
        """Return the real sample rate and the voltages of each channel. Channels count from 1."""
        self._configure(channels, sample_rate, samples, range_volts, trigger)
        real_rate = c_double()
        self._call("FDwfAnalogInFrequencyGet", self._handle, byref(real_rate))
        self._call("FDwfAnalogInConfigure", self._handle, c_int(0), c_int(1))
        deadline = time.monotonic() + samples / real_rate.value + (trigger.timeout_seconds if trigger else 0) + 2
        state = c_ubyte()
        while True:
            self._call("FDwfAnalogInStatus", self._handle, c_int(1), byref(state))
            if state.value == _DONE:
                break
            if time.monotonic() > deadline:
                self._call("FDwfAnalogInConfigure", self._handle, c_int(0), c_int(0))
                if trigger:
                    raise ToolError(
                        f"Channel {trigger.channel} had no {trigger.edge} edge at {trigger.level:g} V "
                        f"within {trigger.timeout_seconds:g} seconds."
                    )
                raise ToolError("The Digilent device did not finish the measurement.")
            time.sleep(0.005)
        result = []
        for channel in channels:
            values = (c_double * samples)()
            self._call("FDwfAnalogInStatusData", self._handle, c_int(channel - 1), values, c_int(samples))
            result.append(list(values))
        return real_rate.value, result

    def _configure(
        self, channels: list[int], sample_rate: float, samples: int, range_volts: int, trigger: Trigger | None
    ) -> None:
        count, smallest, largest, slowest, fastest = c_int(), c_int(), c_int(), c_double(), c_double()
        self._call("FDwfAnalogInChannelCount", self._handle, byref(count))
        self._call("FDwfAnalogInBufferSizeInfo", self._handle, byref(smallest), byref(largest))
        self._call("FDwfAnalogInFrequencyInfo", self._handle, byref(slowest), byref(fastest))
        if wrong := [channel for channel in channels if not 1 <= channel <= count.value]:
            raise ToolError(f"The device has channels 1 to {count.value}, not {wrong[0]}.")
        if not max(MIN_SAMPLES, smallest.value) <= samples <= largest.value:
            raise ToolError(f"The device can take {max(MIN_SAMPLES, smallest.value)} to {largest.value} samples.")
        if not slowest.value <= sample_rate <= fastest.value:
            raise ToolError(f"The sample rate must be {slowest.value:g} to {fastest.value:g} Hz.")

        for index in range(count.value):
            self._call("FDwfAnalogInChannelEnableSet", self._handle, c_int(index), c_int(index + 1 in channels))
            self._call("FDwfAnalogInChannelOffsetSet", self._handle, c_int(index), c_double(0))
            self._call("FDwfAnalogInChannelRangeSet", self._handle, c_int(index), c_double(range_volts))
        self._call("FDwfAnalogInAcquisitionModeSet", self._handle, c_int(_SINGLE))
        self._call("FDwfAnalogInFrequencySet", self._handle, c_double(sample_rate))
        self._call("FDwfAnalogInBufferSizeSet", self._handle, c_int(samples))
        self._call("FDwfAnalogInTriggerSourceSet", self._handle, c_byte(_TRIGGER_ANALOG_IN if trigger else _TRIGGER_NONE))
        if trigger:
            self._call("FDwfAnalogInTriggerAutoTimeoutSet", self._handle, c_double(0))  # never without the edge
            self._call("FDwfAnalogInTriggerTypeSet", self._handle, c_int(_EDGE))
            self._call("FDwfAnalogInTriggerChannelSet", self._handle, c_int(trigger.channel - 1))
            self._call("FDwfAnalogInTriggerLevelSet", self._handle, c_double(trigger.level))
            self._call("FDwfAnalogInTriggerConditionSet", self._handle, c_int(_SLOPES[trigger.edge]))
            # The position is the middle of the samples. This way, a tenth of them is from before the edge.
            self._call("FDwfAnalogInTriggerPositionSet", self._handle, c_double(0.4 * samples / sample_rate))
        else:
            self._call("FDwfAnalogInTriggerPositionSet", self._handle, c_double(0))

        settings = (range_volts, tuple(channels))
        if settings != self._settings:
            self._call("FDwfAnalogInConfigure", self._handle, c_int(1), c_int(0))
            time.sleep(SETTLE_SECONDS)
            self._settings = settings


def describe(channel: int, values: list[float], sample_rate: float, range_volts: int) -> ChannelResult:
    lowest, highest = min(values), max(values)
    return ChannelResult(
        channel=channel,
        mean=round(math.fsum(values) / len(values), 4),
        minimum=round(lowest, 4),
        maximum=round(highest, 4),
        rms=round(math.sqrt(math.fsum(value * value for value in values) / len(values)), 4),
        frequency_hz=_frequency(values, lowest, highest, sample_rate, range_volts),
        out_of_range=max(-lowest, highest) >= 0.49 * range_volts,
    )


def _frequency(values: list[float], lowest: float, highest: float, sample_rate: float, range_volts: int) -> float | None:
    """Count rising edges. An edge has to cross a band in the middle, so that noise does not count."""
    swing = highest - lowest
    if swing < 0.01 * range_volts:  # only noise
        return None
    low, high = lowest + 0.35 * swing, lowest + 0.65 * swing
    edges, armed = [], False
    for index, value in enumerate(values):
        if value < low:
            armed = True
        elif value > high and armed:
            edges.append(index)
            armed = False
    if len(edges) < 3:
        return None
    return float(f"{(len(edges) - 1) * sample_rate / (edges[-1] - edges[0]):.4g}")


def write_csv(path: Path, channels: list[int], sample_rate: float, columns: list[list[float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["seconds", *(f"channel_{channel}_volt" for channel in channels)])
        for index, row in enumerate(zip(*columns, strict=True)):
            writer.writerow([f"{index / sample_rate:.9g}", *(f"{value:.5g}" for value in row)])
