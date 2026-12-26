"""Checks a circuit board while it is still a file: circuits with ngspice, and the files for the factory with Gerbv."""

from __future__ import annotations

import math
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).with_name("pcb")
TIMEOUT = 120
DPI = 508  # 20 points for each millimeter
SCALE = DPI / 25.4
WIDTH = 720  # of the picture in a report
MARGIN = 1.0  # mm around the board in a picture
HARMLESS = "Unknown RS-274X extension"  # Gerbv does not know the names of layers that newer programs write
LAYERS = ((".drl", "#ffffffff"), ("-F_Cu.gbr", "#1c7ed6b0"), ("-B_Cu.gbr", "#f08c00b0"), ("-Edge_Cuts.gbr", "#212529ff"))


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    missing = [name for name in ("ngspice", "gerbv") if not shutil.which(name)]
    return f"sudo apt install --no-install-recommends {' '.join(missing)}" if missing else ""


def run(arguments: list[str], folder: Path, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(arguments, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=TIMEOUT)
    output = done.stdout + done.stderr
    if done.returncode:
        raise RuntimeError(f"{arguments[0]} has failed: {output[-3000:]}")
    return output


@dataclass(frozen=True)
class Curve:
    x: list[float]  # Hz or seconds
    y: list[float]

    def crossing(self, level: float) -> float:
        """Return where the curve crosses a level for the first time, between two points."""
        for x1, x2, y1, y2 in zip(self.x, self.x[1:], self.y, self.y[1:]):
            if y1 != y2 and min(y1, y2) <= level <= max(y1, y2):
                return x1 + (x2 - x1) * (level - y1) / (y2 - y1)
        raise ValueError(f"The curve never reaches {level}")


@dataclass(frozen=True)
class Picture:
    """One layer as points. Row 0 is the lower edge, as in the files."""

    rows: list[bytes]  # 1 where something is drawn

    def drawn(self, x: float, y: float) -> bool:
        """Tell whether something is drawn at a place of the board, in mm."""
        column, row = math.floor((x + MARGIN) * SCALE), math.floor((y + MARGIN) * SCALE)
        return 0 <= row < len(self.rows) and 0 <= column < len(self.rows[row]) and bool(self.rows[row][column])

    def box(self) -> tuple[float, float, float, float]:
        """Return left, lower, right, and upper end of what is drawn, in mm."""
        rows = [index for index, row in enumerate(self.rows) if 1 in row]
        if not rows:
            raise ValueError("Nothing is drawn on this layer")
        left = min(self.rows[index].index(1) for index in rows)
        right = max(self.rows[index].rindex(1) for index in rows) + 1
        return tuple(value / SCALE - MARGIN for value in (left, rows[0], right, rows[-1] + 1))


@dataclass(frozen=True)
class Hole:
    x: float
    y: float
    diameter: float


class PCBTools:
    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="pcb-")

    def disconnect(self) -> None:
        self._folder.cleanup()

    def simulate(self, circuit: str, **values: str) -> Curve:
        """Calculate pcb/<circuit>.cir with ngspice. Values replace those behind .param, for example c="220n"."""
        return self.calculate((FOLDER / f"{circuit}.cir").read_text(encoding="ascii"), **values)

    def calculate(self, text: str, **values: str) -> Curve:
        """The same for the text of a circuit that writes result.txt."""
        folder = Path(tempfile.mkdtemp(dir=self._folder.name))
        for name, value in values.items():
            text, count = re.subn(rf"(?m)^(\.param .*\b{re.escape(name)}=)\S+", lambda match: match[1] + str(value), text)
            if count != 1:
                raise ValueError(f"The circuit has no .param {name}")
        (folder / "circuit.cir").write_text(text, encoding="ascii")
        output = run(["ngspice", "-b", "circuit.cir"], folder)
        result = folder / "result.txt"
        if not result.is_file():
            raise RuntimeError(f"ngspice has calculated nothing: {output[-3000:]}")
        points = [tuple(map(float, line.split()[:2])) for line in result.read_text().splitlines() if line.strip()]
        return Curve([x for x, _ in points], [y for _, y in points])

    def sweep(self, netlist: str, node: str = "OUT") -> Curve:
        """Run the .ac command that a circuit diagram contains, and return a voltage in dB."""
        lines = [line for line in netlist.splitlines() if line.strip().lower() != ".end"]
        return self.calculate("\n".join([*lines, ".control", "run", f"wrdata result.txt vdb({node})", ".endc", ".end", ""]))

    def _export(self, kind: str, files: list[tuple[Path, str]], size: tuple[float, float] | None = None) -> Path:
        target = Path(tempfile.mkdtemp(dir=self._folder.name)) / f"picture.{kind}"
        arguments = ["gerbv", "-x", kind, "-o", str(target), "-b", "#ffffff"]
        if size:
            corner = -MARGIN / 25.4
            width, height = ((value + 2 * MARGIN) / 25.4 for value in size)
            arguments += ["-D", str(DPI), "-B", "0", "-O", f"{corner:.6f};{corner:.6f}", "-W", f"{width:.6f}x{height:.6f}"]
        output = run([*arguments, *(f"-f{color}" for _, color in files), *(str(path) for path, _ in files)], target.parent)
        # Gerbv ends with 0 even if a file is missing or broken.
        errors = [line for line in output.splitlines() if re.search(r"CRITICAL|WARNING|not recognized", line) and HARMLESS not in line]
        if errors or not target.is_file():
            raise RuntimeError(f"Gerbv cannot read the files: {' '.join(errors) or output[-1000:]}")
        return target

    def layer(self, path: Path, size: tuple[float, float]) -> Picture:
        """Draw one file for the factory on a board of this size in mm."""
        return Picture(read_png(self._export("png", [(path, "#000000ff")], size).read_bytes()))

    def drawing(self, folder: Path, name: str = "board") -> str:
        """Return all layers of a board as one SVG picture."""
        svg = self._export("svg", [(folder / f"{name}{end}", color) for end, color in LAYERS]).read_text(encoding="utf-8")
        svg = svg[svg.index("<svg") :]
        width, height = map(float, re.search(r'width="([\d.]+)(?:pt)?" height="([\d.]+)(?:pt)?"', svg).groups())
        size = f'width="{WIDTH}" height="{WIDTH * height / width:.0f}"'  # Gerbv makes it as small as the real board
        svg = re.sub(r'width="[^"]+" height="[^"]+"', size, svg, count=1)
        return svg.replace(">", '><rect width="100%" height="100%" fill="#ffffff"/>', 1)  # also visible on a dark page


