"""Write waveforms as VCD (value change dump), which GTKWave, PulseView, and simulators of FPGAs use."""

import re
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


UNITS = {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1.0, "ps": 1e-3, "fs": 1e-6}


def read_vcd(text: str) -> dict[str, list[tuple[float, int | None]]]:
    """Return each change of the signals of the top module: (time in ns, value). None is unknown or not driven."""
    header, _, body = text.partition("$enddefinitions")
    number, unit = re.search(r"\$timescale\s+(\d+)\s*(\w+)", header).groups()
    step = int(number) * UNITS[unit]
    names: dict[str, list[str]] = {}
    depth = 0
    for words in (part.split() for part in header.split("$end")):
        if words[:1] == ["$scope"]:
            depth += 1
        elif words[:1] == ["$upscope"]:
            depth -= 1
        elif words[:1] == ["$var"] and depth == 1 and words[1] in ("wire", "reg"):
            names.setdefault(words[3], []).append(words[4])
    signals: dict[str, list[tuple[float, int | None]]] = {name: [] for same in names.values() for name in same}
    time, words = 0.0, iter(body.split()[1:])
    for word in words:
        if word[0] == "#":
            time = int(word[1:]) * step
            continue
        if word[0] in "bB":
            value, mark = word[1:], next(words)
        elif word[0] in "01xXzZ":
            value, mark = word[0], word[1:]
        elif word[0] in "rR":
            next(words)
            continue
        else:
            continue  # $dumpvars and $end
        for name in names.get(mark, ()):
            signals[name].append((time, int(value, 2) if set(value) <= {"0", "1"} else None))
    return signals
