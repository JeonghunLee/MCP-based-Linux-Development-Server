"""MCP server entry point.

The STDIO transport uses stdout for protocol messages, so never print to stdout.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from linux_dev_mcp.config import (
    DeviceEntry,
    PipelineStep,
    load_artifacts_dir,
    load_config,
    load_local_llm_config,
    load_pipelines,
    select_worktree,
)
from linux_dev_mcp.cortex_m import CrashDump, to_hex
from linux_dev_mcp.gdb import run_gdb as run_gdb_commands
from linux_dev_mcp.local_llm import JobList, LocalLlmResult, check_output_file, list_models, read_text_file
from linux_dev_mcp.locks import Holder, LockManager
from linux_dev_mcp.pipeline import PipelineReport, PipelineRuns
from linux_dev_mcp.profiler import ProcessMemory, ProfileEntry, largest_processes, profile_process
from linux_dev_mcp.qemu import QemuTarget
from linux_dev_mcp.system import SystemInfo, read_system_info
from linux_dev_mcp.uart import Uart, open_serial

INSTRUCTIONS = """\
Give every easy task to the local LLM with ask_local_llm: summaries, extraction, classification, \
comments, documentation drafts, simple code and tests. Use output_file for files, so that you only review them. \
Keep planning, difficult work, review, and every decision about hardware for yourself.
Run builds, deployment, and tests with run_pipeline, and analyze only what its errors and warnings point to.
Both run in the background: do other work meanwhile.\
"""

mcp = MCPServer("linux-dev-mcp", version="0.4.0", instructions=INSTRUCTIONS)
# Running virtual boards and open serial ports, guarded by the device locks.
boards: dict[str, QemuTarget] = {}
ports: dict[str, Uart] = {}
llm_jobs = JobList()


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


@dataclass
class Device:
    name: str
    description: str
    target: str | None  # None means that it cannot be flashed or reset
    uart: bool
    gdb: bool
    locked: bool
    holder: Holder | None  # None while locked means a process outside the MCP server


@dataclass
class UartLog:
    text: str
    truncated: bool  # the start of the log was dropped
    running: bool  # False when the board has stopped or the serial port is gone


def _find_device(device: str) -> tuple[DeviceEntry, Path]:
    config = load_config()
    if device not in config.devices:
        raise ToolError(f"Unknown device {device!r}. Use get_devices to list the devices.")
    return config.devices[device], config.lock_dir / f"{device}.lock"


def _connected_uart(device: str) -> Uart:
    return ports[device] if device in ports else _running_board(device).uart


def _running_board(device: str) -> QemuTarget:
    if device not in boards:
        entry, _ = _find_device(device)
        if entry.target is None:
            raise ToolError(f"{device} does not support this. Only virtual boards do.")
        raise ToolError(f"{device} has no firmware. Call flash_firmware first.")
    return boards[device]


def lock_for(device: str, agent: str, purpose: str, timeout_seconds: int) -> Holder:
    """Lock a device or extend its lock, and open its serial port."""
    entry, lock_path = _find_device(device)
    holder = locks.acquire(device, lock_path, agent, purpose, timeout_seconds)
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
        devices.append(
            Device(
                name=name,
                description=entry.description,
                target=entry.target,
                uart=bool(entry.target or entry.serial),
                gdb=bool(entry.target or entry.gdb),
                locked=locked,
                holder=holder,
            )
        )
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
    """Lock a shared device for exclusive use before touching it. A serial port is opened and logged.

    Fails at once if the device is in use. Call again while holding the lock to extend it.
    The lock is released by unlock_device, at the timeout, or when this connection closes.
    While holding it, do not wrap commands for the same device in flock: they would block.
    """
    client = ctx.session.client_params
    agent = client.client_info.name if client else "unknown"
    return lock_for(device, agent, purpose, timeout_seconds)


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
    """Read the last 32 KiB of UART output since the last flash or reset, or since a serial port was locked.

    Requires lock_device.
    If wait_for does not appear in time, the log so far is returned without an error.
    """
    with locks.holding(device):
        uart = _connected_uart(device)
    text, truncated = uart.read_log(wait_for, timeout_seconds)
    return UartLog(text, truncated, running=not uart.closed)


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def write_uart(
    device: str,
    text: Annotated[str, Field(min_length=1, max_length=4096, description="Sent as is; end a command with \\n or \\r")],
) -> str:
    """Send text to a device over its UART. Requires lock_device. Read the reply with read_uart_log."""
    data = text.encode()
    with locks.holding(device):
        _connected_uart(device).write(data)
    return f"Sent {len(data)} bytes to {device}."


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


@dataclass
class GdbResult:
    output: str
    timed_out: bool  # the target was interrupted when the time ran out


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def run_gdb(
    device: str,
    firmware: Annotated[str, Field(description="Absolute path of the ELF file that is running, for its symbols")],
    commands: Annotated[list[str], Field(min_length=1, max_length=50, description='Such as ["break main", "continue", "bt"]')],
    timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 10,
) -> GdbResult:
    """Attach GDB to a device, run commands in order, and detach. Requires lock_device.

    The device is paused while GDB is attached and runs again afterwards. Breakpoints are removed.
    Only commands that inspect or control the device are allowed.
    """
    entry, _ = _find_device(device)
    with locks.holding(device):
        if entry.gdb:
            return GdbResult(*run_gdb_commands(entry.gdb, Path(firmware), commands, timeout_seconds))
        board = _running_board(device)
        result = GdbResult(*run_gdb_commands(board.gdb_address, Path(firmware), commands, timeout_seconds))
        if board.running:
            board.resume()
        return result


@dataclass
class FunctionTime:
    percent: float
    function: str


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def profile_firmware(device: str, seconds: Annotated[float, Field(gt=0, le=30)] = 3) -> list[FunctionTime]:
    """Show in which functions firmware on a virtual board spends its time. Requires lock_device.

    Samples the running function. QEMU does not model cycle timing, so compare shares, not durations.
    """
    with locks.holding(device):
        samples = _running_board(device).profile(seconds)
    total = samples.total()
    return [FunctionTime(round(100 * count / total, 1), name) for name, count in samples.most_common()]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_cpu_profile(
    pid: Annotated[int, Field(ge=1)], seconds: Annotated[int, Field(ge=1, le=30)] = 5
) -> list[ProfileEntry]:
    """Show in which functions a Linux process on the development server spends its CPU time, using perf."""
    return profile_process(pid, seconds)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_memory_usage(limit: Annotated[int, Field(ge=1, le=100)] = 10) -> list[ProcessMemory]:
    """List the processes on the development server that use the most memory, with their PIDs."""
    return largest_processes(limit)


@dataclass
class LocalLlm:
    url: str
    model: str  # used unless a call names another one
    installed_models: list[str]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_local_llm() -> LocalLlm:
    """Show the local LLM (Ollama) that ask_local_llm uses and which models are installed."""
    config = load_local_llm_config()
    return LocalLlm(config.url, config.model, list_models(config))


@dataclass
class LocalLlmJob:
    job_id: int
    finished: bool
    result: LocalLlmResult | None  # None until the job has finished


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def ask_local_llm(
    task: Annotated[
        str, Field(min_length=1, max_length=2000, description="One specific instruction, including the output format")
    ],
    files: Annotated[
        list[str], Field(max_length=20, description="Absolute paths of text files on the Linux development server")
    ] = [],
    text: Annotated[str, Field(max_length=200_000, description="Input that is not in a file")] = "",
    output_file: Annotated[
        str | None,
        Field(description="Write the answer to this absolute path, replacing the file. Only in the configured output_dir"),
    ] = None,
    model: Annotated[str | None, Field(description="An installed model to use instead of the configured one")] = None,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for a quick answer")] = 0,
) -> LocalLlmJob:
    """Give an easy task to the local LLM: summarize, extract, classify, or draft comments, simple code, and tests.

    The job runs in the background. Continue with other work and collect the answers with get_local_llm_result.
    The configuration limits how many run at the same time. They end when this connection closes.
    Prefer files to text, so that you do not have to read the content yourself. Long input is split,
    and each part gets its own answer; combine them yourself.
    With output_file, the input must fit at once. Review the file, for example with git diff, before using it.
    The model is small and can be wrong. Treat answers as drafts and check important facts at the source.
    """
    config = load_local_llm_config()
    inputs = [(name, read_text_file(name)) for name in files]
    if text or not inputs:
        inputs.append(("text", text))
    output = check_output_file(config, output_file) if output_file else None
    job_id = llm_jobs.start(config, model or config.model, task, inputs, output)
    return _llm_job(job_id, wait_seconds)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_local_llm_result(
    job_id: int,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the job to finish")] = 0,
) -> LocalLlmJob:
    """Get the answers of a job started with ask_local_llm. Wait only when there is no other work left."""
    return _llm_job(job_id, wait_seconds)


def _llm_job(job_id: int, wait_seconds: float) -> LocalLlmJob:
    result = llm_jobs.result(job_id, wait_seconds)
    return LocalLlmJob(job_id, result is not None, result)


class _PipelineActions:
    """Let pipelines use devices the same way as the tools above."""

    def require_lock(self, device: str) -> None:
        _find_device(device)
        with locks.holding(device):
            pass

    def flash(self, device: str, firmware: Path) -> tuple[str, str]:
        return "", flash_firmware(device, str(firmware))

    def test(self, device: str, firmware: Path | None, step: PipelineStep) -> tuple[str, str]:
        if step.gdb:
            result = run_gdb(device, str(firmware), step.gdb, step.timeout_seconds)
            if result.timed_out:
                return f"GDB did not finish within {step.timeout_seconds:g} seconds.", result.output
            found = step.expect in result.output
            return "" if found else f"{step.expect!r} is not in the GDB output.", result.output
        if step.profile_seconds:
            functions = profile_firmware(device, step.profile_seconds)
            return "", "".join(f"{entry.percent:5.1f}%  {entry.function}\n" for entry in functions)
        with locks.holding(device):
            uart = _connected_uart(device)
            since = uart.position if step.send else 0
            if step.send:
                uart.write(step.send.encode())
        log, _ = uart.read_log(step.expect, step.timeout_seconds, since)
        if uart.contains(step.expect, since):
            return "", log
        return f"{step.expect!r} did not appear on the UART within {step.timeout_seconds:g} seconds.", log

    def diagnose(self, device: str) -> tuple[str, str] | None:
        with locks.holding(device):
            if device not in boards:
                return None
            dump = boards[device].crash_dump()
        return (dump.summary, json.dumps(asdict(dump), indent=2)) if dump.crashed else None


pipeline_runs = PipelineRuns(_PipelineActions())


@dataclass
class Pipeline:
    name: str
    directory: str  # if it contains {worktree}, run_pipeline needs the worktree
    device: str | None  # lock it before run_pipeline
    build: list[str]
    deploy: list[str]
    flash: str | None
    test: list[str]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_pipelines() -> list[Pipeline]:
    """List the configured pipelines and the steps of their build, deploy, and test stages."""
    return [
        Pipeline(
            name=name,
            directory=str(config.directory),
            device=config.device,
            build=[step.name for step in config.build],
            deploy=[step.name for step in config.deploy],
            flash=config.firmware,
            test=[step.name for step in config.test],
        )
        for name, config in load_pipelines().items()
    ]


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def run_pipeline(
    pipeline: str,
    worktree: Annotated[
        str | None, Field(description="Directory name of your Git worktree, if the pipeline directory has {worktree}")
    ] = None,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the result")] = 0,
) -> PipelineReport:
    """Build (CI), then deploy and flash (CD), then test (CT) in the background. Steps of a stage run in parallel.

    If the pipeline uses a device, call lock_device first, with a timeout that covers the whole run.
    Continue with other work, or run pipelines for other devices, and call get_pipeline_result later.
    """
    pipelines = load_pipelines()
    if pipeline not in pipelines:
        raise ToolError(f"Unknown pipeline {pipeline!r}. Use get_pipelines to list the pipelines.")
    config = select_worktree(pipelines[pipeline], worktree)
    return pipeline_runs.report(pipeline_runs.start(config, load_artifacts_dir()), wait_seconds)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_pipeline_result(
    run_id: int,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the run to finish")] = 0,
) -> PipelineReport:
    """Get the state of a pipeline run, with the errors and warnings found in the log of each step.

    Start the analysis from failed steps and errors, then warnings. Look at the code and at other tools
    only where these point. Hand a long log to ask_local_llm by its path.
    """
    return pipeline_runs.report(run_id, wait_seconds)


def main() -> None:
    mcp.run("stdio")