def read_png(data: bytes) -> list[bytes]:
    """Return the rows of a PNG picture of Gerbv from the bottom to the top, with 1 for every dark point."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("This is not a PNG picture")
    position, packed, width, kind = 8, b"", 0, 0
    while position < len(data):
        length, name = struct.unpack(">I4s", data[position : position + 8])
        body = data[position + 8 : position + 8 + length]
        if name == b"IHDR":
            width, _, depth, kind, _, _, interlaced = struct.unpack(">IIBBBBB", body)
            if depth != 8 or kind not in (2, 6) or interlaced:
                raise ValueError("Gerbv has saved an unknown kind of PNG picture")
        elif name == b"IDAT":
            packed += body
        position += length + 12
    channels = 3 if kind == 2 else 4
    raw, step, rows = zlib.decompress(packed), width * channels, []
    before = bytearray(step)
    for start in range(0, len(raw), step + 1):
        way, line = raw[start], bytearray(raw[start + 1 : start + 1 + step])
        if way == 1:
            for index in range(channels, step):
                line[index] = (line[index] + line[index - channels]) & 255
        elif way == 2:
            line = bytearray((value + above) & 255 for value, above in zip(line, before))
        elif way:
            for index in range(step):
                left = line[index - channels] if index >= channels else 0
                corner = before[index - channels] if index >= channels else 0
                if way == 3:
                    guess = (left + before[index]) // 2
                else:
                    guess = min((left, before[index], corner), key=lambda value: abs(left + before[index] - corner - value))
                line[index] = (line[index] + guess) & 255
        rows.append(bytes(value < 128 for value in line[::channels]))
        before = line
    return rows[::-1]


def read_drill(path: Path) -> list[Hole]:
    """Read the holes of an Excellon file in mm with decimal points, as KiCad writes it."""
    text = path.read_text(encoding="ascii")
    if "METRIC" not in text:
        raise ValueError(f"{path.name} is not in mm")
    tools = {name: float(size) for name, size in re.findall(r"(?m)^(T\d+)C([\d.]+)", text)}
    holes, tool = [], ""
    for line in text.partition("\n%\n")[2].splitlines():
        if re.fullmatch(r"T\d+", line):
            tool = line
        elif found := re.fullmatch(r"X(-?\d*\.\d*)Y(-?\d*\.\d*)", line):
            holes.append(Hole(float(found[1]), float(found[2]), tools[tool]))
        elif line.startswith("X"):
            raise ValueError(f"{path.name} has a line that is not understood: {line}")
    return holes


def ring(hole: Hole, copper: Picture, x: float = 0, y: float = 0) -> float:
    """Return the smallest width of the copper around a hole in mm, or 0. x and y move the hole, to imitate a mistake."""
    step, widths = 0.5 / SCALE, []
    for degree in range(0, 360, 10):
        across, up = math.cos(math.radians(degree)), math.sin(math.radians(degree))
        width = 0.0
        while width < 5 and copper.drawn(hole.x + x + across * (hole.diameter / 2 + width + step), hole.y + y + up * (hole.diameter / 2 + width + step)):
            width += step
        widths.append(width)
    return min(widths)
