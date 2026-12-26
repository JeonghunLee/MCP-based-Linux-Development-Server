"""The checklist of a server: which programs and permissions are there, what they are for, and how to get the missing ones."""

import ctypes.util
import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DeviceEntry, load_config, load_local_llm_config, load_tools_dir

OK, MISSING, NO_PERMISSION, NOT_NEEDED, NOT_POSSIBLE = "OK", "MISSING", "NO PERMISSION", "not needed", "not possible"


@dataclass(frozen=True)
class Item:
    group: str
    name: str
    purpose: str
    package: str = ""  # of Ubuntu
    how: str = ""  # what to do if it is not a package
    find: Callable[[], bool] | None = None  # instead of looking for a program with this name
    allowed: Callable[[], bool] | None = None  # may this account use it?
    permission: str = ""  # the command that allows it
    needed: Callable[[], bool] | None = None  # is it needed with the settings of this server?
    possible: Callable[[], bool] | None = None  # can this computer have it at all?


@dataclass(frozen=True)
class Row:
    item: Item
    state: str


def find(name: str) -> str | None:
    """Return a program of the system or of mcp/tools."""
    path = os.pathsep.join([os.environ.get("PATH", ""), "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    try:
        path = f"{load_tools_dir()}{os.pathsep}{path}"
    except ToolError:
        pass
    return shutil.which(name, path=path)


def _perf() -> bool:
    from sub_mcp.profiling.profiler import find_perf

    try:
        return bool(find_perf())
    except ToolError:
        return False


def _may_use_perf() -> bool:
    return int(Path("/proc/sys/kernel/perf_event_paranoid").read_text()) <= 2 or os.geteuid() == 0


def _may_capture() -> bool:
    if os.geteuid() == 0:
        return True
    try:
        return bool(os.getxattr(os.path.realpath(find("tcpdump")), "security.capability"))
    except OSError:
        return False


def _kernel_has_usbmon() -> bool:
    """The kernel of WSL is built without it."""
    if Path("/dev/usbmon0").exists():
        return True
    modinfo = find("modinfo")
    return not modinfo or subprocess.run([modinfo, "usbmon"], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode == 0


def _any_device(test: Callable[[DeviceEntry], object]) -> Callable[[], bool]:
    def needed() -> bool:
        return any(map(test, load_config().devices.values()))

    return needed


def _serial_ports_open() -> bool:
    ports = [entry.serial for entry in load_config().devices.values() if entry.serial and Path(entry.serial).exists()]
    return all(os.access(port, os.R_OK | os.W_OK) for port in ports)


def _has_local_llm() -> bool:
    try:
        return bool(load_local_llm_config())
    except ToolError:
        return False


ITEMS = [
    Item("Base", "git", "Versions of the projects", "git"),
    Item("Base", "ssh", "Connection to other computers and boards", "openssh-client"),
    Item("Base", "gcc", "Build programs of the server", "gcc"),
    Item("Base", "make", "Build the example firmware", "make"),
    Item("Virtual board", "qemu-system-arm", "Virtual Cortex-M3 board", "qemu-system-arm"),
    Item("Virtual board", "arm-none-eabi-as", "Its example firmware", "binutils-arm-none-eabi"),
    Item("ESP32", "idf.py", "Build, flash, and debug an ESP32, also the virtual one", how="bash scripts/setup_esp_idf.sh     # in this repository"),
    Item("Real board", "openocd", "Flash and debug through JTAG or SWD", "openocd"),
    Item("Real board", "serial ports", "Read and write the UART", find=lambda: True, allowed=_serial_ports_open,
         permission='sudo usermod -aG dialout "$USER"     # then log in again'),
    Item("Test tools", "gdb", "Crash of a program", "gdb"),
    Item("Test tools", "gdb-multiarch", "Debug a board", "gdb-multiarch"),
    Item("Test tools", "strace", "Calls of the kernel", "strace"),
    Item("Test tools", "ltrace", "Calls of libraries", "ltrace"),
    Item("Test tools", "valgrind", "memcheck, helgrind, and massif", "valgrind"),
    Item("Test tools", "tcpdump", "Network packets", "tcpdump", allowed=_may_capture,
         permission='sudo setcap cap_net_raw,cap_net_admin=eip "$(command -v tcpdump)"     # every user can then see all packets'),
    Item("Test tools", "usbmon", "USB transfers; the kernel must have it", possible=_kernel_has_usbmon, how="sudo modprobe usbmon", find=lambda: Path("/dev/usbmon0").exists(),
         allowed=lambda: os.access("/dev/usbmon0", os.R_OK), permission='sudo setfacl -m "u:$USER:r" /dev/usbmon*     # until the next restart'),
    Item("Test tools", "iverilog", "Simulate the logic of an FPGA", "iverilog"),
    Item("PCB tools", "ngspice", "Simulate an analog circuit", "ngspice"),
    Item("PCB tools", "gerbv", "Check the files for the factory", "gerbv"),
    Item("PCB tools", "kicad-cli", "Check a design, and make the files for the factory",
         how="sudo add-apt-repository ppa:kicad/kicad-10.0-releases && sudo apt install --no-install-recommends kicad     # that of Ubuntu 24.04 is too old"),
    Item("Profilers", "perf", "Functions that need the CPU", "linux-tools-generic", find=_perf, allowed=_may_use_perf,
         permission="sudo sysctl kernel.perf_event_paranoid=2     # until the next restart"),
    Item("Profilers", "time", "Time and memory of a program", "time", find=lambda: bool(find("time"))),
    Item("Profilers", "vmstat", "Load of the server", "procps"),
    Item("Equipment", "WaveForms SDK", "Measure with a Digilent device", how="sudo apt install --no-install-recommends ./digilent.adept.runtime_*.deb ./digilent.waveforms_*.deb     # first download both from digilent.com, for Linux 64-bit",
         find=lambda: bool(ctypes.util.find_library("dwf")), needed=_any_device(lambda entry: entry.digilent)),
    Item("Local LLM", "ollama", "Easy work of the agents", how="See the page Local LLM", needed=_has_local_llm),
]  # fmt: skip


def check(item: Item) -> str:
    try:
        if item.needed and not item.needed():
            return NOT_NEEDED
        if item.possible and not item.possible():
            return NOT_POSSIBLE
        if not (item.find() if item.find else find(item.name)):
            return MISSING
        return OK if not item.allowed or item.allowed() else NO_PERMISSION
    except OSError:
        return NO_PERMISSION


def checklist() -> list[Row]:
    return [Row(item, check(item)) for item in ITEMS]


def missing_packages(rows: list[Row]) -> list[str]:
    return [row.item.package for row in rows if row.state == MISSING and row.item.package]


def as_text(rows: list[Row]) -> str:
    lines, group = [], ""
    for row in rows:
        if row.item.group != group:
            group = row.item.group
            lines += ["", group]
        mark = "x" if row.state == OK else "-" if row.state in (NOT_NEEDED, NOT_POSSIBLE) else " "
        lines.append(f"  [{mark}] {row.item.name:17} {row.state:14} {row.item.purpose}")
    count = sum(row.state in (OK, NOT_NEEDED, NOT_POSSIBLE) for row in rows)
    lines += ["", f"{count} of {len(rows)} are ready or not needed."]
    steps = []
    if packages := missing_packages(rows):
        steps += ["lnxdev-config --check --install     # asks for your password, and installs:", f"    {' '.join(packages)}"]
    for row in rows:
        if row.state == MISSING and not row.item.package:
            steps.append(row.item.how if "#" in row.item.how else f"{row.item.how}     # {row.item.name}")
        if row.state == NO_PERMISSION:
            steps.append(row.item.permission)
    if steps:
        lines += ["", "To do on the server:", *(f"  {step}" for step in steps)]
    return "\n".join(lines[1:])


def install(rows: list[Row]) -> int:
    """Install the missing packages of Ubuntu. Permissions stay a decision of the user."""
    if not (packages := missing_packages(rows)):
        print("\nNo package is missing.")
        return 0
    if not shutil.which("apt-get"):
        raise ToolError(f"This is not Ubuntu or Debian. Install these yourself: {' '.join(packages)}")
    command = [*([] if os.geteuid() == 0 else ["sudo"]), "apt-get", "install", "-y", *packages]
    print(f"\n{' '.join(command)}\n", flush=True)
    if code := subprocess.run(command).returncode:
        return code
    print(f"\n{as_text(checklist())}")
    return 0
