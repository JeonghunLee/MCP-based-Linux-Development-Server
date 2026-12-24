"""MCP server entry point.

The STDIO transport uses stdout for protocol messages, so never print to stdout.
"""

import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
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
from linux_dev_mcp.local_llm import JobList, LocalLlmResult, check_output_file, list_models, read_system_file, read_text_file, run_task
from linux_dev_mcp.locks import DeviceBusy, Holder, LockManager
from linux_dev_mcp.pipeline import PipelineReport, PipelineRuns
from linux_dev_mcp.profiler import ProcessMemory, ProfileEntry, largest_processes, profile_process
from linux_dev_mcp.qemu import QemuTarget
from linux_dev_mcp.system import SystemInfo, read_system_info
from linux_dev_mcp.uart import Uart, open_serial
from linux_dev_mcp.work import GitWork, WorkResult, finish_work
from linux_dev_mcp.work_queue import JobRecord, Priority, Queue, Ticket, format_report

INSTRUCTIONS = """\
You give commands and analyze. The local LLM does the easy work, in parallel with you.
Use delegate_work to run builds, deployment, and tests, to collect and summarize the logs, and to commit and push. \
With repeat it measures how likely a failure is. It locks the device itself and waits until it is free. \
Use collect_logs to read UART logs, /proc, and /sys. Then analyze only what the errors and warnings point to.
Use ask_local_llm for other easy tasks: summaries, extraction, comments, documentation drafts, simple code and tests. \
Use output_file for files, so that you only review them. linux-dev-mcp-pr writes pull requests.
All agents share the queue of the local LLM. If it is busy, do the task yourself instead of waiting.
Pass on reports of the local LLM as they are. Keep every decision about hardware for yourself.
Call lock_device only to work on a device yourself, for example to debug it.\
"""

JOB_LOCK_SECONDS = 86400  # a job releases the device when it ends
DEVICE_WAIT_SECONDS = 3600  # how long a job waits for a device that is in use

mcp = MCPServer("linux-dev-mcp", version="0.6.0", instructions=INSTRUCTIONS)
# Running virtual boards and open serial ports, guarded by the device locks.
boards: dict[str, QemuTarget] = {}
ports: dict[str, Uart] = {}
llm_jobs: JobList[LocalLlmResult] = JobList()
work_jobs: JobList[WorkResult] = JobList()
tickets: dict[tuple[str, int], Ticket] = {}  # by kind and number of the job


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


def _agent(ctx: Context) -> str:
    client = ctx.session.client_params
    return client.client_info.name if client else "unknown"


def lock_for(device: str, agent: str, purpose: str, timeout_seconds: int, job: object | None = None) -> Holder:
    """Lock a device or extend its lock, and open its serial port."""
    entry, lock_path = _find_device(device)
    holder = locks.acquire(device, lock_path, agent, purpose, timeout_seconds, job)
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


@contextmanager
def _device_for(ticket: Ticket, device: str | None) -> Iterator[None]:
    """Lock a device for a background job and wait until it is free. An agent that holds the lock keeps it."""
    if device is None or locks.held_by_agent(device):
        yield
        return
    record, deadline, waiting = ticket.record, time.monotonic() + DEVICE_WAIT_SECONDS, False
    while True:
        try:
            lock_for(device, f"local LLM for {record.who}", record.what[:200], JOB_LOCK_SECONDS, ticket)
            break
        except DeviceBusy as exc:
            if time.monotonic() > deadline:
                raise
            if not waiting:
                ticket.add("Device", f"Waiting: {exc}")
                waiting = True
        time.sleep(0.5)
    ticket.add("Device", f"{device} is locked for this job.")
    try:
        yield
    finally:
        locks.release_job(device, ticket)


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
    """Lock a shared device for exclusive use before you touch it yourself. A serial port is opened and logged.

    Not needed for delegate_work and collect_logs, which lock the device themselves. Lock it before them only
    to keep the device in its state afterwards, for example to debug a failure.

    Fails at once if the device is in use. Call again while holding the lock to extend it.
    The lock is released by unlock_device, at the timeout, or when this connection closes.
    While holding it, do not wrap commands for the same device in flock: they would block.
    """
    return lock_for(device, _agent(ctx), purpose, timeout_seconds)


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
    waiting_jobs: int
    accepts_jobs: bool  # False: the queue is long, so do the work yourself


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_local_llm() -> LocalLlm:
    """Show the local LLM (Ollama) that ask_local_llm uses and which models are installed."""
    config = load_local_llm_config()
    waiting = Queue().waiting()
    return LocalLlm(config.url, config.model, list_models(config), waiting, waiting < config.queue_limit)


