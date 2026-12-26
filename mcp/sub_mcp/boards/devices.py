"""Shared devices: locks, serial ports, virtual boards, and power. Used by the MCP server and by the commands.

A pipeline uses its board directly in its own process. A board that an agent has reserved with lock_device belongs to
a Target Board MCP, a process that the Main MCP starts for it. board_job() finds the right one. The Main MCP keeps
all other processes away from the devices.
"""

import json
import re
import shlex
import tempfile
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DeviceEntry, PipelineConfig, PipelineStep, load_config, load_result_dir
from main_mcp.locks import Holder, LockManager, main_client
from main_mcp.mcp_status import BUILD, DEBUG, NO_BOARD, PROFILING, device_mcp, is_board
from main_mcp.sub_mcp import ask
from pipeline_runner.pipeline import NotAvailable, PipelineRuns
from sub_mcp.boards.qemu import QemuTarget
from sub_mcp.boards.ssh import run_ssh_command
from sub_mcp.boards.uart import LOG_LIMIT, Uart, open_serial
from sub_mcp.debug.cortex_m import to_hex
from sub_mcp.debug import openocd
from sub_mcp.debug.gdb import run_gdb
from sub_mcp.equipment.capture_files import important_part, save_capture
from sub_mcp.equipment.digilent import Digilent, Trigger, describe
from sub_mcp.equipment.scpi import PowerSupply, Scpi

JOB_LOCK_SECONDS = 86400  # a job releases the device when it ends

# Running virtual boards, open serial ports, and opened Digilent devices, guarded by the device locks.
boards: dict[str, QemuTarget] = {}
ports: dict[str, Uart] = {}
scopes: dict[str, Digilent] = {}
_begin: dict[str, int] = {}  # where the UART output of the current run begins
_earlier: dict[str, str] = {}  # UART output of the current run from before the port was given to a test
_in_sub_mcp: set[str] = set()  # boards that a Target Board MCP works on for this process


def _stop_board(device: str) -> None:
    if board := boards.pop(device, None):
        board.stop()


def _close_port(device: str) -> None:
    if port := ports.pop(device, None):
        port.close()


def disconnect(device: str) -> None:
    _in_sub_mcp.discard(device)
    _begin.pop(device, None)
    _earlier.pop(device, None)
    _stop_board(device)
    _close_port(device)
    if scope := scopes.pop(device, None):
        scope.close()


locks = LockManager(on_release=disconnect)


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
            raise ToolError(f"{device} does not support this. It needs openocd in devices.toml, or target for a virtual board.")
        raise ToolError(f"{device} has no firmware. Call flash_firmware first.")
    return boards[device]


def lock_for(
    device: str, agent: str, purpose: str, timeout_seconds: int, job: object | None = None, sub_mcp: bool = False
) -> Holder:
    """Lock a device or extend its lock, and open its serial port. With sub_mcp, a Target Board MCP works on it."""
    entry = find_device(device)
    known = locks.held(device)  # then its connection stays where it is
    holder = locks.acquire(device, agent, purpose, timeout_seconds, job)
    if sub_mcp and not known and main_client().same_account():
        _in_sub_mcp.add(device)
    if entry.serial:
        try:
            board_job(device, "connect")
        except ToolError:
            locks.release(device)
            raise
    return holder


def board_job(device: str, action: str, **arguments: object) -> Any:
    """Do one of the BOARD_ACTIONS on a locked board, in this process or in its Target Board MCP."""
    if device not in _in_sub_mcp:
        return BOARD_ACTIONS[action](device, **arguments)
    with locks.holding(device):
        pass
    sub_mcp = {"board": device, "equipment": not is_board(find_device(device))}
    response = ask(sub_mcp, {"action": action, "arguments": arguments})
    if response is None:
        name = device_mcp(device, find_device(device))
        raise ToolError(f"The {name} ended during {action!r}. Check the state of the device.")
    if "error" in response:
        raise (NotAvailable if response.get("not_available") else ToolError)(response["error"])
    return response["result"]


def _connect(device: str) -> None:
    entry = find_device(device)
    with locks.holding(device):
        if device in ports and ports[device].closed:
            _close_port(device)  # it was unplugged
        if device not in ports:
            ports[device] = open_serial(entry.serial, entry.baudrate)


def _free_uart(device: str) -> None:
    """Close the serial port, so that a test can open it. The next action opens it again."""
    with locks.holding(device):
        if port := ports.get(device):
            _earlier[device] = (_earlier.get(device, "") + port.text(_begin.get(device, 0)))[-LOG_LIMIT:]
            _close_port(device)
            _begin[device] = 0  # the next port starts to count again


