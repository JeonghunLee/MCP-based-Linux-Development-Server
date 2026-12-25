"""Shared devices: locks, serial ports, virtual boards, and power. Used by the MCP server and by the commands.

Everything here belongs to this process: the Main MCP keeps other processes away from the devices.
"""

import json
import re
import shlex
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.config import DeviceEntry, PipelineConfig, PipelineStep, load_config
from linux_dev_mcp.gdb import run_gdb
from linux_dev_mcp.locks import Holder, LockManager
from linux_dev_mcp.mcp_status import BUILD, DEBUG, NO_BOARD, PROFILING, device_mcp
from linux_dev_mcp.pipeline import NotAvailable, PipelineRuns
from linux_dev_mcp.qemu import QemuTarget
from linux_dev_mcp.scpi import PowerSupply, Scpi
from linux_dev_mcp.ssh import run_ssh_command
from linux_dev_mcp.uart import Uart, open_serial

JOB_LOCK_SECONDS = 86400  # a job releases the device when it ends

# Running virtual boards and open serial ports, guarded by the device locks.
boards: dict[str, QemuTarget] = {}
ports: dict[str, Uart] = {}


def _stop_board(device: str) -> None:
    if board := boards.pop(device, None):
        board.stop()


def _close_port(device: str) -> None:
    if port := ports.pop(device, None):
        port.close()


def _disconnect(device: str) -> None:
    _stop_board(device)
    _close_port(device)


locks = LockManager(on_release=_disconnect)


def find_device(device: str) -> DeviceEntry:
    config = load_config()
    if device not in config.devices:
        raise ToolError(f"Unknown device {device!r}. Use get_devices to list the devices.")
    return config.devices[device]


def connected_uart(device: str) -> Uart:
    return ports[device] if device in ports else running_board(device).uart


def running_board(device: str) -> QemuTarget:
    if device not in boards:
        entry = find_device(device)
        if entry.target is None:
            raise ToolError(f"{device} does not support this. Only virtual boards do.")
        raise ToolError(f"{device} has no firmware. Call flash_firmware first.")
    return boards[device]


def lock_for(device: str, agent: str, purpose: str, timeout_seconds: int, job: object | None = None) -> Holder:
    """Lock a device or extend its lock, and open its serial port."""
    entry = find_device(device)
    holder = locks.acquire(device, agent, purpose, timeout_seconds, job)
    if entry.serial:
        try:
            with locks.holding(device):
                if device in ports and ports[device].closed:
                    _close_port(device)  # it was unplugged
                if device not in ports:
                    ports[device] = open_serial(entry.serial, entry.baudrate)
        except ToolError:
            locks.release(device)
            raise
    return holder


def flash(device: str, firmware: Path) -> None:
    entry = find_device(device)
    if entry.target is None:
        raise ToolError(f"{device} has no target configured, so it cannot be flashed.")
    with locks.holding(device):
        _stop_board(device)
        boards[device] = QemuTarget(firmware)


def debug(device: str, firmware: Path, commands: list[str], timeout_seconds: float) -> tuple[str, bool]:
    """Run GDB commands and return their output and whether the time ran out."""
    entry = find_device(device)
    with locks.holding(device):
        if entry.gdb:
            return run_gdb(entry.gdb, firmware, commands, timeout_seconds)
        board = running_board(device)
        result = run_gdb(board.gdb_address, firmware, commands, timeout_seconds)
        if board.running:
            board.resume()
        return result


def profile(device: str, seconds: float) -> list[tuple[float, str]]:
    """Return the share of time in percent of each function."""
    with locks.holding(device):
        samples = running_board(device).profile(seconds)
    total = samples.total()
    return [(round(100 * count / total, 1), name) for name, count in samples.most_common()]


def run_uart_command(device: str, command: list[str], timeout_seconds: float) -> tuple[int, str]:
    """Run a command in the shell on the serial console and return its exit code and output."""
    with locks.holding(device):
        uart = connected_uart(device)
    mark = f"ldm-{uuid.uuid4().hex[:12]}"
    # The console echoes this line. There the marks are followed by a space or a quote, so only the output matches.
    line = f"printf '%s:start\\n' {mark}; {shlex.join(command)}; printf '\\n%s:end:%d\\n' {mark} $?\n"
    pattern = re.compile(rf"{mark}:start\r*\n(.*?)\r*\n{mark}:end:(\d+)\r*\n".encode(), re.DOTALL)
    received = uart.exchange(line.encode(), f"{mark}:end:".encode(), pattern, timeout_seconds)
    match = pattern.search(received)
    if match:
        return int(match[2]), re.sub(r"\r+\n", "\n", match[1].decode(errors="replace"))
    if not uart.closed:
        uart.write(b"\x03")  # stop the command, so that the console can be used again
    reason = "did not end" if f"{mark}:start".encode() in received else "did not start; is a shell open on the console?"
    text = received.decode(errors="replace").strip()
    raise ToolError(f"The command {reason} Waited {timeout_seconds:g} seconds. Received: {text[-2000:] or 'nothing'}")


