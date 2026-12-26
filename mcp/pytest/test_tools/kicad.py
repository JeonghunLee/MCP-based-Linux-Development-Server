"""Checks a design of KiCad and makes the files for the factory, without a window."""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from test_tools.pcb_tools import FOLDER, run

OLDEST = 8  # the first release that checks the rules without a window
WIDTH = 720  # of the picture in a report
BORDER = 6  # mm around the circuit in a picture
LAYERS = "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    how = f"KiCad {OLDEST} or later is missing: sudo add-apt-repository ppa:kicad/kicad-10.0-releases, then sudo apt install --no-install-recommends kicad"
    if not shutil.which("kicad-cli"):
        return how
    done = subprocess.run(["kicad-cli", "version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    found = re.match(r"\d+", done.stdout)
    return "" if found and int(found[0]) >= OLDEST else how


@dataclass(frozen=True)
class Mistake:
    kind: str  # for example clearance
    text: str
    where: str


class KiCad:
    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="kicad-")
        self._environment = {**os.environ, "KICAD_CONFIG_HOME": str(Path(self._folder.name) / "config")}  # not the one of the user

    def disconnect(self) -> None:
        self._folder.cleanup()

    def _new_folder(self) -> Path:
        return Path(tempfile.mkdtemp(dir=self._folder.name))

    def project(self, name: str) -> Path:
        """Return a copy of pcb/<name>, which a test may change."""
        return Path(shutil.copytree(FOLDER / name, self._new_folder() / name))

    def _cli(self, *arguments: str, folder: Path) -> str:
        return run(["kicad-cli", *arguments], folder, self._environment)

    def _check(self, kind: tuple[str, str], file: Path) -> dict:
        report = self._new_folder() / "report.json"
        self._cli(*kind, "--severity-error", "--format", "json", "-o", str(report), str(file), folder=file.parent)
        return json.loads(report.read_text(encoding="utf-8"))

    def check_circuit(self, file: Path) -> list[Mistake]:
        """ERC: return the mistakes in a circuit diagram."""
        return [_mistake(entry) for sheet in self._check(("sch", "erc"), file)["sheets"] for entry in sheet["violations"]]

    def check_board(self, file: Path) -> list[Mistake]:
        """DRC: return the mistakes in a layout, also connections that are still missing."""
        report = self._check(("pcb", "drc"), file)
        return [_mistake(entry) for entry in report["violations"] + report["unconnected_items"]]

    def compare(self, circuit: Path) -> list[Mistake]:
        """Return where the layout beside a circuit diagram differs from it: parts, values, and connections."""
        report = self._new_folder() / "report.json"
        self._cli("pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json", "-o", str(report), str(circuit.with_suffix(".kicad_pcb")), folder=circuit.parent)  # fmt: skip
        return [_mistake(entry) for entry in json.loads(report.read_text(encoding="utf-8"))["schematic_parity"]]

    def bill(self, circuit: Path) -> dict[str, list[str]]:
        """Return the bill of materials: the parts to buy, such as {"100n": ["C1", "C2"]}."""
        target = self._new_folder() / "parts.csv"
        self._cli("sch", "export", "bom", "--fields", "Value,Reference", "--labels", "Value,Reference", "--group-by", "Value", "--ref-range-delimiter", "", "-o", str(target), str(circuit), folder=circuit.parent)  # fmt: skip
        with target.open(encoding="utf-8", newline="") as file:
            return {row["Value"]: row["Reference"].split(",") for row in csv.DictReader(file)}

    def set_value(self, circuit: Path, part: str, value: str) -> None:
        """Change the value of one part in a circuit diagram, as a person does it in the window of KiCad."""
        pattern = rf'(\(property "Reference" "{re.escape(part)}"(?:(?!\(property ).)*\(property "Value" ")[^"]*'
        text, count = re.subn(pattern, lambda found: found[1] + value, circuit.read_text(encoding="utf-8"), flags=re.DOTALL)
        if count != 1:
            raise ValueError(f"{circuit.name} has {count} parts with the name {part}")
        circuit.write_text(text, encoding="utf-8")

    def netlist(self, circuit: Path) -> str:
        """Return a circuit diagram with its sources and its commands, such as .ac, as the text for ngspice."""
        target = self._new_folder() / "circuit.cir"
        self._cli("sch", "export", "netlist", "--format", "spice", "-o", str(target), str(circuit), folder=circuit.parent)
        return target.read_text(encoding="utf-8").replace("/", "")

    def parts(self, file: Path) -> list[str]:
        """Return the resistors, capacitors, and so on of a circuit diagram as lines for ngspice, without the connectors."""
        return [line for line in self.netlist(file).splitlines() if line[:1].isalpha() and not line.startswith("J")]

    def drawing(self, file: Path) -> str:
        """Return the circuit diagram as an SVG picture, cut to the circuit."""
        folder = self._new_folder()
        self._cli("sch", "export", "svg", "--exclude-drawing-sheet", "-o", str(folder), str(file), folder=file.parent)
        svg = "\n".join(line.rstrip() for line in next(folder.glob("*.svg")).read_text(encoding="utf-8").splitlines()) + "\n"
        used = file.read_text(encoding="utf-8").partition("\n  (wire")[2]  # behind the library of the symbols
        places = [(float(x), float(y)) for x, y in re.findall(r"\((?:at|xy) (-?[\d.]+) (-?[\d.]+)", used)]
        (left, right), (top, bottom) = ((min(axis) - BORDER, max(axis) + BORDER) for axis in zip(*places))
        size = f'width="{WIDTH}" height="{WIDTH * (bottom - top) / (right - left):.0f}" viewBox="{left:.2f} {top:.2f} {right - left:.2f} {bottom - top:.2f}"'
        return re.sub(r'width="[^"]+" height="[^"]+" viewBox="[^"]+"', size, svg[svg.index("<svg") :], count=1)

    def factory_files(self, file: Path) -> Path:
        """Make a folder with <name>-F_Cu.gbr and so on, <name>.drl, and <name>.zip for the manufacturer."""
        folder = self._new_folder()
        target = f"{folder}{os.sep}"
        self._cli("pcb", "export", "gerbers", "--layers", LAYERS, "--use-drill-file-origin", "--no-protel-ext", "-o", target, str(file), folder=file.parent)  # fmt: skip
        self._cli("pcb", "export", "drill", "--drill-origin", "plot", "--excellon-units", "mm", "--excellon-zeros-format", "decimal", "-o", target, str(file), folder=file.parent)  # fmt: skip
        files = sorted(folder.iterdir())
        with zipfile.ZipFile(folder / f"{file.stem}.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, path.name)
        return folder


def _mistake(entry: dict) -> Mistake:
    return Mistake(entry["type"], entry["description"], ", ".join(item["description"] for item in entry["items"]))
