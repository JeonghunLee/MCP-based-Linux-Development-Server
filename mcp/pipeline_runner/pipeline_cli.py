"""lnxdev-pipeline: run pipelines without MCP, from a shell, cron, or GitHub Actions."""

import argparse
import json
import shlex
import signal
import sys
import time
from collections.abc import Callable
from dataclasses import asdict

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import (
    FIXTURE_MODES,
    PipelineConfig,
    PipelineStep,
    load_config,
    load_pipeline,
    load_pipelines,
    load_result_dir,
    select_test,
    select_worktree,
)
from main_mcp.locks import DeviceBusy
from main_mcp.process_name import show_command
from pipeline_runner.db_branch import PLACE
from pipeline_runner.pipeline import PipelineReport, StepReport
from pipeline_runner.reports import send_reports
from pipeline_runner.results import ResultFolder, describe_statistics, measure
from sub_mcp.boards.devices import JOB_LOCK_SECONDS, board_label, lock_for, locks, pipeline_runs, uses_hardware
from sub_mcp.build.build_state import SameBuild

AGENT = "lnxdev-pipeline"
PASSED, FAILED, NOT_RUN, INTERRUPTED = 0, 1, 2, 130
MOST_RUNS = 100_000
MOST_INTERVAL = 3600  # seconds


def describe_step(step: PipelineStep) -> str:
    if step.command:
        text = shlex.join(step.command) + (f", with {step.profiler}" if step.profiler else "")
    elif step.uart_command:
        text = f"on the UART: {shlex.join(step.uart_command)}"
    elif step.ssh_command:
        text = f"through SSH: {shlex.join(step.ssh_command)}"
    elif step.power:
        text = f"power {step.power}"
    elif step.gdb:
        text = f"GDB: {'; '.join(step.gdb)}"
    elif step.profile_seconds:
        text = f"profile for {step.profile_seconds:g} s"
    else:
        text = f"send {step.send!r} to the UART" if step.send else "read the UART"
    if step.expect:
        text += f", expect {step.expect!r}"
    for name, limit in step.values.items():
        text += f", {name} " + " and ".join(f"{key} {value:g}" for key, value in limit.items())
    return text


def describe_pipeline(config: PipelineConfig) -> str:
    stages = {"build": config.build, "deploy": config.deploy, "test": config.test, "check": config.check}
    if config.device in (None, *load_config().devices):  # a mistake in devices.toml still ends the command
        board = board_label(config)
    else:  # every server has other boards
        board = f"cannot run here, because the board {config.device} is not in devices.toml"
    lines = [f"{config.name}: {board}, in {config.directory}"]
    lines += [f"  | {line}" for line in config.script.splitlines() if line.strip()]
    if config.report:
        lines.append(f"  also reports to: {', '.join(config.report)}")
    for stage, steps in stages.items():
        if stage == "test" and config.firmware and not config.script:
            lines.append(f"  deploy.flash: {config.firmware}")
        lines += [f"  {stage}.{step.name}: {describe_step(step)}" for step in steps]
    return "\n".join(lines)


def approve(config: PipelineConfig, amount: str, approved: bool) -> None:
    """A real board or instrument needs the approval of the user before anything starts."""
    if approved or not (uses_hardware(config) or config.variables.get("FIXTURE_MODE") == "hil"):
        return
    if not sys.stdin.isatty():
        raise ToolError(f"{config.name} uses real hardware. Ask the user for approval, then run it with --approved.")
    print(describe_pipeline(config))
    print(f"This changes real hardware, {amount}. Type yes to start: ", end="", flush=True)
    if sys.stdin.readline().strip().lower() != "yes":
        raise ToolError("Not approved, so nothing was started.")


def lock_board(config: PipelineConfig, wait_seconds: float) -> None:
    deadline, waiting = time.monotonic() + wait_seconds, False
    while True:
        try:
            lock_for(config.device, AGENT, f"pipeline {config.name}"[:200], JOB_LOCK_SECONDS)
            return
        except DeviceBusy as exc:
            if time.monotonic() >= deadline:
                raise
            if not waiting:
                print(f"Waiting: {exc}", file=sys.stderr, flush=True)
                waiting = True
        time.sleep(0.5)


def run_once(config: PipelineConfig, results: ResultFolder, progress: bool, same_build: bool) -> PipelineReport:
    run_id, printed = pipeline_runs.start(config, results, same_build), 0
    while True:
        report = pipeline_runs.report(run_id, 0.2)
        for step in report.steps[printed:]:
            if step.status in ("waiting", "running"):
                break
            printed += 1
            if progress:
                print_step(step)
        if report.finished:
            return report


def print_step(step: StepReport) -> None:
    line = f"  {step.status:7}  {step.stage}.{step.name}  {step.seconds:g} s"
    if step.pause_seconds:
        line += f", after a pause of {step.pause_seconds:g} s"
    for name, value in step.values.items():
        line += f"  {name}={value:g}"
    print(line + (f"  {step.failure}" if step.failure else ""), flush=True)
    for text in step.profile:
        print(f"           {text}", flush=True)
    if step.status == "failed" or step.stage == "diagnose":
        for issue in step.issues[:5]:
            print(f"           {issue.level}, line {issue.line}: {issue.text}")
        if step.log_end and not step.issues:
            print("".join(f"           {line}\n" for line in step.log_end.splitlines()[-5:]), end="")
        print(f"           log: {step.log}", flush=True)


def run(arguments: argparse.Namespace) -> int:
    config = select_worktree(load_pipeline(arguments.pipeline), arguments.worktree)
    return run_config(select_test(config, arguments.test_id, arguments.fixture_mode), arguments)


