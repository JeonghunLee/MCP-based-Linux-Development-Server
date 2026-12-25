"""The status of each Sub MCP area, from what is registered with the Main MCP.

A missing tool or cable is noticed here, but not whether a board or a tool that is present also works.
"""

from dataclasses import dataclass
from pathlib import Path
from shutil import which

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DeviceEntry, has_local_llm, load_config, load_local_llm_config, load_result_dir
from main_mcp.locks import main_client
from main_mcp.main_mcp import Claim
from pipeline_runner.results import TimeEstimate, estimate_end
from sub_mcp.equipment.usb import digilent_error, usb_error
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


def is_board(entry: DeviceEntry) -> bool:
    """An entry without a connection to a board is an instrument."""
    return bool(entry.target or entry.serial or entry.gdb or entry.power or entry.ssh)


def device_mcp(name: str, entry: DeviceEntry) -> str:
    """Every board and every instrument has its own Sub MCP."""
    return f"{'Target Board' if is_board(entry) else 'Equipment'} MCP {name}"


def run_estimate(claim: Claim) -> TimeEstimate | None:
    """Estimate when a pipeline run ends. Its claim has the name "pipeline/<name> in <directory>"."""
    name, found, directory = claim.resource.removeprefix("pipeline/").partition(" in ")
    if not found or not claim.resource.startswith("pipeline/"):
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
        return _missing_tool("qemu-system-arm")
    for port in (entry.serial, entry.scpi):
        if port and port.startswith("/") and not Path(port).exists():
            return f"{port} does not exist. Is the cable connected?"
    if entry.digilent:  # does not open the device, because that could disturb a program that uses it
        found = any(any(Path(folder).glob("libdwf.so*")) for folder in ("/usr/lib", "/usr/local/lib"))
        return digilent_error(entry.digilent) if found else "The Digilent WaveForms SDK is not installed."
    if entry.usb_id:
        return usb_error(entry.usb_id, entry.serial_number)
    return _missing_tool("ssh") if entry.ssh else ""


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
    errors |= {mcp: _missing(entries[name]) for mcp, name in devices.items()}
    result = []
    for mcp in [BUILD, PROFILING, DEBUG, *devices]:
        runs = [claim for claim in claims if mcp in claim.mcps]
        if runs:
            used_by = [f"{run.resource}" + (f", {run.progress}" if run.progress else "") for run in runs]
            in_pipeline = any(run.purpose != SINGLE_BUILD for run in runs)
            result.append(McpStatus(mcp, "pipeline" if in_pipeline else "busy", used_by, errors.get(mcp, "")))
            continue
        holders = [f"{claim.agent}: {claim.purpose}" for claim in claims if claim.resource == devices.get(mcp)]
        if mcp == PROFILING and (jobs := main_client().request("jobs")["areas"].get("profiling")):
            holders = [f"{jobs} single job{'s' if jobs > 1 else ''}"]
        error = errors.get(mcp, "")
        result.append(McpStatus(mcp, "busy" if holders else "error" if error else "idle", holders, error))
    if has_local_llm():
        jobs = [job for job in Queue().records(100) if job.status in ("waiting", "running")]
        users = [f"{job.who}: {job.what[:200]} ({job.status})" for job in jobs]
        error = _local_llm_error()
        result.append(McpStatus(LOCAL_LLM, "busy" if jobs else "error" if error else "idle", users, error))
    return result