def _flash(device: str, firmware: str) -> None:
    entry = find_device(device)
    if entry.target is None and not entry.openocd:
        raise ToolError(f"{device} has neither target nor openocd in devices.toml, so it cannot be flashed.")
    with locks.holding(device):
        if entry.openocd:
            openocd.flash(entry.openocd, Path(firmware), lambda: _new_log(device))
            return
        _stop_board(device)
        _begin[device] = 0  # the virtual board is new
        boards[device] = QemuTarget(Path(firmware), entry.target)


def _new_log(device: str) -> None:
    """Forget what a real board has sent before its firmware starts again."""
    if port := ports.get(device):
        time.sleep(0.05)  # the last bytes are still on the way
        port.clear()
        _begin[device] = port.position


def _reset(device: str) -> None:
    probe = find_device(device).openocd
    with locks.holding(device):
        if probe:
            openocd.reset(probe, lambda: _new_log(device))
            return
        running_board(device).reset()


def _read_uart(device: str, wait_for: str | None = None, timeout_seconds: float = 0) -> dict:
    with locks.holding(device):
        uart = connected_uart(device)
    text, truncated = uart.read_log(wait_for, timeout_seconds)
    return {"text": text, "truncated": truncated, "running": not uart.closed}


def _write_uart(device: str, text: str) -> None:
    with locks.holding(device):
        connected_uart(device).write(text.encode())


def _parse_address(text: str) -> int:
    try:
        address = int(text, 16) if text.startswith("0x") else -1
    except ValueError:
        address = -1
    if not 0 <= address <= 0xFFFFFFFC or address % 4:
        raise ToolError(f"{text!r} is neither a core register nor a word-aligned address such as 0x40004004.")
    return address


def _read_register(device: str, name: str) -> str:
    probe = find_device(device).openocd
    with locks.holding(device):
        if probe:
            return openocd.read_register(probe, name, None if name in openocd.CORE else _parse_address(name))
        board = running_board(device)
        registers = board.read_registers()
        return to_hex(registers[name] if name in registers else board.read_word(_parse_address(name)))


def _crash_dump(device: str) -> dict:
    probe = find_device(device).openocd
    with locks.holding(device):
        if probe:
            return asdict(openocd.crash_dump(probe))
        return asdict(running_board(device).crash_dump())


def _debug(device: str, firmware: str, commands: list[str], timeout_seconds: float) -> tuple[str, bool]:
    """Run GDB commands and return their output and whether the time ran out."""
    entry = find_device(device)
    with locks.holding(device):
        if entry.gdb:
            return run_gdb(entry.gdb, Path(firmware), commands, timeout_seconds)
        if entry.openocd:
            with tempfile.TemporaryDirectory(prefix="openocd-") as folder:
                address = openocd.gdb_address(entry.openocd, f"{folder}/log")
                return run_gdb(address, Path(firmware), commands, timeout_seconds)
        board = running_board(device)
        result = run_gdb(board.gdb_address, Path(firmware), commands, timeout_seconds)
        if board.running:
            board.resume()
        return result


def _profile(device: str, seconds: float, firmware: str | None = None) -> list[tuple[float, str]]:
    """Return the share of time in percent of each function, on all processors of the board together."""
    probe = find_device(device).openocd
    if probe and not firmware:
        raise ToolError(f"Name the ELF file of the firmware that runs on {device}, for the names of its functions.")
    with locks.holding(device):
        if probe:
            samples = sum(openocd.profile(probe, Path(firmware), seconds).values(), Counter())
        else:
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


def _measure_supply(device: str, channel: int | None) -> tuple[float, float]:
    entry = find_device(device)
    with locks.holding(device), Scpi(entry.scpi, entry.baudrate) as connection:
        return PowerSupply(connection, channel).measure()


def _measure_voltage(device: str, channel: int | None = None) -> dict:
    entry = find_device(device)
    if entry.scpi:
        voltage, _ = _measure_supply(device, channel)
        return {"volts": voltage, "minimum": None, "maximum": None, "out_of_range": False}
    channel = channel or 1
    # 100 ms are full periods of 50 Hz and of 60 Hz, so that mains hum does not change the mean.
    rate, [values] = _capture(device, [channel], 80_000, 8000, 50)
    result = describe(channel, values, rate, 50)
    return {
        "volts": result.mean, "minimum": result.minimum, "maximum": result.maximum, "out_of_range": result.out_of_range
    }  # fmt: skip


def _measure_current(device: str, channel: int | None = None) -> float:
    if not find_device(device).scpi:
        raise ToolError(f"{device} cannot measure a current. Only instruments with scpi can.")
    return _measure_supply(device, channel)[1]


