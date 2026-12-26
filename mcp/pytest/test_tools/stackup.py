"""The layers of the AM62A7 board of TI, and the impedance of its tracks. Lengths in mil, as in the drawings."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass

from test_tools.pcb_tools import FOLDER, TIMEOUT

MIL = 0.0254  # mm


@dataclass(frozen=True)
class Rule:
    """One line of the table IMPEDANCE SPECIFICATIONS in PROC135A_FAB.pdf of TI."""

    use: str
    layers: tuple[str, ...]  # as KiCad names them
    width: float
    space: float  # 0: a single track
    ohm: float
    tolerance: float

    @property
    def outside(self) -> bool:
        return "F.Cu" in self.layers


# Source: https://www.ti.com/lit/zip/SPRR491, 5_Gerber_PDF/FAB/PROC135A_FAB.pdf. The factory allows 5 ohm for a track and 10 % for a pair.
RULES = [
    Rule("USB", ("F.Cu", "B.Cu"), 4.0, 4.3, 90, 9),
    Rule("HDMI and cameras", ("F.Cu", "B.Cu"), 3.5, 5.5, 100, 10),
    Rule("Single track, outside", ("F.Cu", "B.Cu"), 5.5, 0, 50, 5),
    Rule("USB, inside", ("In2.Cu", "In4.Cu", "In9.Cu"), 4.0, 4.0, 90, 9),
    Rule("Cameras, inside", ("In2.Cu", "In4.Cu", "In9.Cu"), 3.5, 5.0, 100, 10),
    Rule("LPDDR4 strobe", ("In2.Cu", "In4.Cu"), 5.0, 4.0, 80, 8),
    Rule("LPDDR4 clock", ("In9.Cu",), 7.4, 4.4, 66, 6.6),
    Rule("LPDDR4 data", ("In2.Cu", "In4.Cu"), 5.5, 0, 40, 5),
    Rule("Single track, inside", ("In2.Cu", "In4.Cu", "In9.Cu"), 4.0, 0, 50, 5),
]
# Thickness and permittivity: 7_LAYER STACKUP of the same archive.
OUTSIDE = {"thickness": 2.0, "z": 3.0, "covered": False, "layers": [[0, 3.0, 2.91], [3.0, 4.3, 4.5], [4.3, 5.6, 4.5, 0.6], [5.6, 60, 1.0]]}
INSIDE = {"thickness": 0.6, "z": 3.0, "covered": True, "layers": [[0, 3.0, 3.14], [3.0, 8.0, 2.93]]}


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    return "" if shutil.which("pcb-python") else "The field calculation is missing: bash scripts/setup_pcb_tools.sh     # in the repository of the server"


class CrossSection:
    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def impedances(self, rules: list[Rule]) -> list[float]:
        """Return the impedance in ohm for each rule."""
        cases = [{"widths": [rule.width] * (2 if rule.space else 1), "space": rule.space, **(OUTSIDE if rule.outside else INSIDE)} for rule in rules]
        done = subprocess.run(["pcb-python", str(FOLDER / "cross_section.py")], input=json.dumps(cases), capture_output=True, text=True, timeout=TIMEOUT)
        if done.returncode:
            raise RuntimeError(f"The calculation has failed: {done.stderr[-3000:]}")
        return json.loads(done.stdout)