@dataclass
class LocalLlmJob:
    job_id: int
    finished: bool
    record: JobRecord  # who asked, when, what, and the results
    result: LocalLlmResult | None  # None until the job has finished


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def ask_local_llm(
    task: Annotated[
        str, Field(min_length=1, max_length=2000, description="One specific instruction, including the output format")
    ],
    ctx: Context,
    files: Annotated[
        list[str], Field(max_length=20, description="Absolute paths of text files on the Linux development server")
    ] = [],
    text: Annotated[str, Field(max_length=200_000, description="Input that is not in a file")] = "",
    output_file: Annotated[
        str | None,
        Field(description="Write the answer to this absolute path, replacing the file. Only in the configured output_dir"),
    ] = None,
    model: Annotated[str | None, Field(description="An installed model to use instead of the configured one")] = None,
    priority: Annotated[Priority, Field(description="Used if the queue is configured as a priority queue")] = "normal",
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for a quick answer")] = 0,
) -> LocalLlmJob:
    """Give an easy task to the local LLM: summarize, extract, classify, or draft comments, simple code, and tests.

    The job runs in the background. Continue with other work and collect the answers with get_local_llm_result.
    All agents share one queue. If it is long, this call fails at once: then do the task yourself. Jobs end when this connection closes.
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
    ticket = Ticket(config, _agent(ctx), task, priority)

    def run() -> LocalLlmResult:
        result = run_task(ticket, config, model or config.model, task, inputs, output)
        _add_answers(ticket, result)
        return result

    job_id = _start("llm", llm_jobs, ticket, run)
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
    return LocalLlmJob(job_id, result is not None, tickets["llm", job_id].record, result)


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
    device: str | None  # lock it before run_pipeline; delegate_work locks it itself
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


def _add_answers(ticket: Ticket, result: LocalLlmResult) -> None:
    if result.written_file:
        ticket.add("File", result.written_file)
    for answer in result.answers:
        ticket.add(f"Answer about {answer.source}", answer.answer)
    if result.unprocessed:
        ticket.add("Not processed in time", "\n".join(result.unprocessed))


def _start(kind: str, jobs: JobList, ticket: Ticket, function: Callable) -> int:
    """Run a job in the background and close its record."""

    def run():
        try:
            result = function()
        except Exception as exc:
            ticket.finish(str(exc) or type(exc).__name__)
            raise
        ticket.finish()
        return result

    try:
        job_id = jobs.start(run)
    except ToolError as exc:
        ticket.finish(str(exc))
        raise
    tickets[kind, job_id] = ticket
    return job_id


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_local_llm_jobs(limit: Annotated[int, Field(ge=1, le=100)] = 20) -> list[JobRecord]:
    """List the jobs of the local LLM from all agents: who asked, when, what, and the results.

    Open jobs come first, then the latest finished ones.
    """
    return Queue().records(limit)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_local_llm_report(id: Annotated[str, Field(description="The id in the record of the job")]) -> str:
    """Get the report of a local LLM job: the agent, the request, and every result with its time.

    Pass it on as it is, without rewording it.
    """
    return format_report(Queue().find(id))


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def collect_logs(
    request: Annotated[
        str, Field(min_length=1, max_length=2000, description="What to check, such as: find errors in the boot log")
    ],
    ctx: Context,
    uart_device: Annotated[
        str | None, Field(description="Read the UART log of this device. Without your lock, it listens for uart_seconds")
    ] = None,
    uart_seconds: Annotated[
        float, Field(ge=1, le=600, description="How long to listen to a serial port that you have not locked")
    ] = 10,
    files: Annotated[
        list[str], Field(max_length=20, description="Absolute paths, such as /proc/meminfo, /sys/class/thermal/..., or a log")
    ] = [],
    analyze: Annotated[bool, Field(description="Also let the local LLM answer the request from what was read")] = True,
    priority: Annotated[Priority, Field(description="Used if the queue is configured as a priority queue")] = "normal",
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for a quick answer")] = 0,
) -> LocalLlmJob:
    """Let the local LLM collect the UART log and files from /proc, /sys, or logs, and check them for the request.

    Every source becomes its own result with its time, unchanged. Runs in the background: call get_local_llm_result
    later, and get_local_llm_report for the full report. If the queue is long, this call fails at once.
    """
    if not uart_device and not files:
        raise ToolError("Name a uart_device or files to read.")
    config = load_local_llm_config()
    if uart_device:
        entry, _ = _find_device(uart_device)
        if locks.held(uart_device) or not entry.serial:  # a virtual board runs only while it is locked
            _connected_uart(uart_device)
    ticket = Ticket(config, _agent(ctx), request, priority, waits=analyze)

    def run() -> LocalLlmResult:
        inputs = []
        if uart_device:
            if locks.held(uart_device):
                with locks.holding(uart_device):
                    uart = _connected_uart(uart_device)
                log = uart.read_log(None, 0)[0]
            else:
                with _device_for(ticket, uart_device):
                    time.sleep(uart_seconds)
                    log = _connected_uart(uart_device).read_log(None, 0)[0]
            inputs.append((f"UART log of {uart_device}", log))
            ticket.add(*inputs[-1])
        for name in files:
            try:
                inputs.append((name, read_system_file(name)))
                ticket.add(*inputs[-1])
            except ToolError as exc:  # report it and read the others
                ticket.add(name, f"Not read: {exc}")
        if not analyze or not inputs:
            return LocalLlmResult(config.model, None, [], [])
        result = run_task(ticket, config, config.model, request, inputs)
        _add_answers(ticket, result)
        return result

    return _llm_job(_start("llm", llm_jobs, ticket, run), wait_seconds)


@dataclass
class DelegatedWork:
    job_id: int
    finished: bool
    record: JobRecord  # who asked, when, what, and the results
    result: WorkResult | None  # None until the work is finished


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def delegate_work(
    pipeline: str,
    ctx: Context,
    worktree: Annotated[
        str | None, Field(description="Directory name of the Git worktree, if the pipeline directory has {worktree}")
    ] = None,
    repeat: Annotated[
        int, Field(ge=1, le=1000, description="Repeat the pipeline to measure how likely it fails")
    ] = 1,
    commit: Annotated[bool, Field(description="Commit the current changes of the worktree if every run passes")] = False,
    push: Annotated[bool, Field(description="Also push the branch. Needs commit")] = False,
    priority: Annotated[Priority, Field(description="For the summary and the commit message, in a priority queue")] = "normal",
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the result")] = 0,
) -> DelegatedWork:
    """Hand the routine work to the local LLM: run a pipeline, collect and summarize its logs, commit, and push.

    Use repeat to find failures that happen only sometimes: the result has the failure rate and its likely range.
    Runs in the background. Collect the result with get_delegated_work and do only the analysis yourself.
    It locks the device of the pipeline itself, waits while another agent uses it, and releases it after the runs.
    On a real board, get the approval of the user first. Set commit and push only if the user asked for it.
    Never commits on main, and never commits if a step failed. The local LLM writes the commit message.
    """
    if push and not commit:
        raise ToolError("push needs commit.")
    pipelines = load_pipelines()
    if pipeline not in pipelines:
        raise ToolError(f"Unknown pipeline {pipeline!r}. Use get_pipelines to list the pipelines.")
    config = select_worktree(pipelines[pipeline], worktree)
    llm = load_local_llm_config()
    changes = GitWork(config.directory) if commit else None
    if config.device:
        _find_device(config.device)

    def run() -> PipelineReport:
        run_id = pipeline_runs.start(config, load_artifacts_dir())
        while not (report := pipeline_runs.report(run_id, 60)).finished:
            pass
        return report

    times = f" {repeat} times" if repeat > 1 else ""
    what = f"Run pipeline {pipeline}{times} in {config.directory}{', commit' * commit}{', push' * push}"
    ticket = Ticket(llm, _agent(ctx), what, priority, waits=False)
    device = _device_for(ticket, config.device)
    job_id = _start("work", work_jobs, ticket, lambda: finish_work(ticket, device, run, repeat, llm, changes, push))
    return _work(job_id, wait_seconds)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_delegated_work(
    job_id: int,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the work to finish")] = 0,
) -> DelegatedWork:
    """Get the result of delegate_work: the pipeline report, a summary of the problems, and the commit.

    Analyze from the errors and warnings in the report. The summary is unverified.
    """
    return _work(job_id, wait_seconds)


def _work(job_id: int, wait_seconds: float) -> DelegatedWork:
    result = work_jobs.result(job_id, wait_seconds)
    return DelegatedWork(job_id, result is not None, tickets["work", job_id].record, result)


def main() -> None:
    mcp.run("stdio")
