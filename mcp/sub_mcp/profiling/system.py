"""System information read from Linux."""

import os
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SystemInfo:
    os: str
    kernel: str
    architecture: str
    cpu_count: int
    memory_total_bytes: int
    memory_available_bytes: int
    root_disk_total_bytes: int
    root_disk_free_bytes: int
    uptime_seconds: float


def parse_meminfo(text: str) -> dict[str, int]:
    """Parse /proc/meminfo into bytes, keyed by field name."""
    fields = {}
    for line in text.splitlines():
        name, _, value = line.partition(":")
        parts = value.split()
        if len(parts) == 2 and parts[1] == "kB":
            fields[name] = int(parts[0]) * 1024
    return fields


def read_system_info() -> SystemInfo:
    memory = parse_meminfo(Path("/proc/meminfo").read_text())
    disk = shutil.disk_usage("/")
    return SystemInfo(
        os=platform.freedesktop_os_release()["PRETTY_NAME"],
        kernel=platform.release(),
        architecture=platform.machine(),
        cpu_count=os.cpu_count() or 1,
        memory_total_bytes=memory["MemTotal"],
        memory_available_bytes=memory["MemAvailable"],
        root_disk_total_bytes=disk.total,
        root_disk_free_bytes=disk.free,
        uptime_seconds=float(Path("/proc/uptime").read_text().split()[0]),
    )
