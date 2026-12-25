"""Write waveforms as VCD (value change dump), which GTKWave, PulseView, and simulators of FPGAs use."""

from collections.abc import Sequence
from dataclasses import dataclass

NANOSECONDS = 1_000_000_000


@dataclass(frozen=True)
class Waves:
    """A recorded waveform of a test: its picture, and all samples for GTKWave."""

    svg: str
    vcd: str = ""


def vcd(signals: Sequence[tuple[str, Sequence[float]]], sample_rate: float, digital: bool = False) -> str:
    """Return the text of a VCD file. Digital signals have 0 and 1, the others voltages. Only changes are written."""
    marks = [chr(ord("!") + index) for index in range(len(signals))]
    kind = "wire 1" if digital else "real 64"
    lines = ["$timescale 1 ns $end", "$scope module capture $end"]
    lines += [f"$var {kind} {mark} {name.replace(' ', '_')} $end" for mark, (name, _) in zip(marks, signals, strict=True)]
    lines += ["$upscope $end", "$enddefinitions $end"]
    last: list[float | None] = [None] * len(signals)
    count = 0
    for count, row in enumerate(zip(*(values for _, values in signals), strict=True), 1):
        changes = [index for index, value in enumerate(row) if value != last[index]]
        if changes:
            lines.append(f"#{round((count - 1) * NANOSECONDS / sample_rate)}")
            lines += [f"{row[index]}{marks[index]}" if digital else f"r{row[index]:.6g} {marks[index]}" for index in changes]
            last = list(row)
    lines.append(f"#{round(count * NANOSECONDS / sample_rate)}")  # so that the last value also has a length
    return "\n".join(lines) + "\n"
