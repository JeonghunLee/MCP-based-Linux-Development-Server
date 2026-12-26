"""Describe this server for the page Remote Server: system, programs, interfaces, and equipment.

The page can be public, so nothing here names the host, an address, an account, a port, or a serial number. It opens no
device and changes nothing.
"""

import ctypes.util
import os
import platform
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from fnmatch import fnmatchcase
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import (
    DeviceEntry,
    has_one_step,
    load_config,
    load_db_branch_config,
    load_github_toolsets,
    load_issues_config,
    load_local_llm_config,
    load_pipelines,
    load_tests,
    load_tools_dir,
    tests_folder,
)
from main_mcp.mcp_status import is_board
from pipeline_runner.results import redact
from sub_mcp.boards.known_tests import read_tests
from sub_mcp.boards.qemu import ESP32
from sub_mcp.equipment.usb import digilent_error, usb_error
from sub_mcp.profiling.profiler import find_perf

INSTALLED, MISSING, BROKEN = "Installed", "Not installed", "Does not work"
CONNECTED, UNPLUGGED, UNKNOWN = "Connected", "Not connected", "Not checked"
PROGRAM_SECONDS = 5
PROGRAMS = [  # used for, program, how to ask for its version
    ("Build", "gcc", "--version"), ("Build", "make", "--version"), ("Build", "cmake", "--version"),
    ("Build", "arm-none-eabi-as", "--version"), ("Build", "arm-none-eabi-gcc", "--version"),
    ("Build", "idf.py", "--version"),
    ("Virtual board", "qemu-system-arm", "--version"), ("Virtual board", "qemu-system-xtensa", "--version"),
    ("Debug", "openocd", "--version"), ("Debug", "openocd-esp32", "--version"), ("Debug", "gdb", "--version"), ("Debug", "gdb-multiarch", "--version"),
    ("Test tools", "strace", "-V"), ("Test tools", "ltrace", "-V"), ("Test tools", "valgrind", "--version"), ("Test tools", "trace-cmd", "version"), ("Test tools", "iverilog", "-V"),
    ("PCB tools", "ngspice", "--version"), ("PCB tools", "gerbv", "--version"), ("PCB tools", "kicad-cli", "version"),
    ("PCB tools", "fasthenry", ""), ("PCB tools", "fastcap", ""), ("PCB tools", "gnuradio-python", "--version"), ("PCB tools", "openems-python", "--version"), ("PCB tools", "Xyce", "-v"),
    ("Profilers", "perf", "--version"), ("Profilers", "time", "--version"), ("Profilers", "vmstat", "-V"), ("Profilers", "iperf3", "--version"), ("Profilers", "gprof", "--version"), ("Profilers", "uftrace", "--version"), ("Profilers", "systemd-analyze", "--version"),
    ("Network", "ssh", "-V"), ("Network", "ethtool", "--version"), ("Network", "tcpdump", "--version"), ("Network", "tshark", "--version"),
    ("Signals", "sigrok-cli", "--version"), ("Signals", "gtkwave", "--version"),
    ("Local LLM", "ollama", "--version"), ("Base", "python3", "--version"), ("Base", "git", "--version"),
]  # fmt: skip
PACKAGES = ("mcp", "pytest", "pyserial", "pyusb", "cocotb")
WAVEFORMS = "WaveForms SDK"


def describe_server(name: str, former_names: Sequence[str] = ()) -> dict:
    """Return everything that the page shows, as rows of tables."""
    entries = load_config().devices
    programs = read_programs()
    connected: dict[str, list[str]] = {}  # the boards of each instrument
    for device, entry in entries.items():
        for used in [*entry.equipments, *([entry.power.supply] if entry.power else [])]:
            connected.setdefault(used, []).append(device)
    instruments = [
        equipment_row(device, entry, ", ".join(connected.get(device, [])) or "no board")
        for device, entry in entries.items() if not is_board(entry)
    ]
    states = {row[0]: row[-1] for row in instruments}
    interfaces = [row for device, entry in entries.items() if is_board(entry) for row in interface_rows(device, entry, states)]
    data = {
        "server": name,
        "former_names": ", ".join(former_names),
        "version": software_version(),
        "updated": f"{datetime.now():%Y-%m-%d %H:%M}",
        "system": read_system(),
        "software": read_software(),
        "programs": programs,
        "interfaces": interfaces,
        "equipment": instruments,
        "settings": read_settings(entries),
        "tests": test_rows(entries, states),
        "pipelines": pipeline_rows(entries, states, programs),
    }
    for key in ("interfaces", "equipment", "settings", "tests", "pipelines"):  # texts from the settings; a version looks like an address
        data[key] = [[redact(cell) for cell in row] for row in data[key]]
    return data