def run_config(config: PipelineConfig, arguments: argparse.Namespace) -> int:
    """Run a pipeline, or a test job, as often as the arguments say."""
    planned = arguments.repeat or (None if arguments.minutes else 1)  # None: only the time limits the runs
    amount = f"{planned} time(s)" if planned else f"for {arguments.minutes:g} minutes"
    approve(config, amount, arguments.approved)
    if arguments.publish and PLACE not in config.report:
        config.report = [*config.report, PLACE]
    saved = load_result_dir()
    results = pipeline_runs.result_folder(config, saved)
    if config.device:
        lock_board(config, arguments.wait)
    end = time.monotonic() + arguments.minutes * 60 if arguments.minutes else float("inf")
    reports, stopped, text = [], "", not arguments.json
    build = SameBuild(config.directory) if getattr(arguments, "continuous", False) else None
    results.planned, results.interval = planned, arguments.interval
    try:
        for number in range(1, (planned or MOST_RUNS) + 1):
            if text:
                of = f" of {planned}" if planned else ""
                print(f"{config.name}, run {number}{of}, {board_label(config)}", flush=True)
            if config.device:
                lock_for(config.device, AGENT, f"pipeline {config.name}"[:200], JOB_LOCK_SECONDS)  # extends the lock
            same_build = build is not None and build.check(bool(reports) and reports[-1].passed)
            try:
                reports.append(run_once(config, results, text, same_build))
            except ToolError as exc:
                stopped = str(exc)
                break
            if arguments.stop_on_failure and not reports[-1].passed:
                break
            if number == planned or time.monotonic() + arguments.interval >= end:
                break
            time.sleep(arguments.interval)
    except KeyboardInterrupt:
        stopped = "Interrupted. A run that was not finished is not counted."
        return INTERRUPTED
    finally:
        summarize(config, reports, stopped, str(results.path) if saved and results.path else None, text)
        if config.device and locks.held(config.device):
            locks.release(config.device)
    for line in send_reports(config, results, reports, AGENT):  # the board is free again
        print(line, file=sys.stdout if text else sys.stderr, flush=True)
    if stopped:
        return NOT_RUN
    return PASSED if all(report.passed for report in reports) else FAILED


def summarize(config: PipelineConfig, reports: list[PipelineReport], stopped: str, folder: str | None, text: bool) -> None:
    if not text:
        result = {
            "pipeline": config.name,
            "board": board_label(config),
            "statistics": asdict(measure(reports)) if reports else None,
            "stopped": stopped,
            "folder": folder,
            "runs": [asdict(report) for report in reports],
        }
        print(json.dumps(result, indent=2), flush=True)
        return
    if stopped:
        print(f"Stopped: {stopped}")
    if reports:
        print(f"{board_label(config)}: {describe_statistics(measure(reports))}", flush=True)
    if folder:
        print(f"Results: {folder}", flush=True)


def _positive(text: str) -> int:
    number = int(text)
    if not 1 <= number <= MOST_RUNS:
        raise ValueError
    return number


def _minutes(text: str) -> float:
    number = float(text)
    if not 0 < number <= 7 * 24 * 60:
        raise ValueError
    return number


def _interval(text: str) -> float:
    number = float(text)
    if not 0 <= number <= MOST_INTERVAL:
        raise ValueError
    return number


def add_run_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument("--repeat", type=_positive, metavar="N", help="number of runs, 1 without --minutes")
    command.add_argument("--minutes", type=_minutes, metavar="M", help="start no further run after this time")
    command.add_argument("--interval", type=_interval, default=0, metavar="SECONDS", help="pause between two runs; 0, the default, is as fast as possible")
    command.add_argument("--stop-on-failure", action="store_true", help="end at the first run that fails")
    command.add_argument("--wait", type=float, default=0, metavar="SECONDS", help="wait for a board that is in use")
    command.add_argument("--approved", action="store_true", help="the user has approved this run on real hardware")
    command.add_argument("--publish", action="store_true", help="send the result to the DB Branch, which can be public, so that the site shows it")
    command.add_argument("--json", action="store_true", help="print one JSON report at the end")


def start_command(work: Callable[[], int]) -> int:
    """Do the work of a command. Errors are printed, and the board is released also when it is ended."""
    show_command()

    def interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)  # release the board and stop the commands, as with Ctrl+C
    try:
        return work()
    except ToolError as exc:
        print(exc, file=sys.stderr)
        return NOT_RUN
    except KeyboardInterrupt:
        return INTERRUPTED


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-pipeline", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="show the configured pipelines and their steps")
    command = commands.add_parser("run", help="run a pipeline, one step after another")
    command.add_argument("pipeline")
    command.add_argument("--worktree", help="directory name, only if the pipeline directory has {worktree}")
    command.add_argument("--test-id", metavar="ID", help="only this test of the boards, or a group such as CT-UART-*")
    command.add_argument("--fixture-mode", choices=FIXTURE_MODES, help="hil uses real hardware")
    add_run_arguments(command)
    command.add_argument(
        "--continuous", action="store_true", help="after a passed run, only test again while the source stays the same"
    )
    arguments = parser.parse_args()

    def work() -> int:
        if arguments.action == "run":
            return run(arguments)
        good, bad = load_pipelines()
        for config in good.values():
            print(describe_pipeline(config))
        for reason in bad.values():
            print(f"Not usable: {reason}", file=sys.stderr)
        return PASSED

    return start_command(work)


if __name__ == "__main__":
    sys.exit(main())
