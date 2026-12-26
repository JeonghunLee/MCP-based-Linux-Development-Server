"""A reference board of TI. It works, so it shows whether the PCB tools are right. Its design is downloaded and never part of this repository.

scripts/setup_pcb_tools.sh boards     # runs: python3 boards.py <mcp/tools/boards>
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Source:
    title: str
    page: str  # where a person finds it
    address: str  # the file
    layout: str  # its name in the archive, or the name to save it
    license: str
    others: tuple[str, ...] = ()  # more files of the archive


SOURCES = {
    "AM62A7": Source(
        "SK-AM62A-LP, the starter kit of TI for the AM62A7", "https://www.ti.com/tool/SK-AM62A-LP", "https://www.ti.com/lit/zip/SPRR491", "PROC135A_BRD.BRD",
        "Terms of TI: for your own work, do not publish the files", ("PROC135A_BRD.ipc", "PROC135A_FAB.pdf")),
}  # fmt: skip


def install(folder: Path) -> None:
    """Download each design, and let KiCad change it into its own format."""
    for name, source in SOURCES.items():
        target = folder / name
        if (target / "board.kicad_pcb").is_file():
            print(f"   {name} is already there")
            continue
        print(f"   {name}: {source.page}", flush=True)
        target.mkdir(parents=True, exist_ok=True)
        download = target / "download"
        with urllib.request.urlopen(source.address, timeout=60) as answer, download.open("wb") as file:
            shutil.copyfileobj(answer, file)
        if zipfile.is_zipfile(download):
            with zipfile.ZipFile(download) as archive:
                for wanted in (source.layout, *source.others):
                    entry = next(entry for entry in archive.namelist() if entry.endswith(f"/{wanted}"))
                    (target / wanted).write_bytes(archive.read(entry))
            download.unlink()
        else:
            download.rename(target / source.layout)
        (target / "SOURCE.txt").write_text(f"{source.title}\n{source.page}\n{source.address}\nLicense: {source.license}\n", encoding="utf-8")
        subprocess.run(["kicad-cli", "pcb", "import", "-o", "new.kicad_pcb", source.layout], cwd=target, check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=300)
        (target / "new.kicad_pcb").rename(target / "board.kicad_pcb")  # only a complete one gets this name


def folder_of(name: str) -> Path | None:
    """Return the folder of a board, if it is installed beside the other PCB tools."""
    program = shutil.which("pcb-python")
    folder = Path(program).parent / "boards" / name if program else None
    return folder if folder and (folder / "board.kicad_pcb").is_file() else None


class Board:
    """The layout of a reference board."""

    def __init__(self, name: str) -> None:
        self.name, self._folder = name, folder_of(name)

    def connect(self) -> None:
        self._text = (self._folder / "board.kicad_pcb").read_text(encoding="utf-8")

    def disconnect(self) -> None:
        self._text = ""

    def connections(self) -> dict[tuple[str, str], str]:
        """Return the net of each pin in the layout."""
        found = {}
        for part in self._text.split("\n\t(footprint ")[1:]:
            name = re.search(r'\(property "Reference" "([^"]*)"', part)[1]
            for pad in part.split("\n\t\t(pad ")[1:]:
                pin, net = re.match(r'"([^"]*)"', pad)[1], re.search(r'\(net (?:\d+ )?"([^"]*)"\)', pad)
                if pin and net:
                    found[name, pin] = net[1]
        return found

    def factory_connections(self) -> dict[tuple[str, str], str]:
        """Return the net of each pin from the IPC-D-356 file, with which the factory tests the empty board."""
        file = next(self._folder.glob("*.ipc"))
        pins = {}
        for line in file.read_text(encoding="latin-1").splitlines():
            part = line[20:26].strip()
            if line[:3] in ("317", "327") and part and part != "VIA":
                pins[part, line[27:31].strip()] = line[3:17].strip()
        return pins


def groups(pins: dict[tuple[str, str], str], none: str = "N/C") -> set[frozenset[tuple[str, str]]]:
    """Return which pins are connected with each other. The names of the nets do not matter."""
    found = defaultdict(set)
    for pin, net in pins.items():
        if net != none:
            found[net].add(pin)
    return {frozenset(group) for group in found.values() if len(group) > 1}


if __name__ == "__main__":
    install(Path(sys.argv[1]))