def software_version() -> str:
    """Return the release of this software and how many commits it is ahead, from the tag of Git at the installation."""
    file = Path(sys.prefix) / "version"  # written by scripts/setup_workspace.sh, for example v0.7.0-46-g25c2b85
    text = file.read_text(encoding="utf-8").strip() if file.is_file() else ""
    if found := re.fullmatch(r"(v[\w.]+)-(\d+)-g([0-9a-f]+)", text):
        return f"{found[1]} + {found[2]} commits ({found[3]})"
    return text or "from the source"


def read_system() -> list[list[str]]:
    try:
        system = platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        system = "Linux"
    kernel, memory = platform.release(), os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    disk = shutil.disk_usage(Path.home())
    try:
        model = re.search(r"^model name\s*:\s*(.+)$", Path("/proc/cpuinfo").read_text(), re.MULTILINE)
    except OSError:
        model = None
    return [
        ["OS", f"{system}, {platform.machine()}"],
        ["Kernel", kernel],
        ["Runs in", "WSL on a Windows PC" if "microsoft" in kernel.lower() else "Linux, without WSL"],
        ["Processor", f"{model[1] if model else platform.machine()}, {os.cpu_count()} threads"],
        ["Memory", f"{memory / 2**30:.0f} GiB"],
        ["Disk", f"{disk.total / 2**30:.0f} GiB, {disk.free / 2**30:.0f} GiB free"],
    ]


def read_software() -> list[list[str]]:
    """Return the parts of this MCP server."""
    rows = [["Version of this software", software_version()]]
    try:
        issues = load_issues_config()
        rows.append(["Tests from GitHub issues", "mock and hil" if issues.hil else "only mock"])
    except ToolError:
        rows.append(["Tests from GitHub issues", "off"])
    try:
        rows.append(["Model of the local LLM", load_local_llm_config().model])
    except ToolError:
        rows.append(["Model of the local LLM", "none"])
    for package in PACKAGES:
        try:
            rows.append([f"Python package {package}", version(package)])
        except PackageNotFoundError:
            rows.append([f"Python package {package}", MISSING])
    return rows


def read_settings(entries: dict[str, DeviceEntry]) -> list[list[str]]:
    """Return part, setting, value, and meaning of what everyone may see: no addresses, tokens, serial numbers, or folders."""

    def shown(value: object) -> str:
        if isinstance(value, bool):
            return "on" if value else "off"
        return ", ".join(value) or "none" if isinstance(value, list) else str(value)

    rows: list[list[str]] = []

    def add(part: str, *settings: tuple[str, object, str]) -> None:
        rows.extend([part, name, shown(value), meaning] for name, value, meaning in settings)

    try:
        issues = load_issues_config()
        add("Tests From GitHub Issues",
            ("hil", issues.hil, "Whether an issue can start tests with real hardware"),
            ("pipelines", issues.pipelines, "The only pipelines that an issue can start"),
            ("repeat", issues.repeat, "Number of runs, if the issue does not say it"),
            ("most_repeats", issues.most_repeats, "The highest number of runs that an issue can ask for"),
            ("publish_details", issues.publish_details, "Whether error lines are written into the issue"))  # fmt: skip
    except ToolError:
        add("Tests From GitHub Issues", ("[issues]", False, "Issues start nothing on this server"))
    try:
        branch = load_db_branch_config()
        add("Results on This Site",
            ("server", branch.server, "The name of this server"),
            ("former_names", branch.former_names, "Names that it had before"),
            ("publish_details", branch.publish_details, "Whether logs and error lines are published"))  # fmt: skip
    except ToolError:
        pass
    try:
        model = load_local_llm_config()
        add("Local LLM",
            ("model", model.model, "The model that does the easy work"),
            ("context_tokens", model.context_tokens, "Longest input and answer together"),
            ("timeout_seconds", model.timeout_seconds, "Time limit of one job"),
            ("parallel_jobs", model.parallel_jobs, "Jobs at the same time"),
            ("queue", model.queue, "fifo: first come, first served; priority: important jobs first"),
            ("queue_limit", model.queue_limit, "With this many waiting jobs, the agents do the work themselves"))  # fmt: skip
    except ToolError:
        add("Local LLM", ("[local_llm]", False, "The agents do all work themselves"))
    try:
        add("GitHub MCP", ("toolsets", load_github_toolsets(), "What AI agents can use on GitHub"))
    except ToolError:
        pass
    for name, entry in entries.items():
        part = f"{'Board' if is_board(entry) else 'Equipment'}: {name}"
        if is_board(entry):
            add(part, ("target", entry.target or "real board", "Virtual with QEMU, or real"),
                ("equipments", entry.equipments, "Connected through these; they are locked together"))  # fmt: skip
            if entry.serial:
                add(part, ("baudrate", entry.baudrate, "Speed of the UART"))
            if entry.power:
                add(part, ("max_current", f"{entry.power.max_current:g} A", "Above this, the power is switched off"))
            continue
        add(part, ("allow_outputs", entry.allow_outputs, "Whether tests may drive its pins and supplies"))
        if entry.channels:
            add(part, ("channels", [f"{channel}: {' or '.join(uses)}" for channel, uses in entry.channels.items()], "What each channel is used for"))
        if entry.input_only_pins:
            add(part, ("input_only_pins", list(entry.input_only_pins), "Never driven, because it would damage something"))
    return rows


