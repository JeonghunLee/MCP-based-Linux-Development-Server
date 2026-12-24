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

from linux_dev_mcp.config import DeviceEntry, load_config
from linux_dev_mcp.cortex_m import CrashDump, to_hex
from linux_dev_mcp.locks import Holder, LockManager
from linux_dev_mcp.qemu import QemuTarget
from linux_dev_mcp.system import SystemInfo, read_system_info

mcp = MCPServer("linux-dev-mcp", version="0.2.0")
boards: dict[str, QemuTarget] = {}  # running virtual boards, guarded by the device locks


def _stop_board(device: str) -> None:
    if board := boards.pop(device, None):
        board.stop()


locks = LockManager(on_release=_stop_board)


@dataclass
class Device:
    name: str
    description: str
    target: str | None  # None means that only locking is supported
    locked: bool
    holder: Holder | None  # None while locked means a process outside the MCP server


@dataclass
class UartLog:
    text: str
    truncated: bool  # the start of the log was dropped
    running: bool


def _find_device(device: str) -> tuple[DeviceEntry, Path]:
    config = load_config()
    if device not in config.devices:
        raise ToolError(f"Unknown device {device!r}. Use get_devices to list the devices.")
    return config.devices[device], config.lock_dir / f"{device}.lock"


def _running_board(device: str) -> QemuTarget:
    if device not in boards:
        raise ToolError(f"{device} has no firmware. Call flash_firmware first.")
    return boards[device]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_system_info() -> SystemInfo:
    """Get the OS, kernel, CPU, memory, root disk, and uptime of the Linux development server."""
    return read_system_info()


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_devices() -> list[Device]:
    """List the shared devices and who has locked them."""
    config = load_config()
    devices = []
    for name, entry in config.devices.items():
        locked, holder = locks.status(name, config.lock_dir / f"{name}.lock")
        devices.append(Device(name, entry.description, entry.target, locked, holder))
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
    _, lock_path = _find_device(device)
    client = ctx.session.client_params
    agent = client.client_info.name if client else "unknown"
    return locks.acquire(device, lock_path, agent, purpose, timeout_seconds)


@mcp.tool()
def unlock_device(device: str) -> str:
    """Release a device locked by this connection. A virtual board is stopped."""
    locks.release(device)
    return f"{device} is unlocked."


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def flash_firmware(
    device: str,
    firmware: Annotated[str, Field(description="Absolute path of an ELF file on the Linux development server")],
) -> str:
    """Load firmware onto a device and start it. Requires lock_device."""
    entry, _ = _find_device(device)
    if entry.target is None:
        raise ToolError(f"{device} has no target configured, so it cannot be flashed.")
    with locks.holding(device):
        _stop_board(device)
        boards[device] = QemuTarget(Path(firmware))
    return f"{device} is running {firmware}."


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def reset_target(device: str) -> str:
    """Reset a device, restart its firmware, and start a new UART log. Requires lock_device."""
    with locks.holding(device):
        _running_board(device).reset()
    return f"{device} was reset."


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def read_uart_log(
    device: str,
    wait_for: Annotated[
        str | None, Field(min_length=1, max_length=200, description="Wait until the log contains this text")
    ] = None,
    timeout_seconds: Annotated[float, Field(gt=0, le=60, description="Longest time to wait for the text")] = 10,
) -> UartLog:
    """Read the last 32 KiB of UART output since the last flash or reset. Requires lock_device.

    If wait_for does not appear in time, the log so far is returned without an error.
    """
    with locks.holding(device):
        board = _running_board(device)
    text, truncated = board.read_log(wait_for, timeout_seconds)
    return UartLog(text, truncated, board.running)


def _parse_address(text: str) -> int:
    try:
        address = int(text, 16) if text.startswith("0x") else -1
    except ValueError:
        address = -1
    if not 0 <= address <= 0xFFFFFFFC or address % 4:
        raise ToolError(f"{text!r} is neither a core register nor a word-aligned address such as 0x40004004.")
    return address


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def read_register(
    device: str,
    register: Annotated[
        str, Field(description="r0 to r12, sp, lr, pc, xpsr, or the hex address of a 32-bit register or memory word")
    ],
) -> str:
    """Read a core register, peripheral register, or memory word as hex. Requires lock_device.

    The processor is paused for an instant. Reading some peripheral registers changes their state.
    """
    name = register.strip().lower()
    with locks.holding(device):
        board = _running_board(device)
        registers = board.read_registers()
        value = registers[name] if name in registers else board.read_word(_parse_address(name))
    return to_hex(value)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_crash_dump(device: str) -> CrashDump:
    """Explain why firmware crashed: fault type, cause, faulting pc, registers, and stack. Requires lock_device.

    Look up the source of an address with: arm-none-eabi-addr2line -f -e <firmware.elf> <pc>
    """
    with locks.holding(device):
        return _running_board(device).crash_dump()


def main() -> None:
    mcp.run("stdio")
