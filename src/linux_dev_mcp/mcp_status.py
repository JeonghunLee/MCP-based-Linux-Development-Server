"""The status of each Sub MCP area, from what is registered with the Main MCP.

The Sub MCPs are not processes of their own yet. Therefore nothing here says whether the tools of an area work.
"""

from dataclasses import dataclass

from linux_dev_mcp.config import DeviceEntry, load_config, load_result_dir
from linux_dev_mcp.locks import main_client
from linux_dev_mcp.main_mcp import Claim
from linux_dev_mcp.results import TimeEstimate, estimate_end

BUILD = "Build MCP"
PROFILING = "Profiling MCP"
DEBUG = "Debug MCP"
NO_BOARD = "no board"  # the purpose of a run without a device


@dataclass
class McpStatus:
    name: str
    status: str  # "idle", "pipeline" (a run uses it), or "busy" (someone holds its device)
    used_by: list[str]  # several pipelines can use the same tools at the same time


def device_mcp(name: str, entry: DeviceEntry) -> str:
    """Every board and every instrument has its own Sub MCP."""
    is_board = entry.target or entry.serial or entry.gdb or entry.power or entry.ssh
    return f"{'Target Board' if is_board else 'Equipment'} MCP {name}"


def run_estimate(claim: Claim) -> TimeEstimate | None:
    """Estimate when a pipeline run ends. Its claim has the name "pipeline/<name> in <directory>"."""
    name, found, directory = claim.resource.removeprefix("pipeline/").partition(" in ")
    if not found or not claim.resource.startswith("pipeline/"):
        return None
    device = None if claim.purpose == NO_BOARD else claim.purpose
    return estimate_end(load_result_dir(), name, directory, device, claim.since)


def read_mcp_status() -> list[McpStatus]:
    claims = main_client().status()
    devices = {device_mcp(name, entry): name for name, entry in load_config().devices.items()}
    result = []
    for mcp in [BUILD, PROFILING, DEBUG, *devices]:
        runs = [claim for claim in claims if mcp in claim.mcps]
        if runs:
            used_by = [f"{run.resource}" + (f", {run.progress}" if run.progress else "") for run in runs]
            result.append(McpStatus(mcp, "pipeline", used_by))
            continue
        holders = [f"{claim.agent}: {claim.purpose}" for claim in claims if claim.resource == devices.get(mcp)]
        result.append(McpStatus(mcp, "busy" if holders else "idle", holders))
    return result
