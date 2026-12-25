"""What a Saleae logic analyzer has recorded: levels and voltages, read from the CSV files that Logic 2 exports."""

from __future__ import annotations

import csv
import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from sub_mcp.equipment.capture_svg import line_chart, logic_chart
from sub_mcp.equipment.capture_vcd import Waves, vcd

POINTS = 2000  # in a picture


@dataclass(frozen=True)
class SaleaeCapture:
    seconds: float
    digital: dict[int, list[tuple[float, int]]] = field(default_factory=dict)  # start level, then each change: (time, level)
    analog: dict[int, tuple[list[float], list[float]]] = field(default_factory=dict)  # times, voltages

    def metrics(self) -> dict[str, float]:
        """Return the numbers that the limits of a board can check. A signal without two rising edges has no frequency."""
        found: dict[str, float] = {}
        for channel, changes in self.digital.items():
            found[f"D{channel}_edges"] = len(changes) - 1
            if len(changes) > 1:
                found[f"D{channel}_first_edge"] = changes[1][0]
            rises = [time for time, level in changes[1:] if level]
            if len(rises) > 1:
                found[f"D{channel}_hertz"] = (len(rises) - 1) / (rises[-1] - rises[0])
        for channel, (_, volts) in self.analog.items():
            found[f"A{channel}_min"], found[f"A{channel}_max"] = min(volts), max(volts)
        return found

    def level(self, channel: int, time: float) -> int:
        level = self.digital[channel][0][1]
        for moment, new in self.digital[channel]:
            if moment > time:
                break
            level = new
        return level

    def digital_waves(self, title: str) -> Waves:
        rate = POINTS / self.seconds
        signals = [(f"D{channel}", self._levels(channel, rate)) for channel in self.digital]
        return Waves(logic_chart(title, signals, rate), vcd(signals, rate, digital=True))

    def _levels(self, channel: int, rate: float) -> list[int]:
        changes, levels, position = self.digital[channel], [], 0
        for index in range(POINTS):
            while position + 1 < len(changes) and changes[position + 1][0] <= index / rate:
                position += 1
            levels.append(changes[position][1])
        return levels

    def analog_waves(self, title: str) -> Waves:
        series = []
        for channel, (times, volts) in self.analog.items():
            step = max(1, len(times) // POINTS)
            series.append((f"A{channel}", [time * 1e3 for time in times[::step]], volts[::step]))
        return Waves(line_chart(title, "Time (ms)", "Voltage (V)", series))


def read_capture(folder: Path, digital: Sequence[int], analog: Sequence[int], seconds: float) -> SaleaeCapture:
    """Read digital.csv and analog.csv of Logic 2."""
    levels: dict[int, list[tuple[float, int]]] = {channel: [] for channel in digital}
    if digital:
        for time, row in _rows(folder / "digital.csv", digital):
            if any(value not in ("0", "1") for value in row.values()):
                break  # Logic 2 marks the end of a recording with X
            for channel, value in row.items():
                if not levels[channel] or levels[channel][-1][1] != int(value):
                    levels[channel].append((time, int(value)))
        if not all(levels.values()):
            raise ValueError("digital.csv of Logic 2 has no levels")
    voltages: dict[int, tuple[list[float], list[float]]] = {channel: ([], []) for channel in analog}
    if analog:
        for time, row in _rows(folder / "analog.csv", analog):
            for channel, value in row.items():
                if value:
                    voltages[channel][0].append(time)
                    voltages[channel][1].append(_number(value))
        if not all(volts for _, volts in voltages.values()):
            raise ValueError("analog.csv of Logic 2 has no voltages")
    return SaleaeCapture(seconds, levels, voltages)


def _number(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(f"Logic 2 exported {text!r} instead of a number")
    return number


def _rows(path: Path, channels: Sequence[int]) -> Iterator[tuple[float, dict[int, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, skipinitialspace=True)
        names = {channel: f"Channel {channel}" for channel in channels}
        if missing := [name for name in ("Time [s]", *names.values()) if name not in (reader.fieldnames or [])]:
            raise ValueError(f"{path.name} of Logic 2 has no column {missing[0]!r}. Channels must not have names of their own.")
        last = -math.inf
        for row in reader:
            time = _number(row["Time [s]"])
            if time < last:
                raise ValueError(f"{path.name} of Logic 2 is not in the order of time")
            last = time
            yield time, {channel: row[name].strip() for channel, name in names.items()}