def _capture(device: str, channels: list[int], sample_rate: float, samples: int, range_volts: int,
             trigger: Trigger | None = None) -> tuple[float, list[list[float]]]:  # fmt: skip
    entry = find_device(device)
    if not entry.digilent:
        raise ToolError(f"{device} is not an instrument that this tool can use. See digilent in pytest.test_equipments.digilent.toml.")
    with locks.holding(device):
        if device in scopes and scopes[device].failed:
            scopes.pop(device).close()
        if device not in scopes:
            scopes[device] = Digilent(entry.digilent)  # stays open until the device is released
        return scopes[device].capture(channels, sample_rate, samples, range_volts, trigger)


def _capture_waveform(device: str, channels: list[int], sample_rate: float, samples: int, range_volts: int,
                      trigger: dict | None = None) -> dict:  # fmt: skip
    rate, columns = _capture(device, channels, sample_rate, samples, range_volts, trigger and Trigger(**trigger))
    described = [describe(channel, values, rate, range_volts) for channel, values in zip(channels, columns)]
    files: dict[str, str] = {}
    if results := load_result_dir():
        now = datetime.now()
        part = important_part(columns, [entry.frequency_hz for entry in described], rate, 0.01 * range_volts)
        base = results / "captures" / f"{now:%Y%m%d-%H%M%S-%f}-{device}"
        try:
            files = save_capture(base, f"{device}, {now:%Y-%m-%d %H:%M:%S}", channels, rate, columns, part)
        except OSError as exc:
            raise ToolError(f"Cannot write {base}: {exc.strerror}") from exc
    return {"file": files.get("csv"), "svg": files.get("svg"), "mat": files.get("mat"),
            "vcd": files.get("vcd"), "sample_rate": rate, "samples": samples,
            "channels": [asdict(entry) for entry in described]}  # fmt: skip


def _other_devices(config: PipelineConfig) -> list[str]:
    """Return the instruments that a pipeline uses besides its board."""
    steps = [*config.test, *config.check]
    names = [*config.uses, *(name for step in steps for name in step.uses)]
    if config.device and (config.script or any(step.power for step in steps)):  # a script can always use the power
        entry = find_device(config.device)
        if entry.power:
            names.append(entry.power.supply)
    names += [power.supply for name in config.uses if (power := find_device(name).power)]
    return [name for name in dict.fromkeys(names) if name != config.device]


def run_name(config: PipelineConfig) -> str:
    """Return the name of a run at the Main MCP. The slash keeps it apart from the devices."""
    return f"{config.kind}/{config.name} in {config.directory}"


def used_mcps(config: PipelineConfig) -> list[str]:
    """Return the Sub MCPs that belong to a pipeline."""
    steps = [*config.test, *config.check]
    names = []
    if config.build or "step build" in config.script or (not config.device and config.kind == "pipeline"):  # without a board, tests are unit tests or simulations
        names.append(BUILD)
    if "--profile" in config.script or any(step.profile_seconds for step in steps):
        names.append(PROFILING)
    if "--gdb" in config.script or any(step.gdb for step in steps):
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
    if config.device is None and (mode := config.variables.get("FIXTURE_MODE")):
        return " ".join([mode.upper(), *(config.uses if mode == "hil" else [])])
    if config.device is None:
        return " ".join(["HIL", *others]) if (others := _other_devices(config)) else NO_BOARD
    return f"{'MOCK' if find_device(config.device).target else 'HIL'} {config.device}"


def tested_hardware(config: PipelineConfig) -> tuple[str, str]:
    """Return the target board and the instruments of a run, for its report. A board counts too if it is only connected."""
    entries = load_config().devices
    names = [*([config.device] if config.device else []), *_other_devices(config)]
    boards = [f"{name} (virtual)" if entries[name].target else name for name in names if is_board(entries[name])]
    instruments = [name for name in names if not is_board(entries[name])]
    if not boards:
        boards = [f"{name}, connected to {used}" for used in instruments for name, entry in entries.items() if used in entry.equipments]
    imitated = config.variables.get("FIXTURE_MODE") == "mock"
    return ", ".join(boards) or ("imitated (mock)" if imitated else "none"), ", ".join(instruments) or ("imitated (mock)" if imitated else "none")


def _begin_run(device: str) -> None:
    """Output of an earlier run must not let a test of this run pass."""
    with locks.holding(device):
        _earlier.pop(device, None)
        has_uart = device in ports or device in boards
        _begin[device] = connected_uart(device).position if has_uart else 0


def _uart_of_run(device: str) -> str:
    """Return the output of the current run, or "" without a UART."""
    with locks.holding(device):
        if device not in ports and device not in boards:
            return _earlier.get(device, "")
        return _earlier.get(device, "") + connected_uart(device).text(_begin.get(device, 0))


