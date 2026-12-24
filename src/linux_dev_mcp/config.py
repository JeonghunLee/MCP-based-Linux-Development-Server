"""Device configuration."""

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

DEFAULT_PATH = Path("~/.config/linux-dev-mcp/devices.toml")
TARGETS = ("qemu-mps2-an385",)
DEVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


@dataclass
class DeviceEntry:
    description: str
    target: str | None  # how to flash and reset the device, or None if only locking is supported


@dataclass
class DeviceConfig:
    lock_dir: Path
    devices: dict[str, DeviceEntry]


def load_config() -> DeviceConfig:
    path = Path(os.environ.get("LINUX_DEV_MCP_CONFIG", DEFAULT_PATH)).expanduser()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ToolError(f"No device configuration at {path}. See configs/devices.example.toml.") from None
    except (OSError, ValueError) as exc:
        raise ToolError(f"Cannot read device configuration {path}: {exc}") from exc

    devices = data.get("devices", {})
    if not isinstance(devices, dict) or not all(isinstance(entry, dict) for entry in devices.values()):
        raise ToolError(f"Each device in {path} must be a [devices.<name>] table.")
    for name, entry in devices.items():
        # The name becomes a file name in lock_dir.
        if not DEVICE_NAME.fullmatch(name):
            raise ToolError(f"Invalid device name {name!r} in {path}.")
        if entry.get("target") not in (None, *TARGETS):
            raise ToolError(f"Unknown target for {name} in {path}. Supported: {', '.join(TARGETS)}.")

    return DeviceConfig(
        lock_dir=Path(str(data.get("lock_dir", "/tmp"))).expanduser(),
        devices={
            name: DeviceEntry(str(entry.get("description", "")), entry.get("target"))
            for name, entry in devices.items()
        },
    )
