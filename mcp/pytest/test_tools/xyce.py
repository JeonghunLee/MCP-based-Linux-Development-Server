"""Calculates a circuit with Xyce, which is made for very large ones."""

from __future__ import annotations

import csv
import shutil
import tempfile
from pathlib import Path

from test_tools.pcb_tools import Curve, run


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    return "" if shutil.which("Xyce") else "Xyce is missing: bash scripts/setup_pcb_tools.sh xyce     # in the repository of the server"


class Xyce:
    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="xyce-")

    def disconnect(self) -> None:
        self._folder.cleanup()

    def start(self, parts: list[str], seconds: float, node: str) -> Curve:
        """Return the voltage of a node from the moment the circuit is switched on."""
        folder = Path(tempfile.mkdtemp(dir=self._folder.name))
        lines = ["* written by xyce.py", *parts, f".tran {seconds / 1000:g} {seconds:g}", f".print tran format=csv file=result.csv v({node})", ".end", ""]
        (folder / "circuit.cir").write_text("\n".join(lines), encoding="ascii")
        output = run(["Xyce", "circuit.cir"], folder)
        result = folder / "result.csv"
        if not result.is_file():
            raise RuntimeError(f"Xyce has calculated nothing: {output[-3000:]}")
        with result.open(encoding="ascii", newline="") as file:
            points = [(float(row[0]), float(row[1])) for row in list(csv.reader(file))[1:]]
        return Curve([x for x, _ in points], [y for _, y in points])
