"""The checklist of a server: which programs and permissions are there, what they are for, and how to get the missing ones."""

import ctypes.util
import importlib.util
import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DeviceEntry, load_config, load_local_llm_config, load_tools_dir

OK, MISSING, NO_PERMISSION, NOT_NEEDED, NOT_POSSIBLE = "OK", "MISSING", "NO PERMISSION", "not needed", "not possible"
TASK = 'the task "Setup: Install Missing Tools", or lnxdev-config --check --install'
MENU_FOLDERS = ("/etc/xdg/menus", "/usr/share/desktop-directories")  # WaveForms does not install without them on a server
PCB_TOOLS = "bash scripts/setup_pcb_tools.sh"  # in this repository
OLDEST_KICAD = 8  # the first one that checks the rules without a window


@dataclass(frozen=True)
class Item:
    group: str
    name: str
    purpose: str
    package: str = ""  # of Ubuntu
    repository: str = ""  # where the package comes from, if not from Ubuntu
    download: str = ""  # the page where only a person can download it
    file: str = ""  # the name of this file: <package>_*
    how: str = ""  # what to do if it is none of them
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


def _kicad() -> bool:
    if not (program := find("kicad-cli")):
        return False
    done = subprocess.run([program, "version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    number = done.stdout.partition(".")[0].strip()
    return number.isdigit() and int(number) >= OLDEST_KICAD


def _cocotb() -> bool:
    return importlib.util.find_spec("cocotb") is not None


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


def _installed(name: str) -> Callable[[], bool]:
    """For large programs that only a few servers want: they are never called missing."""
    return lambda: bool(find(name))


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
    Item("Base", "pandoc", "Reports as Word and other files", how="lnxdev-report install"),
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
    Item("Test tools", "valgrind", "memcheck, helgrind, massif, and callgrind", "valgrind"),
    Item("Test tools", "tcpdump", "Network packets", "tcpdump", allowed=_may_capture,
         permission='sudo setcap cap_net_raw,cap_net_admin=eip "$(command -v tcpdump)"     # every user can then see all packets'),
    Item("Test tools", "usbmon", "USB transfers; the kernel must have it", possible=_kernel_has_usbmon, how="sudo modprobe usbmon", find=lambda: Path("/dev/usbmon0").exists(),
         allowed=lambda: os.access("/dev/usbmon0", os.R_OK), permission='sudo setfacl -m "u:$USER:r" /dev/usbmon*     # until the next restart'),
    Item("FPGA tools", "iverilog", "Simulate the logic of an FPGA", "iverilog"),
    Item("FPGA tools", "cocotb", "Python part of the same simulation", how="It comes with the server: Setup: Install on Server, or on WSL", find=_cocotb),
    Item("PCB tools", "ngspice", "Simulate an analog circuit", "ngspice"),
    Item("PCB tools", "gerbv", "Check the files for the factory", "gerbv"),
    Item("PCB tools", "kicad-cli", "Check a design, and make the files for the factory", "kicad", repository="ppa:kicad/kicad-10.0-releases", find=_kicad),
    Item("PCB tools", "fasthenry", "Resistance and inductance of a track", how=f"{PCB_TOOLS} copper"),
    Item("PCB tools", "fastcap", "Capacitance between tracks", how=f"{PCB_TOOLS} copper"),
    Item("PCB tools", "pcb-python", "Impedance of a track from the layers of the board", how=f"{PCB_TOOLS} copper"),
    Item("PCB tools", "gnuradio-python", "Frequencies of a signal, with GNU Radio (2.3 GB)", how=f"{PCB_TOOLS} gnuradio", needed=_installed("gnuradio-python")),
    Item("PCB tools", "openems-python", "Fields of fast signals, with openEMS (2.6 GB)", how=f"{PCB_TOOLS} openems", needed=_installed("openems-python")),
    Item("PCB tools", "Xyce", "Simulate a very large circuit", how=f"{PCB_TOOLS} xyce", needed=_installed("Xyce")),
    Item("Profilers", "perf", "Functions that need the CPU", "linux-tools-generic", find=_perf, allowed=_may_use_perf,
         permission="sudo sysctl kernel.perf_event_paranoid=2     # until the next restart"),
    Item("Profilers", "time", "Time and memory of a program", "time", find=lambda: bool(find("time"))),
    Item("Profilers", "vmstat", "Load of the server", "procps"),
    Item("Profilers", "gprof", "Time and calls of each function", "binutils"),
    Item("Profilers", "uftrace", "Exact time of each call of a function", "uftrace"),
    Item("Profilers", "systemd-analyze", "What was slow when the server started", "systemd"),
    Item("Profilers", "iperf3", "Speed of the network", "iperf3"),
    Item("Equipment", "Adept Runtime", "USB connection to a Digilent device", file="digilent.adept.runtime_*amd64.deb",
         download="https://digilent.com/reference/software/adept/runtime-previous-versions",
         find=lambda: bool(ctypes.util.find_library("dmgr")), needed=_any_device(lambda entry: entry.digilent)),
    Item("Equipment", "WaveForms SDK", "Measure with a Digilent device", file="digilent.waveforms_*amd64.deb",
         download="https://digilent.com/reference/software/waveforms/waveforms-3/previous-versions",
         find=lambda: bool(ctypes.util.find_library("dwf")), needed=_any_device(lambda entry: entry.digilent)),
    Item("Local LLM", "ollama", "Easy work of the agents", how="See the page Local LLM of the documentation", needed=_has_local_llm),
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


def downloaded(item: Item) -> Path | None:
    """Return the newest file that a person has downloaded for this program, also in the folder of Windows behind WSL."""
    found = []
    for folder in (Path.home() / "Downloads", *Path("/mnt/c/Users").glob("*/Downloads")):
        try:
            found += [path for path in folder.glob(item.file) if path.is_file()]
        except OSError:  # the folder of somebody else
            continue
    return max(found, key=lambda path: path.stat().st_mtime, default=None)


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
    missing = [row.item for row in rows if row.state == MISSING]
    if packages := missing_packages(rows):
        lines += ["", f"Automatic: {TASK}", f"  {' '.join(packages)}"]
    if files := [item for item in missing if item.file]:
        lines += ["", "Download by hand in a browser, then start the same task:"]
        for item in files:
            path = downloaded(item)
            lines += [f"  {item.name:17} {item.file}", f"  {'':17} {f'downloaded: {path}' if path else item.download}"]
    if own := [item for item in missing if not item.package and not item.file]:
        lines += ["", "With a way of its own:", *(f"  {item.name:17} {item.how}" for item in own)]
    if closed := [row.item for row in rows if row.state == NO_PERMISSION]:
        lines += ["", "Permissions, which only you decide:", *(f"  {item.permission}" for item in closed)]
    return "\n".join(lines[1:])


def install(rows: list[Row]) -> int:
    """Install what is missing: packages, also of other repositories, and files that were downloaded. Permissions stay a decision of the user."""
    missing = [row.item for row in rows if row.state == MISSING]
    packages, files = missing_packages(rows), {item.name: downloaded(item) for item in missing if item.file}
    if absent := [name for name, path in files.items() if not path]:
        print(f"\nNot downloaded yet: {', '.join(absent)}. See the addresses above.")
        files = {}  # they need each other
    if not packages and not files:
        print("\nNothing can be installed automatically.")
        return 0
    if not shutil.which("apt-get"):
        raise ToolError(f"This is not Ubuntu or Debian. Install these yourself: {' '.join([*packages, *files])}")
    for item in missing:
        if files and item.file:
            path, expected = files[item.name], item.file.partition("_")[0]
            done = subprocess.run(["dpkg-deb", "-f", str(path), "Package"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
            if done.stdout.strip() != expected:
                raise ToolError(f"{path} is not the package {expected}. Download it again.")
    commands = [["add-apt-repository", "-y", item.repository] for item in missing if item.repository]
    commands.append(["apt-get", "update", "-q"])
    if files:
        commands.append(["mkdir", "-p", *MENU_FOLDERS])
    commands.append(["apt-get", "install", "-y", "--no-install-recommends", *packages, *map(str, files.values())])
    for command in commands:
        command = [*([] if os.geteuid() == 0 else ["sudo"]), *command]
        print(f"\n{' '.join(command)}\n", flush=True)
        if code := subprocess.run(command).returncode:
            return code
    print(f"\n{as_text(checklist())}")
    return 0
