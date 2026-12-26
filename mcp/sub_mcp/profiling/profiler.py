"""CPU and memory use of Linux processes, and the Linux profilers that a step of a pipeline can run a command with."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import load_tools_dir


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


PACKAGES = {  # on Ubuntu; the names are those of PROFILERS in config.py
    "perf": "linux-tools-generic", "memcheck": "valgrind", "helgrind": "valgrind", "massif": "valgrind", "callgrind": "valgrind", "strace": "strace",
    "ltrace": "ltrace", "gdb": "gdb", "time": "time", "vmstat": "procps", "tcpdump": "tcpdump", "usbmon": "tcpdump",
    "gprof": "binutils", "uftrace": "uftrace",
}  # fmt: skip
PROGRAMS = {"memcheck": "valgrind", "helgrind": "valgrind", "massif": "valgrind", "callgrind": "valgrind", "usbmon": "tcpdump"}
ENDINGS = {"tcpdump": "pcap", "usbmon": "usb.pcap"}  # Wireshark opens them, and Ubuntu lets tcpdump write only .pcap
FOUND = {"memcheck": "memory errors", "helgrind": "thread errors"}  # what makes a step fail
MEMORY_ERROR = 99  # exit code of valgrind
TOP_LINES = 10
NOT_PREPARED = "Nothing was measured: build the program with gcc -pg"
# Both run the program, write what they measured into a file, and return the exit code of the program.
GPROF = '''out=$1; shift; GMON_OUT_PREFIX="$out" "$@"; code=$?
for data in "$out".[0-9]*; do [ -f "$data" ] && "$0" -b -p "$(command -v "$1")" "$data"; done > "$out"; exit $code'''
UFTRACE = '''out=$1; shift; "$0" record -d "$out.data" -- "$@"; code=$?
"$0" report --no-pager -s self -d "$out.data" > "$out"; exit $code'''
RECORD = Path(__file__).with_name("record.py")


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


def find_program(name: str) -> str | None:
    """Return a program of the system, or else one in mcp/tools, which needs no administrator."""
    if program := shutil.which(name):
        return program
    try:
        return shutil.which(name, path=str(load_tools_dir()))
    except ToolError:
        return None


def profiler_output(profiler: str, log: Path) -> Path:
    """Return the file that the profiler writes, next to the log of the step."""
    return log.with_name(f"{log.stem}.{ENDINGS.get(profiler, profiler)}")


def profiler_command(profiler: str, command: list[str], output: Path) -> list[str]:
    """Return the command that runs another one with a profiler, which writes to the file output."""
    if profiler == "perf":  # cpu-clock also works in virtual machines, which often have no cycle counter
        return [find_perf(), "record", "-q", "-g", "-e", "cpu-clock", "-F", "199", "-o", str(output), "--", *command]
    program = find_program(PROGRAMS.get(profiler, profiler))
    if not program:
        raise ToolError(f"{profiler} is not installed. On Ubuntu: sudo apt install {PACKAGES[profiler]}")
    record = [sys.executable, str(RECORD)]
    match profiler:
        case "memcheck" | "helgrind":
            options = ["--trace-children=yes", f"--error-exitcode={MEMORY_ERROR}", f"--log-file={output}"]
            if profiler == "memcheck":
                options += ["--leak-check=full", "--errors-for-leak-kinds=definite"]
            return [program, f"--tool={profiler}", *options, *command]
        case "massif":
            return [program, "--tool=massif", f"--massif-out-file={output}", *command]
        case "callgrind":
            return [program, "--tool=callgrind", f"--callgrind-out-file={output}", *command]
        case "gprof" | "uftrace":
            return ["sh", "-c", GPROF if profiler == "gprof" else UFTRACE, program, str(output), *command]
        case "strace":  # -w counts the time that passes, also while waiting; without it, short calls show 0
            return [program, "-f", "-c", "-w", "-S", "time", "-o", str(output), *command]
        case "ltrace":
            return [program, "-f", "-c", "-o", str(output), *command]
        case "time":
            return [program, "-v", "-o", str(output), *command]
        case "gdb":
            settings = ["set debuginfod enabled off", "set startup-with-shell off", f"set logging file {output}", "set logging enabled on"]
            steps = [*settings, "run", "bt", "thread apply all bt"]  # first the thread that crashed
            return [program, "-q", "-nx", "-batch", "-return-child-result", *(word for step in steps for word in ("-ex", step)),
                    "--args", *command]  # fmt: skip
        case "vmstat":
            return [*record, "sh", "-c", 'exec "$0" -n -w 1 > "$1"', program, str(output), "--", *command]
    interface = "usbmon0" if profiler == "usbmon" else "any"
    return [*record, program, "-i", interface, "-n", "--immediate-mode", "-U", "-w", str(output), "--", *command]


def profiler_result(profiler: str, output: Path) -> list[str]:
    """Return the most important lines of what the profiler has written."""
    if not output.is_file():
        return []
    if profiler == "perf":
        report = [find_perf(), "report", "--stdio", "-i", str(output), "--no-children", "-g", "none"]
        report += ["--fields", "overhead,dso,symbol", "--percent-limit", "0.5"]  # only these columns
        entries = parse_perf_report(_read_with(report))[:TOP_LINES]
        return [f"{entry.percent:.2f}% {entry.function} ({entry.module})" for entry in entries]
    if profiler in ("tcpdump", "usbmon"):
        return summarize_packets(_read_with([shutil.which("tcpdump"), "-n", "-q", "-t", "-r", str(output)]))
    if profiler == "callgrind":
        return summarize_calls(_read_with([shutil.which("callgrind_annotate") or "callgrind_annotate", "--auto=no", "--threshold=100", str(output)]))
    lines = output.read_text(encoding="utf-8", errors="replace").splitlines()
    match profiler:
        case "memcheck" | "helgrind":
            lines = [re.sub(r"^==\d+== ?", "", line) for line in lines]
            words = ("Invalid ", "Conditional jump", "Use of uninit", "Mismatched free", "Possible data race", "ERROR SUMMARY")
            lines = [line for line in lines if line.startswith(words) or "definitely lost in" in line or "lock order" in line]
            return lines[: TOP_LINES - 1] + lines[TOP_LINES - 1 :][-1:]  # the summary is the last one
        case "massif":
            return summarize_heap(lines)
        case "gprof" | "uftrace":
            return summarize_functions(lines) or [NOT_PREPARED]
        case "time":
            words = ("Elapsed", "User time", "System time", "Percent of CPU", "Maximum resident", "Voluntary", "Involuntary", "Major")
            return [line.strip() for line in lines if line.strip().startswith(words)]
        case "gdb":
            return [line for line in lines if re.match(r"#\d+ |Thread \d+ |Program (received|terminated)", line)][:TOP_LINES]
        case "vmstat":
            return summarize_load(lines)
    return lines[:TOP_LINES]


def profiler_failure(profiler: str, failure: str, profile: list[str]) -> str:
    """Return why a step failed, in the words of the profiler if it knows more than the exit code."""
    if profiler in FOUND and failure == f"Exit code {MEMORY_ERROR}.":
        return f"{profiler} found {FOUND[profiler]}: {profile[0] if profile else 'see its output'}"
    if profiler == "gdb" and failure and (crash := next((line for line in profile if "received signal" in line), "")):
        where = next((line for line in profile if line.startswith("#0 ")), "")
        return f"{crash} {where}".strip()
    return failure


def _read_with(command: list[str]) -> str:
    process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60)
    return process.stdout


def summarize_packets(text: str) -> list[str]:
    """Count the packets of each connection. Both directions count together."""
    packets = [line for line in text.splitlines() if line.strip() and not line[0].isspace()]
    pairs = Counter()
    for line in packets:
        if match := re.search(r"(\S+) > ([^\s:]+(?::[^\s:]+)*):", line):
            pairs[" - ".join(sorted(match.groups()))] += 1
        else:
            pairs[" ".join(line.split()[:4])] += 1
    top = [f"{count} packets  {pair}" for pair, count in pairs.most_common(TOP_LINES - 1)]
    return [f"{len(packets)} packets in {len(pairs)} connections", *top]


def summarize_calls(text: str) -> list[str]:
    """Return how many instructions the program needed, and the functions with the most of them."""
    result = []
    for line in text.splitlines():
        if match := re.match(r"\s*([\d,]+) \(\s*([\d.]+)%\)\s+(.+)", line):
            count, percent, name = match.groups()
            if name == "PROGRAM TOTALS":
                result.insert(0, f"{count.replace(',', '')} instructions")
            else:
                result.append(f"{percent}% {re.sub(r' .[^ ]*/', ' [', name.removeprefix('???:'))}")
    return result[:TOP_LINES]


def summarize_functions(lines: list[str]) -> list[str]:
    """Return the time and the calls of each function, from gprof or uftrace. The slowest is first."""
    result = []
    for line in lines:
        if match := re.match(r"\s*([\d.]+)\s+[\d.]+\s+([\d.]+)(?:\s+(\d+)\s+[\d.]+\s+[\d.]+)?\s+([^\d\s].*)", line):  # gprof
            percent, seconds, calls, name = match.groups()
            result.append(f"{percent}% {name}, {seconds} s" + (f", {calls} calls" if calls else ""))
        elif match := re.match(r"\s*([\d.]+ +\w+)\s+([\d.]+ +\w+)\s+(\d+)\s+(.+)", line):  # uftrace
            total, own, calls, name = match.groups()
            result.append(f"{own} {name}, {calls} calls, {total} with the functions that it calls")
    return result[:TOP_LINES]


def summarize_heap(lines: list[str]) -> list[str]:
    """Return the highest use of the heap, and the functions that asked for it."""
    sizes = [int(line.partition("=")[2]) for line in lines if line.startswith("mem_heap_B=")]
    result = [f"Highest use of the heap: {max(sizes, default=0)} bytes"]
    if "heap_tree=peak" in lines:
        for line in lines[lines.index("heap_tree=peak") + 1 :]:
            if line.startswith("#"):
                break
            if match := re.match(r"\s*n\d+: (\d+) 0x[0-9A-Fa-f]+: (.+)", line):
                result.append(f"{match[1]} bytes  {match[2]}")
    return result[:TOP_LINES]


def summarize_load(lines: list[str]) -> list[str]:
    """Return the load of the whole computer while the command ran."""
    names = next((line.split() for line in lines if "swpd" in line), [])
    rows = [dict(zip(names, map(int, line.split()))) for line in lines if re.fullmatch(r"[\d\s]+", line) and line.strip()]
    rows = rows[1:] or rows  # the first one is the average since the computer started
    if not rows:
        return []
    mean = lambda name: sum(row[name] for row in rows) / len(rows)  # noqa: E731
    return [
        f"Processor: {100 - mean('id'):.0f}% busy, {mean('wa'):.0f}% waiting for disks",
        f"Longest queue for the processors: {max(row['r'] for row in rows)}",
        f"Lowest free memory: {min(row['free'] for row in rows)} KiB",
        f"Swapped: {sum(row['si'] + row['so'] for row in rows)} KiB/s in all, {len(rows)} seconds measured",
    ]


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
