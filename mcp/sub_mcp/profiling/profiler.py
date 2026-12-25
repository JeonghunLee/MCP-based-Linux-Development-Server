"""CPU and memory use of Linux processes, and the Linux profilers that a step of a pipeline can run a command with."""

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError


@dataclass
class ProfileEntry:
    percent: float
    module: str
    function: str


@dataclass
class ProcessMemory:
    pid: int
    name: str
    resident_bytes: int


PACKAGES = {"perf": "linux-tools-generic", "memcheck": "valgrind", "strace": "strace"}  # on Ubuntu
MEMORY_ERROR = 99  # exit code of valgrind
TOP_LINES = 10


def find_perf() -> str:
    """Return the path of perf. The one of Ubuntu refuses other kernels, such as that of WSL, but its program works."""
    programs = sorted(Path("/usr/lib/linux-tools").glob("*/perf"), reverse=True)
    for perf in filter(None, [shutil.which("perf"), *map(str, programs)]):
        try:
            if not subprocess.run([perf, "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode:
                return perf
        except (OSError, subprocess.TimeoutExpired):
            pass
    raise ToolError(f"perf is not installed. On Ubuntu: sudo apt install {PACKAGES['perf']}")


def profiler_command(profiler: str, command: list[str], output: Path) -> list[str]:
    """Return the command that runs another one with a profiler, which writes to the file output."""
    if profiler == "perf":  # cpu-clock also works in virtual machines, which often have no cycle counter
        return [find_perf(), "record", "-q", "-g", "-e", "cpu-clock", "-F", "199", "-o", str(output), "--", *command]
    program = shutil.which("valgrind" if profiler == "memcheck" else profiler)
    if not program:
        raise ToolError(f"{profiler} is not installed. On Ubuntu: sudo apt install {PACKAGES[profiler]}")
    if profiler == "memcheck":
        options = ["--leak-check=full", "--errors-for-leak-kinds=definite", "--trace-children=yes"]
        return [program, *options, f"--error-exitcode={MEMORY_ERROR}", f"--log-file={output}", *command]
    # -w counts the time that passes, also while waiting; without it, short calls show 0
    return [program, "-f", "-c", "-w", "-S", "time", "-o", str(output), *command]


def profiler_result(profiler: str, output: Path) -> list[str]:
    """Return the most important lines of what the profiler has written."""
    if not output.is_file():
        return []
    if profiler == "perf":
        report = [find_perf(), "report", "--stdio", "-i", str(output), "--no-children", "-g", "none"]
        report += ["--fields", "overhead,dso,symbol", "--percent-limit", "0.5"]  # only these columns
        process = subprocess.run(report, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60)
        entries = parse_perf_report(process.stdout)[:TOP_LINES]
        return [f"{entry.percent:.2f}% {entry.function} ({entry.module})" for entry in entries]
    lines = output.read_text(encoding="utf-8", errors="replace").splitlines()
    if profiler == "memcheck":
        lines = [re.sub(r"^==\d+== ?", "", line) for line in lines]
        words = ("Invalid ", "Conditional jump", "Use of uninit", "Mismatched free", "ERROR SUMMARY")
        lines = [line for line in lines if line.startswith(words) or "definitely lost in" in line]
        return lines[: TOP_LINES - 1] + lines[TOP_LINES - 1 :][-1:]  # the summary is the last one
    return lines[:TOP_LINES]


def parse_perf_report(text: str) -> list[ProfileEntry]:
    pattern = r"^\s*(\d+\.\d+)%\s+(\S+)\s+\[.\]\s+(.+?)\s*$"
    return [
        ProfileEntry(float(percent), module, function)
        for percent, module, function in re.findall(pattern, text, re.MULTILINE)
    ]


def profile_process(pid: int, seconds: int) -> list[ProfileEntry]:
    if not Path(f"/proc/{pid}").exists():
        raise ToolError(f"No process with PID {pid}.")
    perf = find_perf()

    def run(*arguments: str) -> str:
        try:
            result = subprocess.run(
                [perf, *arguments], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds + 30
            )
        except subprocess.TimeoutExpired:
            raise ToolError("perf did not finish in time.") from None
        if result.returncode:
            raise ToolError(f"perf failed: {' '.join(result.stderr.split())[-1000:]}")
        return result.stdout

    with tempfile.TemporaryDirectory() as directory:
        data = f"{directory}/perf.data"
        target = ("-F", "199", "-p", str(pid), "-o", data, "--", "sleep", str(seconds))
        try:
            run("record", "-q", "-N", *target)
        except ToolError:  # virtual machines often have no CPU cycle counter, but always a clock
            run("record", "-q", "-N", "-e", "cpu-clock", *target)
        report = run("report", "--stdio", "-i", data, "--fields", "overhead,dso,symbol", "--percent-limit", "0.5")
    return parse_perf_report(report)


def largest_processes(limit: int) -> list[ProcessMemory]:
    page = os.sysconf("SC_PAGE_SIZE")
    processes = []
    for directory in Path("/proc").iterdir():
        if not directory.name.isdigit():
            continue
        try:
            name = (directory / "comm").read_text().strip()
            resident = int((directory / "statm").read_text().split()[1]) * page
        except OSError:
            continue  # the process has exited
        processes.append(ProcessMemory(int(directory.name), name, resident))
    return sorted(processes, key=lambda process: process.resident_bytes, reverse=True)[:limit]
