"""Build (CI), deploy and flash (CD), and test (CT) in the background.

The stages run in order. The steps of one stage run at the same time.
"""

import atexit
import copy
import json
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.config import PipelineConfig, PipelineStep

MAX_ISSUES = 50
LOG_READ_LIMIT = 8 * 1024 * 1024
LOG_END = 2000

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_NO_ISSUE = re.compile(r"\b(?:0|no) (?:errors?|warnings?|failed|failures?)\b", re.IGNORECASE)
_ERROR = re.compile(
    r"\b(?:errors?|fatal|failed|failures?|\w*fault|panic|\w*exception|traceback|undefined reference|\w*assert\w*)\b"
    r"|(?<!-)\b\w+Error\b",  # not the compiler option -Werror
    re.IGNORECASE,
)
_WARNING = re.compile(r"\bwarn(?:ings?)?\b", re.IGNORECASE)

# Limit commands, which may be heavy builds. Steps that wait for a device do not count.
_command_slots = threading.Semaphore(max(2, os.cpu_count() or 1))
_processes: set[subprocess.Popen] = set()


@dataclass
class Issue:
    level: Literal["error", "warning"]
    line: int  # first line in the log
    count: int  # how often the same text appears
    text: str


@dataclass
class StepReport:
    stage: Literal["build", "deploy", "test", "diagnose"]
    name: str
    status: Literal["waiting", "running", "passed", "failed", "skipped"] = "waiting"
    seconds: float = 0
    failure: str = ""
    issues: list[Issue] = field(default_factory=list)  # errors first
    log: str = ""  # path on the development server
    log_end: str = ""  # only for failed steps


@dataclass
class PipelineReport:
    run_id: int
    pipeline: str
    directory: str
    finished: bool
    passed: bool
    steps: list[StepReport]


class DeviceActions(Protocol):
    """What a pipeline does with a device. Each action returns why it failed, or "", and its log."""

    def require_lock(self, device: str) -> None: ...
    def flash(self, device: str, firmware: Path) -> tuple[str, str]: ...
    def test(self, device: str, firmware: Path | None, step: PipelineStep) -> tuple[str, str]: ...
    def diagnose(self, device: str) -> tuple[str, str] | None: ...


def find_issues(log: str) -> list[Issue]:
    """Collect the lines that look like errors and warnings, each different text once."""
    issues: dict[str, Issue] = {}
    for number, line in enumerate(log.splitlines(), start=1):
        text = _ANSI.sub("", line).strip()[:300]
        checked = _NO_ISSUE.sub("", text)
        level = "error" if _ERROR.search(checked) else "warning" if _WARNING.search(checked) else None
        # A compiler warning may mention an error, for example "warning: ... [-Werror=...]".
        if level == "error" and re.search(r"\bwarning:", checked, re.IGNORECASE):
            level = "warning"
        if level and text in issues:
            issues[text].count += 1
        elif level:
            issues[text] = Issue(level, number, 1, text)
    return sorted(issues.values(), key=lambda issue: issue.level != "error")[:MAX_ISSUES]


