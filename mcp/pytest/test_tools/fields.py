"""Calculates with openEMS how a fast signal runs along a track. The calculation itself is in pcb/field.py."""

from __future__ import annotations

import math
import shutil
import tempfile
from pathlib import Path

from test_tools.pcb_tools import FOLDER, run


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    return "" if shutil.which("openems-python") else "openEMS is missing: bash scripts/setup_pcb_tools.sh openems     # in the repository of the server"


class Fields:
    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="fields-")

    def disconnect(self) -> None:
        self._folder.cleanup()

    def track(self, width: float, height: float, permittivity: float) -> list[tuple[float, float, float]]:
        """Return Hz, ohm, and the effective permittivity for some frequencies. Lengths in mm."""
        folder = Path(tempfile.mkdtemp(dir=self._folder.name))
        output = run(["openems-python", str(FOLDER / "field.py"), str(width), str(height), str(permittivity), "result.txt"], folder)
        result = folder / "result.txt"
        if not result.is_file():
            raise RuntimeError(f"openEMS has calculated nothing: {output[-3000:]}")
        return [tuple(map(float, line.split())) for line in result.read_text().splitlines()]


def expected_permittivity(width: float, height: float, permittivity: float) -> float:
    """The formula of Hammerstad: a part of the field is in the air above the board."""
    return (permittivity + 1) / 2 + (permittivity - 1) / 2 / math.sqrt(1 + 12 * height / width)
