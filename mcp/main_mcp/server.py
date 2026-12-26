"""MCP server entry point.

The STDIO transport uses stdout for protocol messages, so never print to stdout.
"""

import sys
import time
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from main_mcp.config import (
    load_test_groups,
    load_tests,
    tests_folder,
    load_config,
    load_local_llm_config,
    load_pipeline,
    load_pipelines,
    load_result_dir,
    select_worktree,
)
from main_mcp.locks import Holder, main_client, when_free
from main_mcp.mcp_status import McpStatus, read_mcp_status, run_time
from main_mcp.process_name import show_mcp
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.reports import send_reports
from pipeline_runner.results import TimeEstimate
from sub_mcp.boards.devices import (
    JOB_LOCK_SECONDS,
    board_job,
    connected_uart,
    find_device,
    lock_for,
    locks,
    pipeline_runs,
)
from sub_mcp.boards.board_test import TestJobs, TestResult
from sub_mcp.boards.known_tests import read_tests
from sub_mcp.build.build_mcp import build, build_config
from sub_mcp.build.build_state import SameBuild
from sub_mcp.debug.cortex_m import CrashDump
from sub_mcp.equipment.digilent import ChannelResult
from sub_mcp.equipment.usb import UsbAdapter, read_adapters
from sub_mcp.local_llm.local_llm import (
    JobList,
    LocalLlmResult,
    check_output_file,
    list_models,
    read_system_file,
    read_text_file,
    run_task,
)
from sub_mcp.local_llm.work import GitWork, WorkResult, finish_work
from sub_mcp.local_llm.work_queue import JobRecord, Priority, Queue, Ticket, format_report, waiting_requests
from sub_mcp.profiling.profiler import ProcessMemory, ProfileEntry
from sub_mcp.profiling.profiling_mcp import profiling_job
from sub_mcp.profiling.system import SystemInfo, read_system_info

INSTRUCTIONS = """\
You give commands and analyze. The local LLM does the easy work, in parallel with you.
Use delegate_work to run builds, deployment, and tests, to collect and summarize the logs, and to commit and push. \
With repeat it measures how likely a failure is. It locks the device itself and waits until it is free. \
Use collect_logs to read UART logs, /proc, and /sys. Then analyze only what the errors and warnings point to.
Use ask_local_llm for other easy tasks: summaries, extraction, comments, documentation drafts, simple code and tests. \
Use output_file for files, so that you only review them. lnxdev-mcp-pr writes pull requests.
All agents share the queue of the local LLM. If it is busy, do the task yourself instead of waiting.
Pass on reports of the local LLM as they are. Keep every decision about hardware for yourself.
Call lock_device only to work on a device yourself, for example to debug it.\
"""

DEVICE_WAIT_SECONDS = 3600  # how long a job waits for a device that is in use

mcp = MCPServer("lnxdev-mcp", version="0.6.0", instructions=INSTRUCTIONS)
llm_jobs: JobList[LocalLlmResult] = JobList()
work_jobs: JobList[WorkResult] = JobList()
build_jobs: JobList[PipelineReport] = JobList()
tickets: dict[tuple[str, int], Ticket] = {}  # by kind and number of the job


@dataclass
class Device:
    name: str
    description: str
    target: str | None  # None means that it cannot be flashed or reset
    uart: bool
    gdb: bool
    locked: bool
    holder: Holder | None
    board: str  # the product that an instrument is built into or connected to
    input_only_pins: dict[str, str]  # never use these pins as outputs, and why
    channels: dict[str, list[str]]  # of an FTDI chip, and what each one can do
    equipments: list[str]  # instruments that this board is connected through; they are locked with it


@dataclass
class UartLog:
    text: str
    truncated: bool  # the start of the log was dropped
    running: bool  # False when the board has stopped or the serial port is gone


def _agent(ctx: Context) -> str:
    client = ctx.session.client_params
    return client.client_info.name if client else "unknown"