def switch_power(device: str, step: PipelineStep) -> tuple[str, str]:
    """Switch or measure the power of a board. Return why it failed, or "", and the log."""
    entry = find_device(device)
    if entry.target:
        if step.power != "cycle":
            raise NotAvailable("A virtual board has no power supply.")
        with locks.holding(device):
            board = running_board(device)
            board.reset()
        return _wait_for_output(board.uart, 0, step, lambda: "")
    if entry.power is None:
        if step.power == "measure":
            raise NotAvailable(f"No power supply is connected to {device}.")
        raise ToolError(f"{device} has no power supply in the configuration, so its power cannot be switched.")

    with locks.holding(device):
        uart = connected_uart(device) if step.expect else None  # before the power changes
    supply_entry = find_device(entry.power.supply)
    with Scpi(supply_entry.scpi, supply_entry.baudrate) as connection:
        supply = PowerSupply(connection, entry.power.channel)
        log: list[str] = []
        if step.power in ("cycle", "off"):
            supply.switch(on=False)
            log.append("Output off.")
        if step.power == "off":
            return "", "\n".join(log)
        if step.power == "cycle":
            time.sleep(step.off_seconds)
        since = uart.position if uart else 0
        if step.power in ("cycle", "on"):
            supply.switch(on=True)
            log.append("Output on.")

        over_limit = 0

        def measure() -> str:
            nonlocal over_limit
            voltage, current = supply.measure()
            log.append(f"voltage: {voltage:g} V, current: {current:g} A")
            over_limit = over_limit + 1 if current > entry.power.max_current else 0
            if over_limit < 2:  # a single high value can be the inrush current
                return ""
            supply.switch(on=False)
            log.append("Output off.")
            return f"The current of {current:g} A is above the limit of {entry.power.max_current:g} A. Switched off."

        failure = ""
        if uart:
            failure, text = _wait_for_output(uart, since, step, measure)
            log += ["", text]
        if not failure:
            for _ in range(3):  # the last values are those that are checked
                time.sleep(0.2)
                if failure := measure():
                    break
        return failure, "\n".join(log)


def _wait_for_output(uart: Uart, since: int, step: PipelineStep, poll: Callable[[], str]) -> tuple[str, str]:
    """Wait for the text that a board prints after power on. poll() returns why to stop earlier."""
    if not step.expect:
        return "", "The board was reset."
    deadline = time.monotonic() + step.timeout_seconds
    failure = f"{step.expect!r} did not appear on the UART within {step.timeout_seconds:g} seconds."
    while time.monotonic() < deadline and not uart.closed:
        if stopped := poll():
            failure = stopped
            break
        uart.read_log(step.expect, min(0.2, max(0.0, deadline - time.monotonic())), since)
        if uart.contains(step.expect, since):
            failure = ""
            break
    return failure, uart.text(since)


def _other_devices(config: PipelineConfig) -> list[str]:
    """Return the instruments that a pipeline uses besides its board."""
    steps = [*config.test, *config.check]
    names = [name for step in steps for name in step.uses]
    if config.device and any(step.power for step in steps):
        entry = find_device(config.device)
        if entry.power:
            names.append(entry.power.supply)
    return [name for name in dict.fromkeys(names) if name != config.device]


def run_name(config: PipelineConfig) -> str:
    """Return the name of a run at the Main MCP. The slash keeps it apart from the devices."""
    return f"pipeline/{config.name} in {config.directory}"


def used_mcps(config: PipelineConfig) -> list[str]:
    """Return the Sub MCPs that belong to a pipeline."""
    steps = [*config.test, *config.check]
    names = []
    if config.build or not config.device:  # without a board, tests are unit tests or simulations
        names.append(BUILD)
    if any(step.profile_seconds for step in steps):
        names.append(PROFILING)
    if any(step.gdb for step in steps):
        names.append(DEBUG)
    devices = ([config.device] if config.device else []) + _other_devices(config)
    return names + [device_mcp(name, find_device(name)) for name in devices]


