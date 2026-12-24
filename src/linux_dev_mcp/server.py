"""MCP server entry point.

The STDIO transport uses stdout for protocol messages, so never print to stdout.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from linux_dev_mcp.config import load_config
from linux_dev_mcp.locks import Holder, LockManager
from linux_dev_mcp.system import SystemInfo, read_system_info

mcp = MCPServer("linux-dev-mcp", version="0.1.0")
locks = LockManager()


@dataclass
class Device:
    name: str
    description: str
    locked: bool
    holder: Holder | None  # None while locked means a process outside the MCP server


def _lock_path(device: str) -> Path:
    config = load_config()
    if device not in config.devices:
        raise ToolError(f"Unknown device {device!r}. Use get_devices to list the devices.")
    return config.lock_dir / f"{device}.lock"


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_system_info() -> SystemInfo:
    """Get the OS, kernel, CPU, memory, root disk, and uptime of the Linux development server."""
    return read_system_info()


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_devices() -> list[Device]:
    """List the shared devices and who has locked them."""
    config = load_config()
    devices = []
    for name, description in config.devices.items():
        locked, holder = locks.status(name, config.lock_dir / f"{name}.lock")
        devices.append(Device(name, description, locked, holder))
    return devices


@mcp.tool()
def lock_device(
    device: str,
    purpose: Annotated[str, Field(min_length=1, max_length=200, description="What the device is needed for")],
    ctx: Context,
    timeout_seconds: Annotated[
        int, Field(ge=1, le=86400, description="Release the lock automatically after this time")
    ] = 1800,
) -> Holder:
    """Lock a shared device for exclusive use before touching it.

    Fails at once if the device is in use. Call again while holding the lock to extend it.
    The lock is released by unlock_device, at the timeout, or when this connection closes.
    While holding it, do not wrap commands for the same device in flock: they would block.
    """
    client = ctx.session.client_params
    agent = client.client_info.name if client else "unknown"
    return locks.acquire(device, _lock_path(device), agent, purpose, timeout_seconds)


@mcp.tool()
def unlock_device(device: str) -> str:
    """Release a device locked by this connection."""
    locks.release(device)
    return f"{device} is unlocked."


def main() -> None:
    mcp.run("stdio")
