"""CPU and memory use of Linux processes."""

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


def parse_perf_report(text: str) -> list[ProfileEntry]:
    pattern = r"^\s*(\d+\.\d+)%\s+(\S+)\s+\[.\]\s+(.+?)\s*$"
    return [
        ProfileEntry(float(percent), module, function)
        for percent, module, function in re.findall(pattern, text, re.MULTILINE)
    ]


def profile_process(pid: int, seconds: int) -> list[ProfileEntry]:
    if not Path(f"/proc/{pid}").exists():
        raise ToolError(f"No process with PID {pid}.")
    perf = shutil.which("perf")
    if not perf:
        raise ToolError("perf is not installed. On Ubuntu: sudo apt install linux-tools-$(uname -r)")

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
        report = run("report", "--stdio", "-i", data, "--sort", "dso,symbol", "--percent-limit", "0.5")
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