@contextmanager
def _device_for(ticket: Ticket, device: str | None) -> Iterator[None]:
    """Lock a device for a background job and wait until it is free. An agent that holds the lock keeps it."""
    if device is None or locks.held_by_agent(device):
        yield
        return
    record = ticket.record
    when_free(
        lambda: lock_for(device, f"local LLM for {record.who}", record.what[:200], JOB_LOCK_SECONDS, ticket),
        DEVICE_WAIT_SECONDS,
        lambda text: ticket.add("Device", text),
    )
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
    claims = {name: claim for claim in main_client().status() for name in claim.hardware()}
    devices = []
    for name, entry in config.devices.items():
        claim = claims.get(name)
        devices.append(
            Device(
                name=name,
                description=entry.description,
                target=entry.target or ("openocd" if entry.openocd else None),
                uart=bool(entry.target or entry.serial),
                gdb=bool(entry.target or entry.gdb or entry.openocd),
                locked=claim is not None,
                holder=claim and Holder(claim.agent, claim.purpose, claim.since, claim.expires_at),
                board=entry.board,
                input_only_pins=entry.input_only_pins
                | {f"{other} {pin}": why for other in entry.equipments for pin, why in config.devices[other].input_only_pins.items()},
                channels=entry.channels,
                equipments=entry.equipments,
            )
        )
    return devices


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_usb_adapters() -> list[UsbAdapter]:
    """List the FTDI chips, Digilent devices, and UART adapters on the USB of the server, with id and serial number.

    Use it to fill in devices.toml. It opens nothing, so it needs no lock and disturbs nobody.
    """
    return read_adapters()


@dataclass
class JobStatus:
    resource: str  # a device, or a pipeline with its directory
    agent: str
    purpose: str
    progress: str  # the run and step of a pipeline
    since: str
    running_seconds: int
    left_seconds: int | None  # of this run; None for devices and with fewer than 5 passed runs
    all_left_seconds: int | None  # of all runs of a repeated test, without the pauses
    estimate: TimeEstimate | None  # when this run ends


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_job_status() -> list[JobStatus]:
    """Show what is running now for all agents: pipelines with their current step, devices in use, how long already, and how long it still takes."""
    jobs = []
    for claim in main_client().status():
        time = run_time(claim)
        jobs.append(
            JobStatus(
                claim.resource, claim.agent, claim.purpose, claim.progress, claim.since,
                time.running_seconds, time.left_seconds, time.all_left_seconds, time.estimate,
            )
        )  # fmt: skip
    return jobs