def _test(device: str, firmware: str | None, step: dict) -> tuple[str, str]:
    """Run one test step. Return why it failed, or "", and its log."""
    step = PipelineStep(**step)
    if step.power:
        return switch_power(device, step)
    if command := step.uart_command or step.ssh_command:
        if step.uart_command:
            code, output = run_uart_command(device, command, step.timeout_seconds)
        else:
            if not (host := find_device(device).ssh):
                raise ToolError(f"{device} has no ssh in the configuration.")
            with locks.holding(device):
                pass
            code, output = run_ssh_command(host, command, step.timeout_seconds)
        if code == 127:
            raise NotAvailable(f"{command[0]} is not available on {device}.")
        if code:
            return f"Exit code {code}.", output
        found = step.expect in output
        return "" if found else f"{step.expect!r} is not in the output.", output
    if step.gdb:
        output, timed_out = _debug(device, firmware, step.gdb, step.timeout_seconds)
        if timed_out:
            return f"GDB did not finish within {step.timeout_seconds:g} seconds.", output
        found = step.expect in output
        return "" if found else f"{step.expect!r} is not in the GDB output.", output
    if step.profile_seconds:
        functions = _profile(device, step.profile_seconds, firmware)
        return "", "".join(f"{percent:5.1f}%  {function}\n" for percent, function in functions)
    with locks.holding(device):
        uart = connected_uart(device)
        since = uart.position if step.send else _begin.get(device, 0)
        if step.send:
            uart.write(step.send.encode())
    uart.read_log(step.expect, step.timeout_seconds, since)
    log = uart.text(_begin.get(device, 0))
    if uart.contains(step.expect, since):
        return "", log
    return f"{step.expect!r} did not appear on the UART within {step.timeout_seconds:g} seconds.", log


def _diagnose(device: str) -> tuple[str, str] | None:
    probe = find_device(device).openocd
    with locks.holding(device):
        if probe:
            try:
                dump = openocd.crash_dump(probe)
            except ToolError:
                return None  # not a Cortex-M, or not reachable; the step that failed has the reason
            return (dump.summary, json.dumps(asdict(dump), indent=2)) if dump.crashed else None
        if device not in boards:
            return None
        try:
            dump = boards[device].crash_dump()
        except ToolError:
            return None  # an ESP32: its report is in the UART log
    return (dump.summary, json.dumps(asdict(dump), indent=2)) if dump.crashed else None


BOARD_ACTIONS: dict[str, Callable] = {
    "connect": _connect,
    "free_uart": _free_uart,
    "flash": _flash,
    "reset": _reset,
    "read_uart": _read_uart,
    "write_uart": _write_uart,
    "read_register": _read_register,
    "crash_dump": _crash_dump,
    "gdb": _debug,
    "profile": _profile,
    "measure_voltage": _measure_voltage,
    "measure_current": _measure_current,
    "capture_waveform": _capture_waveform,
    "begin_run": _begin_run,
    "uart_of_run": _uart_of_run,
    "test": _test,
    "diagnose": _diagnose,
}


class PipelineActions:
    """What pipelines do with devices."""

    def label(self, config: PipelineConfig) -> str:
        return board_label(config)

    def begin(self, device: str) -> None:
        board_job(device, "begin_run")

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
            locks.acquire(run_name(config), config.kind, board, JOB_LOCK_SECONDS, job, used_mcps(config))
            taken.append(run_name(config))
            for name in _other_devices(config):
                find_device(name)
                if not locks.held_by_agent(name):  # the agent that started the run keeps its own lock
                    locks.acquire(name, config.kind, config.variables.get("TEST_ID", config.name) if config.kind == "test" else config.name, JOB_LOCK_SECONDS, job)
                    taken.append(name)
        except ToolError:
            release()
            raise
        return release

    def restart(self, device: str) -> None:
        """Start the firmware again that is already on a virtual board. A real board goes on as it is."""
        if find_device(device).target:
            board_job(device, "reset")

    @contextmanager
    def uart_for_tests(self, device: str) -> Iterator[None]:
        """Leave the USB-UART of a real board to the tests of one step."""
        if not find_device(device).serial:
            yield
            return
        board_job(device, "free_uart")
        try:
            yield
        finally:
            board_job(device, "connect")

    def uart_log(self, device: str) -> str:
        return board_job(device, "uart_of_run")

    def progress(self, config: PipelineConfig, text: str) -> None:
        locks.progress(run_name(config), text)

    def flash(self, device: str, firmware: Path) -> tuple[str, str]:
        board_job(device, "flash", firmware=str(firmware))
        return "", f"{device} is running {firmware}."

    def test(self, device: str, firmware: Path | None, step: PipelineStep) -> tuple[str, str]:
        failure, log = board_job(device, "test", firmware=firmware and str(firmware), step=asdict(step))
        return failure, log

    def diagnose(self, device: str) -> tuple[str, str] | None:
        return board_job(device, "diagnose")

    def finished(self, job: dict) -> None:
        """Tell the Main MCP the result of a job, so that every agent can ask for it. Repeated runs update it."""
        main_client().request("report", job=job)


pipeline_runs = PipelineRuns(PipelineActions())
