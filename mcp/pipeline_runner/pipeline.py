"""Build (CI), deploy and flash (CD), and test (CT) in the background.

The steps run strictly one after another, and the first failure ends the run. If something failed on the
device, the check steps then look for the cause.
"""

import atexit
import copy
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import PipelineConfig, PipelineStep, parse_script_step, pause_seconds
from pipeline_runner.results import ResultFolder
from pipeline_runner.script import StepServer, script_command, script_environment
from sub_mcp.profiling.profiler import profiler_command, profiler_failure, profiler_output, profiler_result

MAX_ISSUES = 50
LOG_READ_LIMIT = 8 * 1024 * 1024
LOG_END = 2000
STOPPED = "Stopped by stop_pipeline."
SAME_BUILD = "Same build as in the run before."
STOP_SECONDS = 5  # how long stop_pipeline waits for the end of the run

_ECHO = re.compile(r"^.*\bldm-[0-9a-f]{12}\b.*$", re.MULTILINE)  # commands that a uart_command step has typed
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
    stage: Literal["build", "deploy", "test", "check", "diagnose"]
    name: str
    status: Literal["waiting", "running", "passed", "failed", "skipped"] = "waiting"
    seconds: float = 0
    failure: str = ""  # also why a step that was not available is skipped
    issues: list[Issue] = field(default_factory=list)  # errors first
    log: str = ""  # path on the development server
    log_end: str = ""  # only for failed steps
    values: dict[str, float] = field(default_factory=dict)  # numbers in the output that have limits
    profile: list[str] = field(default_factory=list)  # the top lines of a profiler; its whole output is next to the log
    pause_seconds: float = 0  # how long the runner waited before the step; not part of seconds


class NotAvailable(Exception):
    """A step could not run because the board or the setup lacks something. This is not a failure of the board."""


@dataclass
class PipelineReport:
    run_id: int
    pipeline: str
    directory: str
    folder: str  # logs and report of this run on the development server
    finished: bool
    passed: bool
    steps: list[StepReport]
    stopped: bool = False  # by stop_pipeline, so passed says nothing


class DeviceActions(Protocol):
    """What a pipeline does with a device. Each action returns why it failed, or "", and its log."""

    def require_lock(self, device: str) -> None: ...
    def reserve(self, config: PipelineConfig) -> Callable[[], None]: ...
    def label(self, config: PipelineConfig) -> str: ...
    def begin(self, device: str) -> None: ...
    def restart(self, device: str) -> None: ...
    def uart_log(self, device: str) -> str: ...
    def uart_for_tests(self, device: str) -> AbstractContextManager[None]: ...
    def progress(self, config: PipelineConfig, text: str) -> None: ...
    def flash(self, device: str, firmware: Path) -> tuple[str, str]: ...
    def test(self, device: str, firmware: Path | None, step: PipelineStep) -> tuple[str, str]: ...
    def diagnose(self, device: str) -> tuple[str, str] | None: ...
    def finished(self, job: dict) -> None: ...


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


def check_values(text: str, limits: dict[str, dict[str, float]]) -> tuple[dict[str, float], str]:
    """Return the numbers that follow the names in a text, and why they are not within their limits, or "".

    The last one counts if a name appears more than once. The name "number" is the first number of the text.
    """
    values, failures = {}, []
    for name, limit in limits.items():
        number = r"(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)"
        pattern = number if name == "number" else rf"(?<![\w.]){re.escape(name)}(?!\w)[^\d\n]*?{number}"
        found = re.findall(pattern, text)
        if not found:
            failures.append(f"No value for {name} in the output.")
            continue
        values[name] = value = float(found[0] if name == "number" else found[-1])
        if value < limit.get("min", value):
            failures.append(f"{name} is {value:g}, below {limit['min']:g}.")
        if value > limit.get("max", value):
            failures.append(f"{name} is {value:g}, above {limit['max']:g}.")
    return values, " ".join(failures)


