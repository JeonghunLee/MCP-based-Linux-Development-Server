"""Shared result types for the mock and hardware WaveForms controllers."""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from itertools import pairwise
from statistics import fmean, pstdev


def _frequency(rising: list[int], sample_rate: float) -> float:
    if len(rising) < 2:
        return 0.0
    return sample_rate * (len(rising) - 1) / (rising[-1] - rising[0])


@dataclass(frozen=True)
class Voltage:
    dc: float
    ac_rms: float
    true_rms: float


@dataclass(frozen=True)
class Impedance:
    magnitude: float
    phase_degrees: float


@dataclass(frozen=True)
class ScopeCapture:
    sample_rate: float
    channels: tuple[tuple[float, ...], ...]

    def mean(self, channel: int) -> float:
        return fmean(self.channels[channel])

    def noise(self, channel: int) -> float:
        return pstdev(self.channels[channel])

    def amplitude(self, channel: int) -> float:
        return (max(self.channels[channel]) - min(self.channels[channel])) / 2

    def resolution(self, channel: int) -> float:
        """Return the smallest step between two measured levels."""
        levels = sorted(set(self.channels[channel]))
        return min((high - low for low, high in pairwise(levels) if high - low > 1e-9), default=0.0)

    def voltage(self, channel: int) -> Voltage:
        dc, ac_rms = self.mean(channel), self.noise(channel)
        return Voltage(dc, ac_rms, math.hypot(dc, ac_rms))

    def phasor(self, channel: int, frequency: float) -> complex:
        """Return the amplitude and phase at one frequency with a Hann window."""
        samples = self.channels[channel]
        count = len(samples)
        middle = self.mean(channel)
        turn = -2j * math.pi * frequency / self.sample_rate
        total = sum(
            (value - middle) * (0.5 - 0.5 * math.cos(2 * math.pi * index / count)) * cmath.exp(turn * index)
            for index, value in enumerate(samples)
        )
        return 4 * total / count

    def level(self, channel: int, frequency: float) -> float:
        return abs(self.phasor(channel, frequency))

    def phase_degrees(self, frequency: float) -> float:
        """Return how far channel 2 leads channel 1."""
        return math.degrees(cmath.phase(self.phasor(1, frequency) / self.phasor(0, frequency)))

    def distortion(self, channel: int, frequency: float, harmonics: int = 5) -> float:
        """Return the total harmonic distortion as a ratio of the fundamental."""
        others = (self.level(channel, frequency * order) for order in range(2, harmonics + 1))
        return math.hypot(*others) / self.level(channel, frequency)

    def frequency(self, channel: int) -> float:
        samples = self.channels[channel]
        middle = self.mean(channel)
        margin = self.amplitude(channel) / 4
        rising: list[int] = []
        armed = False
        for index, value in enumerate(samples):
            if value < middle - margin:
                armed = True
            elif armed and value > middle + margin:
                rising.append(index)
                armed = False
        return _frequency(rising, self.sample_rate)


@dataclass(frozen=True)
class LogicCapture:
    sample_rate: float
    words: tuple[int, ...]

    def levels(self, pin: int) -> list[int]:
        return [word >> pin & 1 for word in self.words]

    def frequency(self, pin: int) -> float:
        return _frequency(self.rising_edges(pin), self.sample_rate)

    def rising_edges(self, pin: int) -> list[int]:
        levels = self.levels(pin)
        return [index for index in range(1, len(levels)) if levels[index] > levels[index - 1]]

    def duty(self, pin: int) -> float:
        return fmean(self.levels(pin))

    def shortest_pulse(self, pin: int) -> float:
        """Return the seconds of the shortest level between two edges. For a UART this is one bit, if the data has single bits."""
        levels = self.levels(pin)
        edges = [index for index in range(1, len(levels)) if levels[index] != levels[index - 1]]
        if len(edges) < 2:
            raise ValueError(f"DIO {pin} has no pulse")
        return min(after - before for before, after in zip(edges, edges[1:])) / self.sample_rate

    def decode_uart(self, pin: int, baudrate: int) -> bytes:
        """Return the bytes of a UART with 8 data bits, no parity, and one stop bit."""
        levels, bit = self.levels(pin), self.sample_rate / baudrate
        data, index = bytearray(), 1
        while index < len(levels):
            if not (levels[index - 1] and not levels[index]):  # a start bit begins with a falling edge
                index += 1
                continue
            middles = [int(index + (number + 0.5) * bit) for number in range(1, 10)]
            if middles[-1] >= len(levels):
                break
            if not levels[middles[-1]]:
                raise ValueError("A stop bit is missing: is the baud rate right?")
            data.append(sum(levels[middle] << number for number, middle in enumerate(middles[:8])))
            index = middles[-1]
        return bytes(data)
