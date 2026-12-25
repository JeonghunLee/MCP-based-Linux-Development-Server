"""linux-dev-pipeline: run pipelines without MCP, from a shell, cron, or GitHub Actions."""

import argparse
import json
import shlex
import signal
import sys
import time
from dataclasses import asdict

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.build_state import source_state
from linux_dev_mcp.config import PipelineConfig, PipelineStep, load_pipeline, load_pipelines, load_result_dir, select_worktree
from linux_dev_mcp.devices import JOB_LOCK_SECONDS, find_device, lock_for, locks, pipeline_runs, uses_hardware
from linux_dev_mcp.locks import DeviceBusy
from linux_dev_mcp.pipeline import PipelineReport, StepReport
from linux_dev_mcp.results import ResultFolder, describe_statistics, measure

AGENT = "linux-dev-pipeline"
PASSED, FAILED, NOT_RUN, INTERRUPTED = 0, 1, 2, 130
MOST_RUNS = 100_000


def describe_step(step: PipelineStep) -> str:
    if step.command:
        text = shlex.join(step.command)
    elif step.uart_command:
        text = f"on the UART: {shlex.join(step.uart_command)}"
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
    lines = [f"{config.name}: {board(config)}, in {config.directory}"]
    for stage, steps in stages.items():
        if stage == "test" and config.firmware:
            lines.append(f"  deploy.flash: {config.firmware}")
        lines += [f"  {stage}.{step.name}: {describe_step(step)}" for step in steps]
    return "\n".join(lines)


def board(config: PipelineConfig) -> str:
    if config.device is None:
        return "no board"
    return f"{'MOCK' if find_device(config.device).target else 'HIL'} {config.device}"


def approve(config: PipelineConfig, amount: str, approved: bool) -> None:
    """A real board or instrument needs the approval of the user before anything starts."""
    if approved or not uses_hardware(config):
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
    for name, value in step.values.items():
        line += f"  {name}={value:g}"
    print(line + (f"  {step.failure}" if step.failure else ""), flush=True)
    if step.status == "failed":
        for issue in step.issues[:5]:
            print(f"           {issue.level}, line {issue.line}: {issue.text}")
        if step.log_end and not step.issues:
            print("".join(f"           {line}\n" for line in step.log_end.splitlines()[-5:]), end="")
        print(f"           log: {step.log}", flush=True)


def run(arguments: argparse.Namespace) -> int:
    config = select_worktree(load_pipeline(arguments.pipeline), arguments.worktree)
    if arguments.repeat is None:
        arguments.repeat = MOST_RUNS if arguments.minutes else 1
    amount = f"{arguments.repeat} time(s)" if arguments.repeat < MOST_RUNS else f"for {arguments.minutes:g} minutes"
    approve(config, amount, arguments.approved)
    saved = load_result_dir()
    results = pipeline_runs.result_folder(config, saved)
    if config.device:
        lock_board(config, arguments.wait)
    end = time.monotonic() + arguments.minutes * 60 if arguments.minutes else float("inf")
    reports, stopped, text, built = [], "", not arguments.json, None
    try:
        for number in range(1, arguments.repeat + 1):
            if text:
                of = f" of {arguments.repeat}" if arguments.repeat < MOST_RUNS else ""
                print(f"{config.name}, run {number}{of}, {board(config)}", flush=True)
            if config.device:
                lock_for(config.device, AGENT, f"pipeline {config.name}"[:200], JOB_LOCK_SECONDS)  # extends the lock
            # After a failure the board may be in a bad state, so it is built and flashed again.
            source = source_state(config.directory) if arguments.continuous else None
            same_build = source is not None and source == built and reports[-1].passed
            built = source
            try:
                reports.append(run_once(config, results, text, same_build))
            except ToolError as exc:
                stopped = str(exc)
                break
            if arguments.stop_on_failure and not reports[-1].passed:
                break
            if time.monotonic() >= end:
                break
    except KeyboardInterrupt:
        stopped = "Interrupted. A run that was not finished is not counted."
        return INTERRUPTED
    finally:
        summarize(config, reports, stopped, str(results.path) if saved and results.path else None, text)
        if config.device and locks.held(config.device):
            locks.release(config.device)
    if stopped:
        return NOT_RUN
    return PASSED if all(report.passed for report in reports) else FAILED


def summarize(config: PipelineConfig, reports: list[PipelineReport], stopped: str, folder: str | None, text: bool) -> None:
    if not text:
        result = {
            "pipeline": config.name,
            "board": board(config),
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
        print(f"{board(config)}: {describe_statistics(measure(reports))}", flush=True)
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


def main() -> int:
    parser = argparse.ArgumentParser(prog="linux-dev-pipeline", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="show the configured pipelines and their steps")
    command = commands.add_parser("run", help="run a pipeline, one step after another")
    command.add_argument("pipeline")
    command.add_argument("--worktree", help="directory name, only if the pipeline directory has {worktree}")
    command.add_argument("--repeat", type=_positive, metavar="N", help="number of runs, 1 without --minutes")
    command.add_argument("--minutes", type=_minutes, metavar="M", help="start no further run after this time")
    command.add_argument(
        "--continuous", action="store_true", help="after a passed run, only test again while the source stays the same"
    )
    command.add_argument("--stop-on-failure", action="store_true", help="end at the first run that fails")
    command.add_argument("--wait", type=float, default=0, metavar="SECONDS", help="wait for a board that is in use")
    command.add_argument("--approved", action="store_true", help="the user has approved this run on real hardware")
    command.add_argument("--json", action="store_true", help="print one JSON report at the end")
    arguments = parser.parse_args()

    def interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)  # release the board and stop the commands, as with Ctrl+C
    try:
        if arguments.action == "list":
            good, bad = load_pipelines()
            for config in good.values():
                print(describe_pipeline(config))
            for reason in bad.values():
                print(f"Not usable: {reason}", file=sys.stderr)
            return PASSED
        return run(arguments)
    except ToolError as exc:
        print(exc, file=sys.stderr)
        return NOT_RUN
    except KeyboardInterrupt:
        return INTERRUPTED


if __name__ == "__main__":
    sys.exit(main())