def read_programs() -> list[list[str]]:
    """Return the version of each program. One that ends with an error does not work, such as perf without its kernel."""
    path = os.pathsep.join([os.environ.get("PATH", ""), "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])  # cron has a short one
    try:
        path = f"{load_tools_dir()}{os.pathsep}{path}"
    except ToolError:
        pass

    def ask(program: tuple[str, str, str]) -> list[str]:
        purpose, name, option = program
        found = shutil.which(name, path=path)
        if name == "perf":
            try:
                found = find_perf()  # the one of Ubuntu refuses the kernel of WSL, but the program behind it works
            except ToolError:
                pass
        if not found:
            return [purpose, name, "-", MISSING]
        try:
            done = subprocess.run(
                [found, option], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                errors="replace", timeout=PROGRAM_SECONDS,
            )  # fmt: skip
        except (OSError, subprocess.TimeoutExpired):
            return [purpose, name, "-", BROKEN]
        number = re.search(r"\d+(?:\.\d+)+\w*|(?<=ngspice-)\d+", done.stdout)
        return [purpose, name, number[0] if number and not done.returncode else "-", BROKEN if done.returncode else INSTALLED]

    with ThreadPoolExecutor(8) as pool:
        rows = list(pool.map(ask, PROGRAMS))
    return [*rows, ["Signals", WAVEFORMS, "-", INSTALLED if ctypes.util.find_library("dwf") else MISSING]]


def equipment_row(name: str, entry: DeviceEntry, boards: str) -> list[str]:
    """Return name, what it is, the boards that are connected to it, USB ID, what it can do, and its state."""
    what = " on ".join(part for part in (entry.description, entry.board) if part) or "-"
    channels = ", ".join(f"{channel}: {' '.join(functions)}" for channel, functions in entry.channels.items())
    can = channels or ("oscilloscope, logic analyzer, generators, supplies" if entry.digilent else "logic analyzer" if entry.logic2 else "SCPI" if entry.scpi else "-")
    if entry.digilent:
        state = UNPLUGGED if digilent_error(entry.digilent) else CONNECTED
        if state == CONNECTED and not ctypes.util.find_library("dwf"):
            state = f"{CONNECTED}, but cannot measure without the {WAVEFORMS}"
    elif entry.usb_id:
        state = UNPLUGGED if usb_error(entry.usb_id, entry.serial_number) else CONNECTED
    else:
        state = UNKNOWN
    return [name, what, boards, entry.usb_id or "-", can, state]


def interface_rows(board: str, entry: DeviceEntry, states: dict[str, str]) -> list[list[str]]:
    """Return interface, board, what it goes through, settings, and state of each connection of a board."""
    through = ", ".join(entry.equipments)
    adapters = {states.get(name, UNKNOWN) for name in entry.equipments}
    state = UNPLUGGED if UNPLUGGED in adapters else CONNECTED if CONNECTED in adapters else UNKNOWN
    rows = []
    if entry.target:
        rows.append(["Virtual UART and GDB", board, "QEMU", entry.target, "No hardware needed"])
    if entry.serial:
        rows.append(["USB-UART" if through or "usb" in entry.serial.lower() else "UART", board, through or "serial port", f"{entry.baudrate} baud", CONNECTED if Path(entry.serial).exists() else UNPLUGGED])
    if entry.openocd:
        rows.append(["USB-JTAG or SWD", board, through or "debug probe", "OpenOCD", state])
    if entry.gdb:
        rows.append(["GDB server", board, through or "debug probe", "-", UNKNOWN])
    if entry.ssh:
        rows.append(["Network", board, "SSH", "-", UNKNOWN])
    if entry.power:
        rows.append(["Power", board, entry.power.supply, f"up to {entry.power.max_current:g} A", UNKNOWN])
    return rows


def test_rows(entries: dict[str, DeviceEntry], states: dict[str, str]) -> list[list[str]]:
    """Return Test ID, what it checks, and whether it can run here in mock and in hil mode."""
    try:
        tests, uses = read_tests(tests_folder()), load_tests().uses_hil
    except (ToolError, OSError):
        return []  # a server without mcp/pytest

    def hil(test: dict) -> str:
        if not test["hil"]:
            return "Not implemented yet"
        names = list(dict.fromkeys(name for key, used in uses.items() if fnmatchcase(test["test_id"], key) for name in used))
        for name in names:
            if name not in entries:
                return f"No: {name} is not registered"
            if states.get(name) == UNPLUGGED:
                return f"No: {name} is not connected"
            if WAVEFORMS in states.get(name, ""):
                return f"No: the {WAVEFORMS} is not installed"
        if "outputs" in test and test["instrument"] and not all(entries[name].allow_outputs for name in names):  # as in conftest.py
            return "Off: it drives pins, and allow_outputs is false"
        if test["test_id"].startswith("CT-JTAG-") and not any(["jtag"] in entries[name].channels.values() for name in names):
            return "No: no channel is only for jtag"
        needed = test["board"]
        if needed and not any(all(getattr(entry, key) for key in needed) and {*names} & {name, *entry.equipments} for name, entry in entries.items()):
            return f"No: no board with {' and '.join(needed)} is connected"
        return f"Needs wires: {test['wiring']}" if "wiring" in test else "Yes"

    return [[test["test_id"], test["description"], "Yes", hil(test)] for test in tests]


def pipeline_rows(entries: dict[str, DeviceEntry], states: dict[str, str], programs: list[list[str]]) -> list[list[str]]:
    """Return pipeline, board, whether it can run here, and whether a GitHub issue may start it."""
    try:
        good, bad = load_pipelines()
    except ToolError:
        return []
    try:
        issues = load_issues_config().pipelines
    except ToolError:
        issues = []
    missing = {row[1] for row in programs if row[3] != INSTALLED}

    def can_run(device: str | None) -> str:
        if not device:
            return "Yes"
        if not (entry := entries.get(device)):
            return f"No: {device} is not registered"
        if entry.target:
            qemu = "qemu-system-xtensa" if entry.target == ESP32 else "qemu-system-arm"
            return f"No: {qemu} is missing" if qemu in missing else "Yes"
        unplugged = [name for name in entry.equipments if states.get(name) == UNPLUGGED]
        return f"No: {unplugged[0]} is not connected" if unplugged else "Yes, after approval"

    rows = {
        name: [name, config.device or "none", "No: it has only one step" if has_one_step(config) else can_run(config.device), "Yes" if name in issues else "No"]
        for name, config in good.items()
    }
    rows |= {name: [name, "-", "No: its settings are wrong", "No"] for name in bad}
    return [rows[name] for name in sorted(rows)]


def as_text(data: dict) -> str:
    """Return the same tables for a terminal."""
    lines = [f"{data['server']}, {data['version']}, {data['updated']}"]
    for key, rows in data.items():
        if isinstance(rows, list):
            lines += ["", key.upper()]
            widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))] if rows else []
            lines += ["  " + "  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip() for row in rows] or ["  none"]
    return "\n".join(lines)
