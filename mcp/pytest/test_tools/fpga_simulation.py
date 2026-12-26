"""Simulates the logic of an FPGA with Icarus Verilog. The files in fpga/bench_*.py, for cocotb, play what is around it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from sub_mcp.equipment.capture_svg import logic_chart
from sub_mcp.equipment.capture_vcd import Waves, read_vcd

FOLDER = Path(__file__).with_name("fpga")
TIMEOUT = 120
POINTS = 2000  # in a picture
RUN = """
import sys
from pathlib import Path
from cocotb_tools.runner import get_runner
logic, folder, build = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
runner = get_runner("icarus")
runner.build(sources=[folder / f"{logic}.v", folder / "waves.v"], hdl_toplevel=logic, build_dir=build,
             build_args=["-g2005", "-Wall", "-Wno-timescale", "-s", "waves", f"-DLOGIC={logic}"], timescale=("1ns", "1ps"))
result = runner.test(hdl_toplevel=logic, test_module=f"bench_{logic}", build_dir=build, test_dir=build)
sys.exit("<failure" in Path(result).read_text())
"""


def missing_program() -> str:
    """Return what has to be installed for a simulation, or ""."""
    if not shutil.which("iverilog"):
        return "sudo apt install iverilog"
    try:
        import cocotb  # noqa: F401
    except ImportError:
        return 'cocotb is missing. Install lnxdev-mcp with "[pytest]".'
    return ""


@dataclass(frozen=True)
class Simulation:
    signals: dict[str, list[tuple[float, int | None]]]  # each change: (time in ns, value); None is unknown or not driven
    vcd: str
    answer: dict = field(default_factory=dict)  # what the bench has seen

    def rises(self, name: str, start: float = 0, end: float = float("inf")) -> list[float]:
        changes = self.signals[name]
        return [time for (_, before), (time, value) in zip(changes, changes[1:]) if before == 0 and value == 1 and start <= time < end]

    def high_time(self, name: str, start: float, end: float) -> float:
        """Return how many nanoseconds a signal is high between two times."""
        changes = [*self.signals[name], (float("inf"), None)]
        return sum(
            max(0.0, min(end, after) - max(start, time)) for (time, value), (after, _) in zip(changes, changes[1:]) if value == 1
        )

    def value(self, name: str, moment: float) -> int | None:
        return next((value for time, value in reversed(self.signals[name]) if time <= moment), None)

    def waves(self, title: str, names: list[str], start: float, end: float) -> Waves:
        """Draw signals with one bit. The file for GTKWave has all signals and the whole time."""
        rate = POINTS / (end - start)
        rows = [(name, [self.value(name, start + index / rate) or 0 for index in range(POINTS)]) for name in names]
        return Waves(logic_chart(title, rows, rate * 1e9), self.vcd)


class FPGASimulator:
    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="fpga-")

    def disconnect(self) -> None:
        self._folder.cleanup()

    def run(self, logic: str, **order: object) -> Simulation:
        """Simulate fpga/<logic>.v with fpga/bench_<logic>.py, which gets the order."""
        build = Path(tempfile.mkdtemp(dir=self._folder.name))
        answer = build / "answer.json"
        environment = {
            **{key: value for key, value in os.environ.items() if not key.startswith(("PYTEST", "COCOTB"))},
            "PYTHONPATH": str(FOLDER), "SIMULATION": json.dumps(order), "SIMULATION_ANSWER": str(answer),
            "SIM_CMD_SUFFIX": "-vcd",  # cocotb would save no waveform, or one that only GTKWave can read
        }  # fmt: skip
        done = subprocess.run(
            [sys.executable, "-c", RUN, logic, str(FOLDER), str(build)],
            cwd=build, env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=TIMEOUT,
        )  # fmt: skip
        waves = build / "waves.vcd"
        if done.returncode or not waves.is_file():
            raise RuntimeError(f"The simulation of {logic} has failed: {(done.stdout + done.stderr)[-3000:]}")
        text = waves.read_text(encoding="ascii")
        return Simulation(read_vcd(text), text, json.loads(answer.read_text()) if answer.is_file() else {})
