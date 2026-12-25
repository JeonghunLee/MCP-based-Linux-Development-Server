"""Analyze the pictures of a thermal camera that looks at a target board: lnxdev-thermal IMAGE.csv

It needs no camera: every camera program can save the temperatures as CSV, one number in degree Celsius for each pixel.
The numbers are printed as "name value", so that a step of a pipeline can check them with --max.
"""

import argparse
import math
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from main_mcp.process_name import show_command
from sub_mcp.equipment.capture_svg import heat_map

MIN_COLUMNS = 8  # fewer numbers in a line are a header, such as "Emissivity;0.95"
ABSOLUTE_ZERO = -273.15


@dataclass(frozen=True)
class Area:
    """A part of the picture, for example where the processor of the board is. x and y count from the top left, from 0."""

    name: str
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class HotSpot:
    x: int  # of the hottest pixel
    y: int
    highest: float
    pixels: int


@dataclass(frozen=True)
class ThermalImage:
    rows: tuple[tuple[float, ...], ...]  # degree Celsius, from the top

    def __post_init__(self) -> None:
        if not self.rows or not self.rows[0] or len({len(row) for row in self.rows}) != 1:
            raise ValueError("every line of a thermal image needs the same number of temperatures")
        if not all(math.isfinite(value) and value > ABSOLUTE_ZERO for row in self.rows for value in row):
            raise ValueError("a thermal image can only have temperatures in degree Celsius")

    @property
    def width(self) -> int:
        return len(self.rows[0])

    @property
    def height(self) -> int:
        return len(self.rows)

    def hottest(self) -> tuple[float, int, int]:
        """Return the highest temperature with its x and y."""
        value, y, x = max((value, -y, -x) for y, row in enumerate(self.rows) for x, value in enumerate(row))
        return value, -x, -y

    def lowest(self) -> float:
        return min(map(min, self.rows))

    def mean(self) -> float:
        return sum(map(sum, self.rows)) / (self.width * self.height)

    def part(self, area: Area) -> "ThermalImage":
        if min(area.x, area.y) < 0 or min(area.width, area.height) < 1 or area.x + area.width > self.width or area.y + area.height > self.height:
            raise ValueError(f"the area {area.name} is outside of the image of {self.width} x {self.height} pixels")
        return ThermalImage(tuple(row[area.x : area.x + area.width] for row in self.rows[area.y : area.y + area.height]))

    def rise_since(self, before: "ThermalImage") -> "ThermalImage":
        """Return how much warmer each pixel is. The camera and the board must not have moved in between."""
        if (self.width, self.height) != (before.width, before.height):
            raise ValueError("both thermal images need the same size")
        return ThermalImage(tuple(tuple(now - old for now, old in zip(*rows)) for rows in zip(self.rows, before.rows)))

    def hot_spots(self, limit: float) -> list[HotSpot]:
        """Return the connected places above a temperature, the hottest one first."""
        left = {(x, y) for y, row in enumerate(self.rows) for x, value in enumerate(row) if value > limit}
        spots = []
        while left:
            waiting, spot = [left.pop()], []
            while waiting:
                x, y = waiting.pop()
                spot.append((self.rows[y][x], x, y))
                near = {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & left
                left -= near
                waiting += near
            highest, x, y = max(spot)
            spots.append(HotSpot(x, y, highest, len(spot)))
        return sorted(spots, key=lambda spot: spot.highest, reverse=True)


def read_csv(path: Path) -> ThermalImage:
    """Read the CSV file of a camera program. Lines before the temperatures are skipped."""
    rows = []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        separator = next((mark for mark in (";", "\t", ",") if mark in line), ",")
        cells = [cell.strip().strip('"') for cell in line.strip().strip(separator).split(separator)]
        try:
            row = tuple(float(cell.replace(",", ".")) for cell in cells)
        except ValueError:
            continue
        if len(row) >= MIN_COLUMNS:
            rows.append(row)
    if not rows:
        raise ValueError(f"{path} has no lines with at least {MIN_COLUMNS} temperatures")
    return ThermalImage(tuple(rows))


def final_temperature(temperatures: Sequence[float], seconds_between: float) -> tuple[float, float]:
    """Return the temperature at which a board that warms up will stay, and its time constant in seconds.

    It assumes constant power, so that the rest of the way shrinks by the same factor in the same time. After three time
    constants, 95 % of the rise is over. So a test does not have to wait until the board is warm.
    """
    step = len(temperatures) // 3  # a long step makes the noise of the camera less important
    if step < 2:
        raise ValueError("at least 6 temperatures are needed")
    before, after = temperatures[:-step], temperatures[step:]
    mean_before, mean_after = sum(before) / len(before), sum(after) / len(after)
    spread = sum((old - mean_before) ** 2 for old in before)
    factor = sum((old - mean_before) * (new - mean_after) for old, new in zip(before, after, strict=True)) / spread if spread else 0
    if not 0 < factor < 0.99:
        raise ValueError("the temperatures do not approach a final value yet")
    return (mean_after - factor * mean_before) / (1 - factor), -step * seconds_between / math.log(factor)


def parse_area(text: str) -> Area:
    match = re.fullmatch(r"([A-Za-z_][\w.-]*)=(\d+),(\d+),(\d+),(\d+)", text)
    if not match:
        raise argparse.ArgumentTypeError(f"{text!r} is not an area such as cpu=40,30,20,15 (x, y, width, height)")
    return Area(match[1], *map(int, match.groups()[1:]))


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-thermal", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image", type=Path, help="CSV file with one temperature for each pixel")
    parser.add_argument("--before", type=Path, help="an earlier image of the same view: also tell how much warmer it became")
    parser.add_argument("--area", type=parse_area, action="append", default=[], metavar="NAME=X,Y,WIDTH,HEIGHT",
                        help="a part of the board, such as cpu=40,30,20,15; can be repeated")  # fmt: skip
    parser.add_argument("--limit", type=float, help="list the places above this temperature, and count them as hot_spots")
    parser.add_argument("--svg", type=Path, help="draw the image with its areas")
    arguments = parser.parse_args()
    show_command()
    try:
        image = read_csv(arguments.image)
        rise = image.rise_since(read_csv(arguments.before)) if arguments.before else None
        highest, x, y = image.hottest()
        lines = [f"size {image.width} x {image.height} pixels", f"highest {highest:.2f} at x={x} y={y}"]
        lines += [f"mean {image.mean():.2f}", f"lowest {image.lowest():.2f}"]
        if rise:
            lines.append("rise {:.2f} at x={} y={}".format(*rise.hottest()))
        for area in arguments.area:
            lines.append(f"{area.name} {image.part(area).hottest()[0]:.2f}")
            if rise:
                lines.append(f"{area.name}_rise {rise.part(area).hottest()[0]:.2f}")
        if arguments.limit is not None:
            spots = image.hot_spots(arguments.limit)
            lines.append(f"hot_spots {len(spots)}")
            lines += [f"  {spot.highest:.2f} at x={spot.x} y={spot.y}, {spot.pixels} pixels" for spot in spots[:10]]
        if arguments.svg:
            arguments.svg.parent.mkdir(parents=True, exist_ok=True)
            areas = [(area.name, area.x, area.y, area.width, area.height) for area in arguments.area]
            arguments.svg.write_text(heat_map(f"{arguments.image.stem}, highest {highest:.1f} °C", image.rows, areas), encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"lnxdev-thermal: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