def _kill(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


@atexit.register
def _kill_all() -> None:
    for process in list(_processes):
        _kill(process)


def run_command(command: list[str], directory: Path, timeout_seconds: float, log: Path) -> str:
    """Run a command and return why it failed, or ""."""
    with _command_slots, log.open("wb") as output:
        try:
            process = subprocess.Popen(
                ["setpriv", "--pdeathsig", "KILL", *command],  # do not outlive this server
                cwd=directory,
                stdin=subprocess.DEVNULL,
                stdout=output,  # stdout of the server carries the MCP protocol
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except OSError as exc:
            return f"Cannot run in {directory}: {exc.strerror}"
        _processes.add(process)
        try:
            code = process.wait(timeout_seconds)
        except subprocess.TimeoutExpired:
            return f"Stopped after {timeout_seconds:g} seconds."
        finally:
            _kill(process)  # also anything it left in the background
            process.wait()
            _processes.discard(process)
    return f"Exit code {code}." if code else ""


class Run:
    def __init__(self, run_id: int, config: PipelineConfig, actions: DeviceActions, artifacts: Path) -> None:
        self.config = config
        self._actions = actions
        self._artifacts = artifacts
        # Agents share the artifacts, so the name must be unique across connections.
        self._prefix = f"{datetime.now():%Y%m%d-%H%M%S}-{config.name}-{os.getpid()}-{run_id}"
        self._folders = {step.name: _test_folder(step) for step in config.test}
        self._firmware = config.directory / config.firmware if config.firmware else None
        self._mutex = threading.Lock()
        self._done = threading.Event()
        stages = {"build": config.build, "deploy": config.deploy, "test": config.test}
        steps = [StepReport(stage, step.name) for stage, group in stages.items() for step in group]
        if self._firmware:
            position = len(config.build) + len(config.deploy)
            steps.insert(position, StepReport("deploy", "flash"))
        self._report = PipelineReport(run_id, config.name, str(config.directory), False, False, steps)
        threading.Thread(target=self._run, daemon=True).start()

    @property
    def done(self) -> bool:
        return self._done.is_set()

    def report(self, wait_seconds: float) -> PipelineReport:
        self._done.wait(wait_seconds)
        with self._mutex:
            return copy.deepcopy(self._report)

    def _run(self) -> None:
        config = self.config
        try:
            passed = self._stage("build", config.build) and self._stage("deploy", config.deploy)
            if passed and self._firmware:
                passed = self._device_step(self._find("deploy", "flash"), self._flash)
            passed = passed and self._stage("test", config.test)
            if not passed and config.device and self._find_started("test"):
                self._diagnose()
        except Exception as exc:  # a bug here must not leave the run unfinished
            passed = False
            with self._mutex:
                self._report.steps.append(StepReport("diagnose", "pipeline", "failed", failure=repr(exc)))
        with self._mutex:
            for step in self._report.steps:
                if step.status in ("waiting", "running"):
                    step.status = "skipped"
            self._report.passed, self._report.finished = passed, True
            report = json.dumps(asdict(self._report), indent=2)
        try:
            self._artifact("reports", "json").write_text(report, encoding="utf-8")
        except OSError:
            pass  # the agent still gets the report
        self._done.set()

    def _artifact(self, folder: str, suffix: str) -> Path:
        directory = self._artifacts / folder
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{self._prefix}.{suffix}"

    def _find(self, stage: str, name: str) -> StepReport:
        return next(step for step in self._report.steps if (step.stage, step.name) == (stage, name))

    def _find_started(self, stage: str) -> bool:
        return any(step.stage == stage and step.status != "waiting" for step in self._report.steps)

    def _stage(self, stage: str, steps: list[PipelineStep]) -> bool:
        """Run steps at the same time and return whether all of them passed."""
        results: list[bool] = []

        def run(step: PipelineStep) -> None:
            report = self._find(stage, step.name)
            if step.command:
                results.append(self._step(report, lambda log: self._command(stage, step, log)))
            else:
                results.append(self._device_step(report, lambda: self._test(step)))

        # Daemon threads do not keep the server alive after the agent has disconnected.
        threads = [threading.Thread(target=run, args=(step,), daemon=True) for step in steps]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return len(results) == len(steps) and all(results)

    def _command(self, stage: str, step: PipelineStep, log: Path) -> str:
        if self.config.device and stage != "build":
            self._actions.require_lock(self.config.device)
        return run_command(step.command, self.config.directory, step.timeout_seconds, log)

    def _flash(self) -> tuple[str, str]:
        return self._actions.flash(self.config.device, self._firmware)

    def _test(self, step: PipelineStep) -> tuple[str, str]:
        return self._actions.test(self.config.device, self._firmware, step)

    def _diagnose(self) -> None:
        try:
            result = self._actions.diagnose(self.config.device)
        except ToolError:
            return
        if result:
            report = StepReport("diagnose", "crash")
            with self._mutex:
                self._report.steps.append(report)
            self._device_step(report, lambda: result)

    def _device_step(self, report: StepReport, action: Callable[[], tuple[str, str]]) -> bool:
        def run(log: Path) -> str:
            failure, text = action()
            log.write_text(text, encoding="utf-8")
            return failure

        return self._step(report, run)

    def _step(self, report: StepReport, action: Callable[[Path], str]) -> bool:
        folder = {"test": self._folders.get(report.name, "test"), "diagnose": "debug"}.get(report.stage, report.stage)
        try:
            log = self._artifact(folder, f"{report.name}.log")
            log.touch()
        except OSError as exc:
            with self._mutex:
                report.status, report.failure = "failed", f"Cannot write to {self._artifacts}: {exc.strerror}"
            return False
        with self._mutex:
            report.status, report.log = "running", str(log)
        start = time.monotonic()
        try:
            failure = action(log)
        except Exception as exc:
            failure = str(exc) or repr(exc)
        with log.open("rb") as file:
            file.seek(max(0, log.stat().st_size - LOG_READ_LIMIT))
            text = file.read().decode(errors="replace")
        issues = find_issues(text)
        with self._mutex:
            report.status = "failed" if failure else "passed"
            report.seconds = round(time.monotonic() - start, 1)
            report.failure, report.issues = failure, issues
            report.log_end = _ANSI.sub("", text)[-LOG_END:] if failure else ""
        return not failure


def _test_folder(step: PipelineStep) -> str:
    if step.gdb:
        return "debug"
    if step.profile_seconds:
        return "profiling"
    return "test" if step.command else "logs"


class PipelineRuns:
    """The runs of one agent connection. Without an artifacts directory, results are deleted when it closes."""

    def __init__(self, actions: DeviceActions) -> None:
        self._actions = actions
        self._runs: dict[int, Run] = {}
        self._mutex = threading.Lock()
        self._temporary: tempfile.TemporaryDirectory | None = None

    def start(self, config: PipelineConfig, artifacts: Path | None) -> int:
        if config.device:
            self._actions.require_lock(config.device)
        with self._mutex:
            for run in self._runs.values():
                if run.done:
                    continue
                if (run.config.name, run.config.directory) == (config.name, config.directory):
                    raise ToolError(f"Pipeline {config.name} is still running in {config.directory}.")
                if config.device and run.config.device == config.device:
                    raise ToolError(f"Pipeline {run.config.name} is still using {config.device}.")
            if artifacts is None:
                if self._temporary is None:
                    self._temporary = tempfile.TemporaryDirectory(
                        prefix="linux-dev-mcp-artifacts-", ignore_cleanup_errors=True
                    )
                artifacts = Path(self._temporary.name)
            run_id = len(self._runs) + 1
            self._runs[run_id] = Run(run_id, config, self._actions, artifacts)
            return run_id

    def report(self, run_id: int, wait_seconds: float) -> PipelineReport:
        with self._mutex:
            run = self._runs.get(run_id)
        if run is None:
            raise ToolError(f"No pipeline run {run_id} in this connection.")
        return run.report(wait_seconds)