def uses_hardware(config: PipelineConfig) -> bool:
    """Return whether a pipeline uses anything real, so that the user has to approve it."""
    if _other_devices(config):
        return True
    return config.device is not None and find_device(config.device).target is None


def board_label(config: PipelineConfig) -> str:
    """Every report tells apart virtual (MOCK) and real (HIL) boards."""
    if config.device is None:
        return NO_BOARD
    return f"{'MOCK' if find_device(config.device).target else 'HIL'} {config.device}"


class PipelineActions:
    """What pipelines do with devices."""

    def __init__(self) -> None:
        self._begin: dict[str, int] = {}  # where the UART output of the current run begins

    def label(self, config: PipelineConfig) -> str:
        return board_label(config)

    def begin(self, device: str) -> None:
        """Output of an earlier run must not let a test of this run pass."""
        with locks.holding(device):
            has_uart = device in ports or device in boards
            self._begin[device] = connected_uart(device).position if has_uart else 0

    def require_lock(self, device: str) -> None:
        find_device(device)
        with locks.holding(device):
            pass

    def reserve(self, config: PipelineConfig) -> Callable[[], None]:
        """Register a run with its instruments and return the function that releases them.

        The run itself is registered too, so that the same pipeline never runs twice in the same directory.
        """
        job, taken = object(), []

        def release() -> None:
            for name in taken:
                locks.release_job(name, job)

        try:
            board = config.device or NO_BOARD
            locks.acquire(run_name(config), "pipeline", board, JOB_LOCK_SECONDS, job, used_mcps(config))
            taken.append(run_name(config))
            for name in _other_devices(config):
                find_device(name)
                if not locks.held_by_agent(name):  # the agent that started the run keeps its own lock
                    locks.acquire(name, "pipeline", config.name, JOB_LOCK_SECONDS, job)
                    taken.append(name)
        except ToolError:
            release()
            raise
        return release

    def restart(self, device: str) -> None:
        """Start the firmware again that is already on a virtual board. A real board goes on as it is."""
        if find_device(device).target:
            with locks.holding(device):
                running_board(device).reset()

    def uart_log(self, device: str) -> str:
        """Return the output of the current run, or "" without a UART."""
        with locks.holding(device):
            if device not in ports and device not in boards:
                return ""
            return connected_uart(device).text(self._begin.get(device, 0))

    def progress(self, config: PipelineConfig, text: str) -> None:
        locks.progress(run_name(config), text)

    def flash(self, device: str, firmware: Path) -> tuple[str, str]:
        flash(device, firmware)
        self._begin[device] = 0  # the virtual board is new
        return "", f"{device} is running {firmware}."

    def test(self, device: str, firmware: Path | None, step: PipelineStep) -> tuple[str, str]:
        if step.power:
            return switch_power(device, step)
        if command := step.uart_command or step.ssh_command:
            if step.uart_command:
                code, output = run_uart_command(device, command, step.timeout_seconds)
            else:
                if not (host := find_device(device).ssh):
                    raise ToolError(f"{device} has no ssh in the configuration.")
                self.require_lock(device)
                code, output = run_ssh_command(host, command, step.timeout_seconds)
            if code == 127:
                raise NotAvailable(f"{command[0]} is not available on {device}.")
            if code:
                return f"Exit code {code}.", output
            found = step.expect in output
            return "" if found else f"{step.expect!r} is not in the output.", output
        if step.gdb:
            output, timed_out = debug(device, firmware, step.gdb, step.timeout_seconds)
            if timed_out:
                return f"GDB did not finish within {step.timeout_seconds:g} seconds.", output
            found = step.expect in output
            return "" if found else f"{step.expect!r} is not in the GDB output.", output
        if step.profile_seconds:
            functions = profile(device, step.profile_seconds)
            return "", "".join(f"{percent:5.1f}%  {function}\n" for percent, function in functions)
        with locks.holding(device):
            uart = connected_uart(device)
            since = uart.position if step.send else self._begin.get(device, 0)
            if step.send:
                uart.write(step.send.encode())
        uart.read_log(step.expect, step.timeout_seconds, since)
        log = uart.text(self._begin.get(device, 0))
        if uart.contains(step.expect, since):
            return "", log
        return f"{step.expect!r} did not appear on the UART within {step.timeout_seconds:g} seconds.", log

    def diagnose(self, device: str) -> tuple[str, str] | None:
        with locks.holding(device):
            if device not in boards:
                return None
            dump = boards[device].crash_dump()
        return (dump.summary, json.dumps(asdict(dump), indent=2)) if dump.crashed else None


pipeline_runs = PipelineRuns(PipelineActions())