def _kill(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


@atexit.register
def _kill_all() -> None:
    for process in list(_processes):
        _kill(process)


def run_command(
    command: list[str], directory: Path, timeout_seconds: float, log: Path, stop: threading.Event | None = None,
    environment: dict[str, str] | None = None, limited: bool = True,
) -> str:  # fmt: skip
    """Run a command and return why it failed, or "". Setting stop ends it early."""
    with _command_slots if limited else nullcontext(), log.open("wb") as output:
        try:
            process = subprocess.Popen(
                ["setpriv", "--pdeathsig", "KILL", *command],  # do not outlive this server
                cwd=directory,
                stdin=subprocess.DEVNULL,
                stdout=output,  # stdout of the server carries the MCP protocol
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=environment,
            )
        except OSError as exc:
            return f"Cannot run in {directory}: {exc.strerror}"
        _processes.add(process)
        deadline = time.monotonic() + timeout_seconds
        try:
            while True:
                left = deadline - time.monotonic()
                try:
                    code = process.wait(min(left, 0.2) if stop else left)
                    break
                except subprocess.TimeoutExpired:
                    if stop and stop.is_set():
                        return STOPPED
                    if time.monotonic() >= deadline:
                        return f"Stopped after {timeout_seconds:g} seconds."
        finally:
            _kill(process)  # also anything it left in the background
            process.wait()
            _processes.discard(process)
    return f"Exit code {code}." if code else ""


class Run:
    def __init__(
        self, run_id: int, config: PipelineConfig, actions: DeviceActions, results: ResultFolder, same_build: bool
    ) -> None:
        self.config = config
        self._same_build = same_build
        self._release = actions.reserve(config)
        self._actions = actions
        self._results = results
        try:
            if config.device:
                actions.begin(config.device)
            self._folder = results.add_run()
        except ToolError:
            self._release()
            raise
        self._folders = {step.name: _test_folder(step) for step in [*config.test, *config.check]}
        self._firmware = config.directory / config.firmware if config.firmware else None
        self._mutex = threading.Lock()
        self._done = threading.Event()
        self._stop = threading.Event()
        self._script_stopped = False
        stages = {"build": config.build, "deploy": config.deploy, "test": config.test, "check": config.check}
        steps = [StepReport(stage, step.name) for stage, group in stages.items() for step in group]
        if self._firmware and not config.script:
            position = len(config.build) + len(config.deploy)
            steps.insert(position, StepReport("deploy", "flash"))
        self._report = PipelineReport(run_id, config.name, str(config.directory), str(self._folder), False, False, steps)
        threading.Thread(target=self._run, daemon=True).start()

    @property
    def done(self) -> bool:
        return self._done.is_set()

    def report(self, wait_seconds: float) -> PipelineReport:
        self._done.wait(wait_seconds)
        with self._mutex:
            return copy.deepcopy(self._report)

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        config = self.config
        try:
            if config.script:
                passed = self._run_script()
            elif self._same_build:
                self._skip_build()
                passed = True
            else:
                passed = self._stage("build", config.build) and self._stage("deploy", config.deploy)
            if passed and self._firmware and not config.script and not self._same_build and not self._stop.is_set():
                passed = self._device_step(self._find("deploy", "flash"), self._flash)
            passed = passed and self._stage("test", config.test)
            if not passed and not self._stop.is_set() and (self._find_started("deploy") or self._find_started("test")):
                for step in config.check:  # each one is a separate hint, so go on after a failure
                    if not self._stop.is_set():
                        self._run_step("check", step)
                if config.device:
                    self._diagnose()
        except Exception as exc:  # a bug here must not leave the run unfinished
            passed = False
            with self._mutex:
                self._report.steps.append(StepReport("diagnose", "pipeline", "failed", failure=repr(exc)))
        finally:
            if config.device:
                self._save_uart_log(config.device)
            self._release()
        with self._mutex:
            # A run that has failed or finished all steps before it was stopped keeps its result.
            self._report.stopped = self._stop.is_set() and self._ended_early()
            for step in self._report.steps:
                if step.status in ("waiting", "running"):
                    step.status = "skipped"
            self._report.passed = passed and not self._report.stopped
            report = copy.deepcopy(self._report)
        report.finished = True
        try:
            self._results.finish_run(self._folder, report)
            if self._results.summary and not report.stopped:
                self._actions.finished({**self._results.summary, "folder": str(self._results.path)})
        except (OSError, ToolError):
            pass  # the agent still gets the report
        with self._mutex:  # only now, because the next run can start as soon as this one is finished
            self._report.finished = True
            self._done.set()

    def _run_script(self) -> bool:
        """Run the script of the pipeline. A step that failed counts, even if the script goes on after it."""
        script, log = self._folder / f"{self.config.name}.sh", self._folder / "logs" / "_script.log"
        script.write_text(self.config.script, encoding="utf-8")  # so a change of the original cannot change this run
        log.parent.mkdir(exist_ok=True)
        with StepServer(self._script_step) as server:
            environment = script_environment({**self.config.variables, "RUN_DIR": str(self._folder)}, server)
            failure = run_command(script_command(script), self.config.directory, self.config.timeout_seconds, log,
                                  self._stop, environment, limited=False)  # fmt: skip
        self._script_stopped = failure == STOPPED
        with self._mutex:
            if any(step.status == "failed" for step in self._report.steps):
                return False
            if not failure and not self._report.steps:
                failure = "The script has no step, so nothing was tested."
            if failure and not self._script_stopped:  # a command that is not a step, or a mistake in the script
                text = log.read_text(encoding="utf-8", errors="replace")[-LOG_READ_LIMIT:]
                self._report.steps.append(
                    StepReport("test", "script", "failed", 0, failure, find_issues(text), str(log), text[-LOG_END:])
                )
        return not failure

    def _script_step(self, message: dict) -> dict:
        """Do a step for the script. Names such as build.app tell the stage; without one it is a test."""
        if self._stop.is_set():
            return {"ok": False, "text": STOPPED}
        config, name, entry = self.config, message["name"], message["entry"]
        stage, dot, rest = name.partition(".")
        if dot and stage in ("build", "deploy", "test"):
            name = rest
        else:
            stage = {"build": "build", "deploy": "deploy", "flash": "deploy"}.get(name, "test")
        pause = pause_seconds(f"{name} of {config.name}.sh", entry)
        flash = (stage, name) == ("deploy", "flash") and not entry.keys() - {"pause_seconds"}
        if message["check"]:
            stage = "check"
        if flash and (stage == "check" or not self._firmware):
            raise ToolError("step flash needs firmware in the TOML file, and is not possible in on_failure.")
        step = None if flash else parse_script_step(config, stage, name, entry)
        with self._mutex:
            names, number, first = {report.name for report in self._report.steps}, 2, name
            while name in names:  # for example in a loop
                name, number = f"{first}-{number}", number + 1
            report = StepReport(stage, name)
            self._report.steps.append(report)
            if skipped := self._same_build and stage in ("build", "deploy"):
                report.status, report.failure = "skipped", SAME_BUILD
        if skipped:
            if flash:
                self._actions.restart(config.device)
        elif not self._pause(report, pause):
            pass
        elif flash:
            self._device_step(report, self._flash)
        else:
            self._folders[name] = _test_folder(step)
            if step.command:
                directory, environment = Path(message["directory"]), message["environment"]
                self._step(report, lambda log: self._command(report, step, log, directory, environment), step.values)
            else:
                self._device_step(report, lambda: self._test(step), step)
        text = f"{report.status} {stage}.{name} {report.seconds:g} s {report.failure}".rstrip()
        return {"ok": report.status != "failed" and report.failure != STOPPED, "text": text}

    def _skip_build(self) -> None:
        with self._mutex:
            for step in self._report.steps:
                if step.stage in ("build", "deploy"):
                    step.status, step.failure = "skipped", SAME_BUILD
        if self._firmware:
            self._actions.restart(self.config.device)

    def _save_uart_log(self, device: str) -> None:
        """Keep what the board printed during the whole run: a crash during another step appears only there."""
        path = self._folder / "logs" / "_uart.log"  # no step can have this name
        try:
            if not (text := self._actions.uart_log(device)):
                return
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")
        except (OSError, ToolError):
            return
        with self._mutex:
            failed = any(step.status == "failed" for step in self._report.steps)
            if failed and (issues := find_issues(_ECHO.sub("", text))):
                self._report.steps.append(StepReport("diagnose", "uart", "passed", issues=issues, log=str(path)))

    def _ended_early(self) -> bool:
        steps = [step for step in self._report.steps if step.stage != "check"]
        if self._script_stopped:
            return not any(step.status == "failed" for step in steps)
        return not any(step.status == "failed" for step in steps) and any(
            step.status == "waiting" or step.failure == STOPPED for step in steps
        )

    def _find(self, stage: str, name: str) -> StepReport:
        return next(step for step in self._report.steps if (step.stage, step.name) == (stage, name))

    def _find_started(self, stage: str) -> bool:
        return any(step.stage == stage and step.status != "waiting" for step in self._report.steps)

    def _stage(self, stage: str, steps: list[PipelineStep]) -> bool:
        """Run steps one after another until one fails, and return whether all of them passed."""
        return all(not self._stop.is_set() and self._run_step(stage, step) for step in steps)

    def _run_step(self, stage: str, step: PipelineStep) -> bool:
        report = self._find(stage, step.name)
        if not self._pause(report, step.pause_seconds):
            return False
        if step.command:
            return self._step(report, lambda log: self._command(report, step, log), step.values)
        return self._device_step(report, lambda: self._test(step), step)

    def _pause(self, report: StepReport, seconds: float) -> bool:
        """Wait before a step, and return whether it can start. The board and the instruments stay reserved."""
        if not seconds:
            return True
        with self._mutex:
            report.status, report.pause_seconds = "running", seconds
        self._actions.progress(
            self.config, f"{self._results.progress(self._folder)}, pause of {seconds:g} s before {report.stage}.{report.name}"
        )
        if self._stop.wait(seconds):
            with self._mutex:
                report.status, report.failure = "skipped", STOPPED
            return False
        return True

    def _command(
        self, report: StepReport, step: PipelineStep, log: Path, directory: Path | None = None, environment: dict | None = None
    ) -> str:
        if self.config.device and report.stage != "build":
            self._actions.require_lock(self.config.device)
        stop = None if report.stage == "deploy" else self._stop  # a deployment that is cut off can leave a broken board
        command, output = step.command, profiler_output(step.profiler, log)
        if step.profiler:
            command = profiler_command(step.profiler, command, output)
        opens_uart = self.config.device and report.stage in ("test", "check") and any("lnxdev-pytest" in part for part in step.command)
        with self._actions.uart_for_tests(self.config.device) if opens_uart else nullcontext():
            failure = run_command(command, directory or self.config.directory, step.timeout_seconds, log, stop, environment)
        if step.profiler:
            profile = profiler_result(step.profiler, output)
            with self._mutex:
                report.profile = profile
            failure = profiler_failure(step.profiler, failure, profile)
        return failure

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

    def _device_step(self, report: StepReport, action: Callable[[], tuple[str, str]], step: PipelineStep | None = None) -> bool:
        def run(log: Path) -> str:
            failure, text = action()
            log.write_text(text, encoding="utf-8")
            return failure

        return self._step(report, run, step.values if step else None)

    def _step(
        self, report: StepReport, action: Callable[[Path], str], limits: dict[str, dict[str, float]] | None = None
    ) -> bool:
        folder = report.stage
        if folder in ("test", "check"):
            folder = self._folders[report.name]
        elif folder == "diagnose":
            folder = "debug"
        try:
            log = self._folder / folder / f"{report.name}.log"
            log.parent.mkdir(exist_ok=True)
            log.touch()
        except OSError as exc:
            with self._mutex:
                report.status, report.failure = "failed", f"Cannot write to {self._folder}: {exc.strerror}"
            return False
        with self._mutex:
            report.status, report.log = "running", str(log)
        self._actions.progress(self.config, f"{self._results.progress(self._folder)}, {report.stage}.{report.name}")
        start, skipped = time.monotonic(), ""
        try:
            failure = action(log)
        except NotAvailable as exc:
            failure, skipped = "", str(exc)
        except Exception as exc:
            failure = str(exc) or repr(exc)
        if failure == STOPPED:
            failure, skipped = "", STOPPED
        with log.open("rb") as file:
            file.seek(max(0, log.stat().st_size - LOG_READ_LIMIT))
            text = file.read().decode(errors="replace")
        issues, values = find_issues(text), {}
        if limits and not failure and not skipped:
            values, failure = check_values(text, limits)
        with self._mutex:
            report.status = "failed" if failure else "skipped" if skipped else "passed"
            report.seconds = round(time.monotonic() - start, 1)
            report.failure, report.issues, report.values = failure or skipped, issues, values
            report.log_end = _ANSI.sub("", text)[-LOG_END:] if failure else ""
        return not failure


def _test_folder(step: PipelineStep) -> str:
    if step.gdb:
        return "debug"
    if step.profile_seconds or step.profiler:
        return "profiling"
    return "test" if step.command or step.power else "logs"


class PipelineRuns:
    """The runs of one agent connection. Without a result directory, results are deleted when it closes."""

    def __init__(self, actions: DeviceActions) -> None:
        self._actions = actions
        self._runs: dict[int, Run] = {}
        self._mutex = threading.Lock()
        self._temporary: tempfile.TemporaryDirectory | None = None

    def result_folder(self, config: PipelineConfig, results: Path | None) -> ResultFolder:
        """Return the folder for one or more runs of a pipeline that belong together."""
        with self._mutex:
            if results is None:
                if self._temporary is None:
                    self._temporary = tempfile.TemporaryDirectory(
                        prefix="lnxdev-mcp-result-", ignore_cleanup_errors=True
                    )
                results = Path(self._temporary.name)
        return ResultFolder(config.name, results, config.device, self._actions.label(config))

    def start(self, config: PipelineConfig, results: ResultFolder, same_build: bool = False) -> int:
        """Start a run. same_build skips build, deploy, and flash, because the board already has this build."""
        if config.device:
            self._actions.require_lock(config.device)
        with self._mutex:
            for run in self._runs.values():
                if run.done:
                    continue
                if (run.config.name, run.config.directory) == (config.name, config.directory):
                    raise ToolError(f"{config.kind.capitalize()} {config.name} is still running in {config.directory}.")
                if config.device and run.config.device == config.device:
                    raise ToolError(f"{run.config.kind.capitalize()} {run.config.name} is still using {config.device}.")
            run_id = len(self._runs) + 1
            self._runs[run_id] = Run(run_id, config, self._actions, results, same_build)
            return run_id

    def report(self, run_id: int, wait_seconds: float) -> PipelineReport:
        return self._find(run_id).report(wait_seconds)

    def stop(self, run_id: int) -> PipelineReport:
        run = self._find(run_id)
        run.stop()
        return run.report(STOP_SECONDS)

    def request_stop(self, run_id: int) -> None:
        self._find(run_id).stop()

    def close(self) -> None:
        """End all commands and delete the temporary results, before this process ends without cleaning up."""
        _kill_all()
        if self._temporary:
            self._temporary.cleanup()

    def _find(self, run_id: int) -> Run:
        with self._mutex:
            if run_id not in self._runs:
                raise ToolError(f"No pipeline run {run_id} in this connection.")
            return self._runs[run_id]
