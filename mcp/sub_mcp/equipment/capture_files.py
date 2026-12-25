"""Save a recorded waveform as CSV, for MATLAB, and for GTKWave, and draw the important part of it."""

import csv
import struct
from pathlib import Path

from sub_mcp.equipment.capture_svg import line_chart
from sub_mcp.equipment.capture_vcd import vcd

PERIODS = 4  # of a repeating signal in the picture


def important_part(columns: list[list[float]], frequencies: list[float | None], sample_rate: float, flat: float) -> range | None:
    """Return the samples to draw: some periods, or the place of a sudden change. None if nothing changes.

    flat is the change in volt that is only noise.
    """
    count = len(columns[0])
    changing = [index for index, values in enumerate(columns) if max(values) - min(values) >= flat]
    if not changing:
        return None
    if known := [frequencies[index] for index in changing if frequencies[index]]:
        return range(min(count, max(16, round(PERIODS * sample_rate / min(known)))))
    step = max(1, count // 200)
    width, best = max(16, count // 10), (0.0, 0)
    for index in changing:
        values = columns[index]
        swing = max(values) - min(values)
        change, place = max((abs(values[i + step] - values[i]) / swing, i) for i in range(count - step))
        best = max(best, (change, place))
    if best[0] < 0.5:
        return range(count)  # a slow change is visible only as a whole
    first = min(max(0, best[1] + step // 2 - width // 2), count - width)
    return range(first, first + width)


def save_capture(
    base: Path, title: str, channels: list[int], sample_rate: float, columns: list[list[float]], part: range | None
) -> dict[str, str]:
    """Write all samples to base.csv, base.mat, and base.vcd, and draw part in base.svg, if there is one. Return the paths."""
    base.parent.mkdir(parents=True, exist_ok=True)
    files = {kind: base.with_name(f"{base.name}.{kind}") for kind in ("csv", "mat", "vcd", *(["svg"] if part else []))}
    write_csv(files["csv"], channels, sample_rate, columns)
    if part:
        files["svg"].write_text(draw(title, channels, sample_rate, columns, part), encoding="utf-8")
    write_mat(files["mat"], channels, sample_rate, columns)
    signals = [(f"Channel {channel} (V)", values) for channel, values in zip(channels, columns, strict=True)]
    files["vcd"].write_text(vcd(signals, sample_rate), encoding="ascii")
    return {kind: str(path) for kind, path in files.items()}


def write_csv(path: Path, channels: list[int], sample_rate: float, columns: list[list[float]]) -> None:
    """Use the names of the columns that the program WaveForms uses, so that both can work with the same files."""
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Time (s)", *(f"Channel {channel} (V)" for channel in channels)])
        for index, row in enumerate(zip(*columns, strict=True)):
            writer.writerow([f"{index / sample_rate:.9g}", *(f"{value:.5g}" for value in row)])


def draw(title: str, channels: list[int], sample_rate: float, columns: list[list[float]], part: range) -> str:
    duration = part.stop / sample_rate
    unit, factor = ("s", 1) if duration >= 1 else ("ms", 1e3) if duration >= 1e-3 else ("µs", 1e6)
    times = [index / sample_rate * factor for index in part]
    series = [(f"Channel {channel}", times, values[part.start : part.stop]) for channel, values in zip(channels, columns, strict=True)]
    return line_chart(title, f"Time ({unit})", "Voltage (V)", series)


def write_mat(path: Path, channels: list[int], sample_rate: float, columns: list[list[float]]) -> None:
    """Write a MAT-file of level 4. It is simple, and MATLAB, Octave, and SciPy load it."""
    variables = {"sample_rate_hz": [sample_rate], "seconds": [index / sample_rate for index in range(len(columns[0]))]}
    variables |= {f"channel_{channel}_volt": values for channel, values in zip(channels, columns, strict=True)}
    with path.open("xb") as file:
        for name, values in variables.items():
            text = name.encode("ascii") + b"\0"
            # Type 0 is a full matrix of little-endian doubles, here with one column and no imaginary part.
            file.write(struct.pack("<5i", 0, len(values), 1, 0, len(text)) + text + struct.pack(f"<{len(values)}d", *values))
