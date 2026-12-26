"""Shows with GNU Radio which frequencies a signal contains. It calculates only: no receiver is needed."""

from __future__ import annotations

import shutil
import tempfile
from array import array
from pathlib import Path

from test_tools.pcb_tools import FOLDER, Curve, run


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    return "" if shutil.which("gnuradio-python") else "GNU Radio is missing: bash scripts/setup_pcb_tools.sh gnuradio     # in the repository of the server"


class Radio:
    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="radio-")

    def disconnect(self) -> None:
        self._folder.cleanup()

    def spectrum(self, signal: Curve) -> Curve:
        """Return the size of each frequency. The points must have the same distance, and hold whole periods."""
        folder = Path(tempfile.mkdtemp(dir=self._folder.name))
        (folder / "samples").write_bytes(array("f", signal.y).tobytes())
        run(["gnuradio-python", str(FOLDER / "spectrum.py"), "samples", "spectrum"], folder)
        sizes = array("f", (folder / "spectrum").read_bytes())
        step = 1 / ((signal.x[1] - signal.x[0]) * len(signal.x))
        return Curve([index * step for index in range(len(sizes))], list(sizes))