@dataclass
class JobResult:
    job_id: str
    pipeline: str
    board: str  # with MOCK or HIL
    directory: str
    runs: int
    failed_runs: int
    ended: str  # the last run that has finished; get_job_status shows whether more follow
    folder: str  # report.md, report.json, and the logs on the development server


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_job_results() -> list[JobResult]:
    """Show the latest results of all pipelines, also those that another agent, a terminal, or cron has started."""
    return [JobResult(**job) for job in main_client().request("results")["jobs"]]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_mcp_status() -> list[McpStatus]:
    """Show which areas are free: build, profiling, debug, the local LLM, and each board and instrument.

    "pipeline" means that a pipeline run uses it, "busy" that someone holds the device or that the area or the local LLM has single jobs, "idle" that nothing is
    registered, and "error" that a tool or a cable is missing or that Ollama does not answer. It does not check whether a device that is connected
    also works. Single calls such as run_gdb show only as a busy device. Each user has the time since its start and, from earlier runs, the time that is
    left. The jobs that wait for a device are in the order in which they get it.
    """
    return read_mcp_status()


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
    In a terminal, reserve a device with: lnxdev-main_mcp use <device> <command>
    """
    return lock_for(device, _agent(ctx), purpose, timeout_seconds, sub_mcp=True)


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
    board_job(device, "flash", firmware=firmware)
    return f"{device} is running {firmware}."


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def reset_target(device: str) -> str:
    """Reset a device, restart its firmware, and start a new UART log. Requires lock_device."""
    board_job(device, "reset")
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
    return UartLog(**board_job(device, "read_uart", wait_for=wait_for, timeout_seconds=timeout_seconds))


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def write_uart(
    device: str,
    text: Annotated[str, Field(min_length=1, max_length=4096, description="Sent as is; end a command with \\n or \\r")],
) -> str:
    """Send text to a device over its UART. Requires lock_device. Read the reply with read_uart_log."""
    board_job(device, "write_uart", text=text)
    return f"Sent {len(text.encode())} bytes to {device}."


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
    return board_job(device, "read_register", name=register.strip().lower())


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_crash_dump(device: str) -> CrashDump:
    """Explain why firmware crashed: fault type, cause, faulting pc, registers, and stack. Requires lock_device.

    Look up the source of an address with: arm-none-eabi-addr2line -f -e <firmware.elf> <pc>
    """
    return CrashDump(**board_job(device, "crash_dump"))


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
    return GdbResult(
        *board_job(device, "gdb", firmware=firmware, commands=commands, timeout_seconds=timeout_seconds)
    )


@dataclass
class FunctionTime:
    percent: float
    function: str


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def profile_firmware(
    device: str, seconds: Annotated[float, Field(gt=0, le=30)] = 3, firmware: str | None = None
) -> list[FunctionTime]:
    """Show in which functions firmware spends its time. Requires lock_device.

    A real board needs openocd, and firmware: the absolute path of the ELF file that runs on it. JTAG stops it for a
    moment about 10 times a second, so ask the user first, and give it 20 seconds or more.
    Compare shares, not durations: QEMU does not model cycle timing.
    """
    return [FunctionTime(percent, function) for percent, function in board_job(device, "profile", seconds=seconds, firmware=firmware)]


@dataclass
class Voltage:
    volts: float  # the mean of 100 ms with a Digilent device
    minimum: float | None  # None if the instrument gives only one value
    maximum: float | None
    out_of_range: bool  # the real voltage may be higher or lower


Channel = Annotated[int | None, Field(ge=1, le=99, description="From 1; None is the first or the selected one")]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def measure_voltage(device: str, channel: Channel = None) -> Voltage:
    """Measure a DC voltage with a Digilent device, or at the output of an SCPI power supply. Requires lock_device.

    It never switches an output on. Opening a Digilent device ends what another program has left running on it.
    """
    return Voltage(**board_job(device, "measure_voltage", channel=channel))


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def measure_current(device: str, channel: Channel = None) -> float:
    """Measure the current in ampere at the output of an SCPI power supply. Requires lock_device."""
    return board_job(device, "measure_current", channel=channel)


@dataclass
class Waveform:
    file: str | None  # CSV with all samples on the development server; None without result_dir
    svg: str | None  # a picture of the important part, for people; None if the voltage does not change
    mat: str | None  # the same for MATLAB, Octave, and SciPy
    vcd: str | None  # the same for GTKWave
    sample_rate: float
    samples: int
    channels: list[ChannelResult]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def capture_waveform(
    device: str,
    channels: Annotated[list[int], Field(min_length=1, max_length=4)] = [1],
    sample_rate: Annotated[float, Field(gt=0, description="Samples per second")] = 1_000_000,
    samples: Annotated[int, Field(ge=16, le=65536)] = 8000,
    range_volts: Annotated[Literal[5, 50], Field(description="5 is about -2.5 V to +2.5 V, 50 is -25 V to +25 V")] = 50,
    trigger_level: Annotated[float | None, Field(ge=-25, le=25, description="Start at an edge at this voltage")] = None,
    trigger_edge: Literal["rising", "falling"] = "rising",
    trigger_channel: Annotated[int | None, Field(ge=1, description="The first of channels if not set")] = None,
    trigger_timeout_seconds: Annotated[float, Field(gt=0, le=30)] = 5,
) -> Waveform:
    """Record voltages with the oscilloscope of a Digilent device and return mean, limits, and frequency.

    Requires lock_device. It only measures. It also saves the samples as CSV, for MATLAB, and for GTKWave, and draws the important part as SVG.
    Give the user the path of the picture, and read the CSV file only if the values are not enough.
    """
    if len(set(channels)) != len(channels):
        raise ToolError("Name each channel once.")
    if samples / sample_rate > 15:
        raise ToolError("The recording may last at most 15 seconds. Use fewer samples or a higher sample rate.")
    trigger = None
    if trigger_level is not None:
        trigger = {
            "channel": trigger_channel or channels[0], "level": trigger_level, "edge": trigger_edge,
            "timeout_seconds": trigger_timeout_seconds,
        }  # fmt: skip
        if trigger["channel"] not in channels:
            raise ToolError("trigger_channel must be one of channels.")
    return Waveform(**board_job(
        device, "capture_waveform", channels=channels, sample_rate=sample_rate, samples=samples,
        range_volts=range_volts, trigger=trigger,
    ))  # fmt: skip


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_cpu_profile(
    pid: Annotated[int, Field(ge=1)], seconds: Annotated[int, Field(ge=1, le=30)] = 5
) -> list[ProfileEntry]:
    """Show in which functions a Linux process on the development server spends its CPU time, using perf."""
    return [ProfileEntry(**entry) for entry in profiling_job("cpu", pid=pid, seconds=seconds)]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_memory_usage(limit: Annotated[int, Field(ge=1, le=100)] = 10) -> list[ProcessMemory]:
    """List the processes on the development server that use the most memory, with their PIDs."""
    return [ProcessMemory(**entry) for entry in profiling_job("memory", limit=limit)]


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
    waiting = waiting_requests()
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


@dataclass
class Pipeline:
    name: str
    directory: str  # if it contains {worktree}, run_pipeline needs the worktree
    device: str | None  # lock it before run_pipeline; delegate_work locks it itself
    build: list[str]
    deploy: list[str]
    flash: str | None
    test: list[str]
    check: list[str]  # only after a failure on the device
    script: str = ""  # its steps, if the pipeline is a script
    report: list[str] = field(default_factory=list)  # where it also reports
    error: str = ""  # why its files cannot be used


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_pipelines() -> list[Pipeline]:
    """List the configured pipelines and the steps of their build, deploy, and test stages."""
    good, bad = load_pipelines()
    return [
        Pipeline(
            name=name,
            directory=str(config.directory),
            device=config.device,
            build=[step.name for step in config.build],
            deploy=[step.name for step in config.deploy],
            flash=config.firmware,
            test=[step.name for step in config.test],
            check=[step.name for step in config.check],
            script=config.script,
            report=config.report,
        )
        for name, config in good.items()
    ] + [Pipeline(name, "", None, [], [], None, [], [], error=reason) for name, reason in bad.items()]


@dataclass
class BuildStatus:
    build_id: int
    finished: bool
    report: PipelineReport | None  # None while it runs; get_job_status shows the current step


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def build_project(
    pipeline: str,
    ctx: Context,
    worktree: Annotated[
        str | None, Field(description="Directory name of your Git worktree, if the pipeline directory has {worktree}")
    ] = None,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the result")] = 0,
) -> BuildStatus:
    """Run only the build steps of a pipeline (CI), in the background. It uses no board and needs no lock.

    Use it to check whether the code compiles. The build ends with this connection.
    """
    build_config(pipeline, worktree)  # report a wrong name at once
    agent = _agent(ctx)
    return _build_status(build_jobs.start(lambda: build(pipeline, worktree, agent)), wait_seconds)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_build_status(
    build_id: int,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the build to finish")] = 0,
) -> BuildStatus:
    """Get the result of build_project, with the errors and warnings of each step."""
    return _build_status(build_id, wait_seconds)


def _build_status(build_id: int, wait_seconds: float) -> BuildStatus:
    report = build_jobs.result(build_id, wait_seconds)
    return BuildStatus(build_id, report is not None, report and replace(report, run_id=build_id))


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def run_pipeline(
    pipeline: str,
    ctx: Context,
    worktree: Annotated[
        str | None, Field(description="Directory name of your Git worktree, if the pipeline directory has {worktree}")
    ] = None,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the result")] = 0,
) -> PipelineReport:
    """Build (CI), then deploy and flash (CD), then test (CT) in the background, one step after another.

    If the pipeline uses a device, call lock_device first, with a timeout that covers the whole run.
    A run locks the instruments that it uses itself. Continue with other work, or run pipelines for other devices,
    and call get_pipeline_result later. With a shell, the command lnxdev-pipeline does the same without MCP.
    """
    config = select_worktree(load_pipeline(pipeline), worktree)
    results = pipeline_runs.result_folder(config, load_result_dir())
    run_id = pipeline_runs.start(config, results)
    if config.report:
        agent = _agent(ctx)

        def report() -> None:
            while not (ended := pipeline_runs.report(run_id, 60)).finished:
                pass
            if not ended.stopped:
                for line in send_reports(config, results, [ended], agent):
                    print(line, file=sys.stderr, flush=True)  # never stdout, which carries the protocol

        threading.Thread(target=report, daemon=True).start()
    return pipeline_runs.report(run_id, wait_seconds)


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


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def stop_pipeline(run_id: int) -> PipelineReport:
    """Stop a run that run_pipeline has started. Build and test commands end at once, other steps are finished first.

    Deploying and flashing are never cut off, because that could leave a board that does not start.
    The run does not count in the statistics. Its device stays locked by you.
    """
    return pipeline_runs.stop(run_id)


test_jobs = TestJobs()


@dataclass
class TestInfo:
    test_id: str
    description: str
    modes: list[str]  # mock without hardware, hil with it
    needs: str = ""  # wires, or pins that the test drives


@dataclass
class TestList:
    tests: list[TestInfo]
    groups: dict[str, list[str]]  # names of your own for several tests, from tests.toml


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_test_list() -> TestList:
    """List the tests in mcp/pytest by Test ID, and the groups of tests.toml. run_test runs them."""
    tests = [
        TestInfo(test["test_id"], test["description"], ["mock", "hil"] if test["hil"] else ["mock"],
                 "wires: " + test["wiring"] if "wiring" in test else "drives " + test["outputs"] if "outputs" in test else "")
        for test in read_tests(tests_folder())
    ]  # fmt: skip
    return TestList(tests, load_test_groups())


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def run_test(
    test_id: Annotated[str, Field(description="A Test ID such as CT-UART-001, a group such as CT-UART-*, or a group of tests.toml")],
    fixture_mode: Annotated[Literal["mock", "hil"], Field(description="hil uses real hardware: ask the user first")] = "mock",
    repeat: Annotated[int, Field(ge=1, le=1000, description="Number of runs, to find rare failures")] = 1,
    interval_seconds: Annotated[float, Field(ge=0, le=3600, description="Pause between two runs; 0 is as fast as possible. Compare both to find out whether a failure depends on the speed")] = 0,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the result")] = 0,
) -> TestResult:
    """Run one test or a group in the background, once or repeatedly. It builds and flashes nothing.

    It locks the instruments that it uses itself. Continue with other work, and call get_test_result later.
    For several steps one after another, such as build, flash, and test, use run_pipeline.
    """
    return test_jobs.result(test_jobs.start(load_tests(test_id, fixture_mode), repeat, interval_seconds), wait_seconds)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_test_result(
    job_id: int,
    wait_seconds: Annotated[float, Field(ge=0, le=50, description="Wait this long for the end")] = 0,
) -> TestResult:
    """Get the result of run_test: how many runs failed, how likely a failure is, and the first errors."""
    return test_jobs.result(job_id, wait_seconds)


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def stop_test(job_id: int) -> TestResult:
    """Stop the tests that run_test has started. The current run is not counted."""
    return test_jobs.stop(job_id)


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
        entry = find_device(uart_device)
        if locks.held(uart_device):
            board_job(uart_device, "read_uart")
        elif not entry.serial:  # a virtual board runs only while it is locked
            connected_uart(uart_device)
    ticket = Ticket(config, _agent(ctx), request, priority, waits=analyze)

    def run() -> LocalLlmResult:
        inputs = []
        if uart_device:
            if locks.held(uart_device):
                log = board_job(uart_device, "read_uart")["text"]
            else:
                with _device_for(ticket, uart_device):
                    time.sleep(uart_seconds)
                    log = board_job(uart_device, "read_uart")["text"]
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
    continuous: Annotated[
        bool, Field(description="Build and flash once, and only test again while the source stays the same")
    ] = False,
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
    config = select_worktree(load_pipeline(pipeline), worktree)
    llm = load_local_llm_config()
    changes = GitWork(config.directory) if commit else None
    if config.device:
        find_device(config.device)

    results = pipeline_runs.result_folder(config, load_result_dir())

    results.planned = repeat
    build = SameBuild(config.directory) if continuous else None

    def run(same_build: bool) -> PipelineReport:
        run_id = pipeline_runs.start(config, results, same_build)
        while not (report := pipeline_runs.report(run_id, 60)).finished:
            pass
        return report

    times = f" {repeat} times" if repeat > 1 else ""
    what = f"Run pipeline {pipeline}{times} in {config.directory}{', commit' * commit}{', push' * push}"
    ticket = Ticket(llm, _agent(ctx), what, priority, waits=False)
    device = _device_for(ticket, config.device)
    job_id = _start(
        "work",
        work_jobs,
        ticket,
        lambda: finish_work(ticket, device, run, repeat, results, build, llm, changes, push),
    )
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
    show_mcp("agent_mcp")
    mcp.run("stdio")
