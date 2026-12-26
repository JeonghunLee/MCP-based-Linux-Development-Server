"""The status of each Sub MCP area, from what is registered with the Main MCP.

A missing tool or cable is noticed here, but not whether a board or a tool that is present also works.
"""

from dataclasses import dataclass, field
from pathlib import Path
from shutil import which

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DeviceEntry, has_local_llm, load_config, load_local_llm_config, load_result_dir
from main_mcp.locks import main_client
from main_mcp.main_mcp import Claim
from pipeline_runner.results import TimeEstimate, estimate_end
from sub_mcp.boards.qemu import find_qemu
from sub_mcp.debug.openocd import openocd_command
from sub_mcp.equipment.usb import adapter_of, digilent_error, usb_error
from sub_mcp.local_llm.local_llm import list_models
from sub_mcp.local_llm.work_queue import Queue
from sub_mcp.profiling.profiler import find_perf

BUILD = "Build MCP"
PROFILING = "Profiling MCP"
DEBUG = "Debug MCP"
LOCAL_LLM = "Local LLM MCP"
SINGLE_BUILD = "build"  # the purpose of a job of build_project
NO_BOARD = "no board"  # the purpose of a run without a device


@dataclass
class McpStatus:
    name: str
    status: str  # "idle", "pipeline" (a run uses it), "error" (a tool or a cable is missing, or Ollama does not answer), or "busy" (someone holds its device, or it has single jobs)
    used_by: list[str]  # several pipelines can use the same tools at the same time
    error: str = ""  # what is missing, also while it is in use
    same_hardware: list[str] = field(default_factory=list)  # a board and the instruments that it is connected through


def is_board(entry: DeviceEntry) -> bool:
    """An entry without a connection to a board is an instrument."""
    return bool(entry.target or entry.serial or entry.gdb or entry.openocd or entry.power or entry.ssh)


def device_mcp(name: str, entry: DeviceEntry) -> str:
    """Every board and every instrument has its own Sub MCP."""
    return f"{'Target Board' if is_board(entry) else 'Equipment'} MCP {name}"


def run_estimate(claim: Claim) -> TimeEstimate | None:
    """Estimate when a run ends. Its claim has the name "pipeline/<name> in <directory>", or "test/..." for a test job."""
    kind, _, rest = claim.resource.partition("/")
    name, found, directory = rest.partition(" in ")
    if not found or kind not in ("pipeline", "test"):
        return None
    device = None if claim.purpose == NO_BOARD else claim.purpose
    return estimate_end(load_result_dir(), name, directory, device, claim.since)


def _missing_perf() -> str:
    try:
        find_perf()
    except ToolError as exc:
        return str(exc)
    return ""


def _missing_tool(*names: str) -> str:
    """Any one of the tools is enough."""
    return "" if any(which(name) for name in names) else f"{names[0]} is not installed."


def _missing(entry: DeviceEntry) -> str:
    if entry.target:
        try:
            find_qemu(entry.target)
        except ToolError as exc:
            return str(exc)
        return ""
    if entry.openocd:
        try:
            openocd_command(entry.openocd)
        except ToolError as exc:
            return str(exc)
    for port in (entry.serial, entry.scpi):
        if port and port.startswith("/") and not Path(port).exists():
            return f"{port} does not exist. Is the cable connected?"
    if entry.digilent:  # does not open the device, because that could disturb a program that uses it
        found = any(any(Path(folder).glob("libdwf.so*")) for folder in ("/usr/lib", "/usr/local/lib"))
        return digilent_error(entry.digilent) if found else "The Digilent WaveForms SDK is not installed."
    if entry.usb_id:
        return usb_error(entry.usb_id, entry.serial_number)
    return _missing_tool("ssh") if entry.ssh else ""


def _unmarked_equipment(entry: DeviceEntry, devices: dict[str, DeviceEntry]) -> str:
    """Tell if the UART of a board belongs to an instrument in the settings that the board does not name."""
    if not entry.serial or not (adapter := adapter_of(entry.serial)):
        return ""
    for name, other in devices.items():
        same = other.usb_id == adapter.id and other.serial_number in (None, adapter.serial_number)
        if same and bool(other.digilent) == (adapter.kind == "digilent") and name not in entry.equipments:
            return f'{entry.serial} belongs to {name}. Add equipments = ["{name}"] to the board in devices.toml.'
    return ""


def _local_llm_error() -> str:
    try:
        config = load_local_llm_config()
        models = list_models(config, timeout=2)
    except ToolError as exc:
        return str(exc)
    installed = config.model in models or f"{config.model}:latest" in models
    return "" if installed else f"The model {config.model} is not installed in Ollama."


def read_mcp_status() -> list[McpStatus]:
    claims = main_client().status()
    entries = load_config().devices
    devices = {device_mcp(name, entry): name for name, entry in entries.items()}
    errors = {PROFILING: _missing_perf(), DEBUG: _missing_tool("gdb-multiarch", "arm-none-eabi-gdb")}
    errors |= {mcp: _missing(entries[name]) or _unmarked_equipment(entries[name], entries) for mcp, name in devices.items()}
    shared = {name: [*entry.equipments, *(board for board, other in entries.items() if name in other.equipments)]
              for name, entry in entries.items()}  # fmt: skip
    result = []
    for mcp in [BUILD, PROFILING, DEBUG, *devices]:
        # A pipeline on a board also uses the adapter that the board is connected through, and the other way round.
        same = {mcp, *(device_mcp(name, entries[name]) for name in shared.get(devices.get(mcp), []) if name in entries)}
        runs = [claim for claim in claims if same & set(claim.mcps)]
        if runs:
            used_by = [f"{run.resource}" + (f", {run.progress}" if run.progress else "") for run in runs]
            in_pipeline = any(run.resource.startswith("pipeline/") and run.purpose != SINGLE_BUILD for run in runs)
            result.append(McpStatus(mcp, "pipeline" if in_pipeline else "busy", used_by, errors.get(mcp, ""), shared.get(devices.get(mcp), [])))
            continue
        holders = [f"{claim.agent}: {claim.purpose}" for claim in claims if devices.get(mcp) in claim.hardware()]
        if mcp == PROFILING and (jobs := main_client().request("jobs")["areas"].get("profiling")):
            holders = [f"{jobs} single job{'s' if jobs > 1 else ''}"]
        error = errors.get(mcp, "")
        status = "busy" if holders else "error" if error else "idle"
        result.append(McpStatus(mcp, status, holders, error, shared.get(devices.get(mcp), [])))
    if has_local_llm():
        jobs = [job for job in Queue().records(100) if job.status in ("waiting", "running")]
        users = [f"{job.who}: {job.what[:200]} ({job.status})" for job in jobs]
        error = _local_llm_error()
        result.append(McpStatus(LOCAL_LLM, "busy" if jobs else "error" if error else "idle", users, error))
    return result
