"""Calculates what the copper of a board does by itself: resistance and inductance with FastHenry, capacitance with FastCap.

The track lies in air above a wide return, both of copper with the usual thickness. All lengths are in mm.
"""

from __future__ import annotations

import math
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from test_tools.pcb_tools import run

THICKNESS = 0.035  # of the copper
CONDUCTIVITY = 5.8e7  # of copper, S/m
LIGHT = 299_792_458  # m/s
FAST = 1e9  # Hz: the current flows only at the surface
SHORT, LONG = 10.0, 30.0  # the difference of two tracks is free of what happens at the ends


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    missing = [name for name in ("fasthenry", "fastcap") if not shutil.which(name)]
    return f"{' and '.join(missing)} missing: bash scripts/setup_pcb_tools.sh     # in the repository of the server" if missing else ""


@dataclass(frozen=True)
class Track:
    """One meter of a track in air."""

    inductance: float  # H/m
    capacitance: float  # F/m

    @property
    def impedance(self) -> float:
        return math.sqrt(self.inductance / self.capacitance)

    @property
    def speed(self) -> float:
        """Speed of a signal in m/s. In air it must be that of light."""
        return 1 / math.sqrt(self.inductance * self.capacitance)


class Copper:
    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="copper-")

    def disconnect(self) -> None:
        self._folder.cleanup()

    def _new_folder(self) -> Path:
        return Path(tempfile.mkdtemp(dir=self._folder.name))

    def _fasthenry(self, lines: list[str], frequency: float) -> tuple[float, float]:
        """Return resistance in ohm and inductance in henry between the nodes of .external."""
        folder = self._new_folder()
        text = ["* written by copper.py", ".units mm", f".default sigma={CONDUCTIVITY / 1000}", *lines, f".freq fmin={frequency} fmax={frequency} ndec=1", ".end", ""]
        (folder / "track.inp").write_text("\n".join(text), encoding="ascii")
        output = run(["fasthenry", "track.inp"], folder)
        result = folder / "Zc.mat"
        found = re.search(r"([-+\d.e]+)\s+([-+][\d.e+-]+)j", result.read_text()) if result.is_file() else None
        if not found:
            raise RuntimeError(f"FastHenry has calculated nothing: {output[-3000:]}")
        return float(found[1]), float(found[2]) / (2 * math.pi * frequency)

    def resistance(self, length: float, width: float) -> float:
        """Return the resistance of a track for a direct current, in ohm."""
        lines = ["N1 x=0 y=0 z=0", f"N2 x={length} y=0 z=0", f"E1 N1 N2 w={width} h={THICKNESS}", ".external N1 N2"]
        return self._fasthenry(lines, 1)[0]

    def loop_inductance(self, length: float, width: float, height: float) -> float:
        """Return the inductance of a track and its return below it, in henry."""
        lines = [
            f"N1 x=0 y=0 z={height + THICKNESS}", f"N2 x={length} y=0 z={height + THICKNESS}", "N3 x=0 y=0 z=0", f"N4 x={length} y=0 z=0",
            f"E1 N1 N2 w={width} h={THICKNESS} nwinc=15 nhinc=5", f"E2 N3 N4 w={_return_width(width, height)} h={THICKNESS} nwinc=41 nhinc=3 rw=1.3",
            ".equiv N2 N4", ".external N1 N3",
        ]  # fmt: skip
        return self._fasthenry(lines, FAST)[1]

    def capacitance(self, length: float, width: float, height: float) -> float:
        """Return the capacitance between a track and the copper below it, in farad."""
        folder = self._new_folder()
        pieces = round(length * 3)
        lines = ["0 written by copper.py"]
        for z in (height, height + THICKNESS):  # lower and upper side of the track
            lines += _surface("track", (0, length), (-width / 2, width / 2), z, pieces, 14)
        side, end = _return_width(width, height) / 2, 5 * height
        lines += _surface("return", (-end, length + end), (-side, side), 0, pieces, 40)
        (folder / "track.qui").write_text("\n".join([*lines, ""]), encoding="ascii")
        output = run(["fastcap", "-o2", "track.qui"], folder)
        unit = re.search(r"CAPACITANCE MATRIX, (\w+)", output)
        row = re.search(r"(?m)^track\S*\s+1\s+([-\d.]+)\s+([-\d.]+)", output)
        if not unit or not row or unit[1] not in UNITS:
            raise RuntimeError(f"FastCap has calculated nothing: {output[-3000:]}")
        return -float(row[2]) * UNITS[unit[1]]

    def track(self, width: float, height: float) -> Track:
        """Calculate one meter of a track from two lengths, at the same time."""
        with ThreadPoolExecutor(4) as pool:
            inductance = [pool.submit(self.loop_inductance, length, width, height) for length in (SHORT, LONG)]
            capacitance = [pool.submit(self.capacitance, length, width, height) for length in (SHORT, LONG)]
            values = [(long.result() - short.result()) / ((LONG - SHORT) / 1000) for short, long in (inductance, capacitance)]
        return Track(*values)


UNITS = {"farads": 1.0, "millifarads": 1e-3, "microfarads": 1e-6, "nanofarads": 1e-9, "picofarads": 1e-12, "femtofarads": 1e-15}


def _return_width(width: float, height: float) -> float:
    """Return how wide the copper below a track must be. The field needs more place when the track is higher."""
    return max(8.0, width + 10 * height)


def _steps(ends: tuple[float, float], count: int) -> list[float]:
    """Divide a line. The pieces are smaller at both ends, because the charge collects there."""
    return [ends[0] + (ends[1] - ends[0]) * (1 - math.cos(math.pi * index / count)) / 2 for index in range(count + 1)]


def _surface(name: str, along: tuple[float, float], across: tuple[float, float], z: float, pieces: int, lanes: int) -> list[str]:
    """Return a flat piece of copper as the panels of FastCap, in meters."""
    xs, ys = [x / 1000 for x in _steps(along, pieces)], [y / 1000 for y in _steps(across, lanes)]
    z /= 1000
    return [
        f"Q {name} {x1:.9g} {y1:.9g} {z:.9g} {x2:.9g} {y1:.9g} {z:.9g} {x2:.9g} {y2:.9g} {z:.9g} {x1:.9g} {y2:.9g} {z:.9g}"
        for x1, x2 in zip(xs, xs[1:])
        for y1, y2 in zip(ys, ys[1:])
    ]


def expected_impedance(width: float, height: float) -> float:
    """The formula of Hammerstad for a track in air that is wider than its distance."""
    ratio = width / height
    return 120 * math.pi / (ratio + 1.393 + 0.667 * math.log(ratio + 1.444))
