"""What a Linux computer did while it started, from systemd-analyze. This is what the program bootchart did before."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class Service:
    name: str
    begin: float  # seconds after the start of the computer
    seconds: float


def _run(*command: str) -> str:
    done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise RuntimeError(f"{command[0]}: {(done.stderr or done.stdout).strip()[:300]}")
    return done.stdout


def missing_program() -> str:
    """Return why the start cannot be read, or ""."""
    if not shutil.which("systemd-analyze"):
        return "systemd is missing"
    try:
        _run("systemd-analyze", "plot", "--json=short")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        return str(error)
    return ""


def read_boot() -> tuple[float, list[Service]]:
    return read_plot(_run("systemd-analyze", "plot", "--json=short"), _run("systemctl", "get-default").strip())


def read_plot(text: str, target: str) -> tuple[float, list[Service]]:
    """Return when the target was reached, and the services that started before it, the slowest one first."""
    units, _ = json.JSONDecoder().raw_decode(text)  # a second list with the times of the whole start follows
    end = next((unit["activated"] for unit in units if unit["name"] == target), 0)
    if not end:
        raise RuntimeError(f"The start has not reached {target} yet")
    services = [
        Service(unit["name"].removesuffix(".service"), unit["activating"] / 1e6, unit["time"] / 1e6)
        for unit in units if unit["name"].endswith(".service") and unit["time"] and unit["activated"] <= end
    ]  # fmt: skip
    return end / 1e6, sorted(services, key=lambda service: -service.seconds)
