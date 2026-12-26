"""Failure rates, and the folder in which the runs of a pipeline keep their logs and reports."""

import getpass
import json
import math
import os
import re
import socket
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from statistics import median
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

from mcp.server.mcpserver.exceptions import ToolError

from pipeline_runner.test_results import TestStatistics, read_tests, test_table

if TYPE_CHECKING:
    from pipeline_runner.pipeline import PipelineReport

MIN_RUNS = 5  # with fewer runs, an estimate would be a guess
MAX_FAILURES = 50  # in the page for people; report.json names all failed runs
MAX_CAPTURES = 60  # in the page for people; all of them are in the folders of the runs
MAX_RUNS = 30  # only the latest ones, because the build time changes with the code


@dataclass
class Statistics:
    runs: int
    failed_runs: int
    failure_percent: float
    # The true rate is in this range with 95 % confidence. More runs make it narrower.
    lowest_percent: float
    highest_percent: float
    failures_by_step: dict[str, int]


def failed_steps(report: "PipelineReport") -> list[str]:
    return [f"{step.stage}.{step.name}" for step in report.steps if step.status == "failed"]


def measure(reports: "Iterable[PipelineReport]") -> Statistics:
    reports = list(reports)
    steps = Counter(name for report in reports for name in failed_steps(report))
    return estimate(len(reports), sum(not report.passed for report in reports), steps)


def estimate(runs: int, failed: int, steps: Counter[str]) -> Statistics:
    """Estimate how likely a run fails, with the Wilson score interval."""
    rate, z = failed / runs, 1.96
    center = (rate + z * z / (2 * runs)) / (1 + z * z / runs)
    margin = z * math.sqrt(rate * (1 - rate) / runs + z * z / (4 * runs * runs)) / (1 + z * z / runs)
    return Statistics(
        runs=runs,
        failed_runs=failed,
        failure_percent=round(100 * rate, 1),
        lowest_percent=round(100 * max(0, center - margin), 1),
        highest_percent=round(100 * min(1, center + margin), 1),
        failures_by_step=dict(steps.most_common()),
    )


def describe_statistics(statistics: Statistics) -> str:
    return (
        f"{statistics.failed_runs} of {statistics.runs} runs failed: {statistics.failure_percent:g}% "
        f"(95% confidence: {statistics.lowest_percent:g}% to {statistics.highest_percent:g}%)"
    )


@dataclass
class TimeEstimate:
    runs: int  # number of earlier runs behind it
    usual_seconds: float  # median
    slow_seconds: float  # 90 % of the runs are faster
    usual_end: str
    slow_end: str


def estimate_end(results: Path | None, pipeline: str, directory: str, device: str | None, since: str) -> TimeEstimate | None:
    """Estimate when a run ends, from the latest passed runs of the same steps on the same device."""
    durations = _durations(results, pipeline, directory, device) if results else []
    if len(durations) < MIN_RUNS:
        return None
    usual, slow = median(durations), sorted(durations)[math.ceil(0.9 * len(durations)) - 1]
    start = datetime.fromisoformat(since)
    ends = [(start + timedelta(seconds=seconds)).isoformat(timespec="seconds") for seconds in (usual, slow)]
    return TimeEstimate(len(durations), round(usual, 1), round(slow, 1), *ends)


def _durations(results: Path, pipeline: str, directory: str, device: str | None) -> list[float]:
    durations: list[float] = []
    steps = None  # of the latest run; older runs count only if the pipeline was the same
    # The names start with the time, so the latest jobs come first.
    for job in sorted(results.glob("[0-9]*-*/report.json"), reverse=True):
        if not re.fullmatch(rf"\d{{8}}-\d{{6}}-{re.escape(pipeline)}(-\d+)?", job.parent.name):
            continue
        summary = _read(job)
        if [summary.get(key, "") for key in ("pipeline", "directory", "device")] != [pipeline, directory, device]:
            continue
        for path in sorted(job.parent.glob("run-*/reports/report.json"), key=lambda path: (len(path.parts[-3]), path), reverse=True):
            report = _read(path)
            if not report.get("passed"):
                continue
            names = [(step["stage"], step["name"], step["status"]) for step in report["steps"]]
            steps = steps or names
            if names == steps:
                durations.append(sum(step["seconds"] for step in report["steps"]))
            if len(durations) == MAX_RUNS:
                return durations
    return durations


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # deleted meanwhile, or damaged


class ResultFolder:
    """<results>/<job_id> with one folder for each run, and the statistics of all of them in report.json."""

    def __init__(self, pipeline: str, results: Path, device: str | None = None, board: str = "") -> None:
        self._pipeline, self._results, self._device, self.board = pipeline, results, device, board
        self._started = 0
        self._finished = 0
        self._failed: list[str] = []
        self._failures: list[tuple[str, PipelineReport]] = []  # the first ones, for the page
        self._steps: Counter[str] = Counter()
        self._tests: dict[str, TestStatistics] = {}
        self.captures: list[tuple[str, Path]] = []  # titles and SVG files of the last run
        self._text = ""  # of the page, without the summary
        self.planned: int | None = None  # number of runs, if it is known
        self.interval = 0.0  # seconds of pause between two runs
        self.path: Path | None = None  # created by the first run
        self.summary: dict | None = None  # of all finished runs, as in report.json

    def add_run(self) -> Path:
        """Create the folder of the next run."""
        try:
            if self.path is None:
                self.path = self._create()
            self._started += 1
            folder = self.path / f"run-{self._started:03}"
            folder.mkdir()
        except OSError as exc:
            raise ToolError(f"Cannot write to {self._results}: {exc.strerror}") from exc
        return folder

    def _create(self) -> Path:
        self._results.mkdir(parents=True, exist_ok=True)
        name, number = f"{datetime.now():%Y%m%d-%H%M%S}-{self._pipeline}", 1
        while True:  # agents share the results, so another one may have started in the same second
            path = self._results / (name if number == 1 else f"{name}-{number}")
            try:
                path.mkdir()
                return path
            except FileExistsError:
                number += 1

    def finish_run(self, folder: Path, report: "PipelineReport") -> None:
        """Save the report of a run and update the statistics. A stopped run says nothing about the board."""
        reports = folder / "reports"
        reports.mkdir(exist_ok=True)
        _write(reports / "report.json", asdict(report))
        if report.stopped:
            return
        self._finished += 1
        self._steps.update(failed_steps(report))
        if not report.passed:
            self._failed.append(folder.name)
            if len(self._failures) < MAX_FAILURES:
                self._failures.append((folder.name, report))
        self._read_tests(folder)
        statistics = estimate(self._finished, len(self._failed), self._steps)
        self.summary = {
            "job_id": self.path.name,
            "pipeline": self._pipeline,
            "directory": report.directory,
            "device": self._device,
            "board": self.board,
            "statistics": asdict(statistics),
            "interval_seconds": self.interval,
            "failed_runs": self._failed,
            "tests": self.tests,
        }
        _write(self.path / "report.json", self.summary)
        self._text = self._page(statistics, folder.name, report)
        _replace(self.path / "report.md", self._text)

    @property
    def tests(self) -> dict[str, dict]:
        """The results of each test in all finished runs, as in report.json."""
        return {name: asdict(test) for name, test in self._tests.items()}

    def _read_tests(self, folder: Path) -> None:
        self.captures = []
        for test in read_tests(folder):
            self._tests.setdefault(test.name, TestStatistics()).add(test)
            self.captures += [(f"{test.name}: {title}", path) for title, path in test.captures if path.is_file()]
        known = {path for _, path in self.captures}
        others = [path for path in sorted(folder.rglob("*.svg")) if path not in known]
        self.captures += [(path.stem, path) for path in others]

    def progress(self, folder: Path) -> str:
        """Return for example "run-037 of 100, 2 failed"."""
        text = folder.name
        if self.planned and self.planned > 1:
            text += f" of {self.planned}"
        return text + (f", {len(self._failed)} failed" if self._failed else "")

    def add_summary(self, model: str, summary: str) -> None:
        """Keep what the local LLM wrote in the report for people, marked as unverified."""
        if self.path is None or not self._text:
            return
        quoted = "\n".join(f"> {line}".rstrip() for line in summary.splitlines())
        title = f"## Summary by {model} (local LLM, unverified)"
        _replace(self.path / "report.md", f"{self._text}\n{title}\n\n{quoted}\n")

    def _page(self, statistics: Statistics, last: str, report: "PipelineReport") -> str:
        """Return the report for people as Markdown."""
        lines = [
            f"# {self._pipeline}: {self.board}",
            "",
            "| | |",
            "|---|---|",
            f"| **Result** | {describe_statistics(statistics)} |",
            f"| Pause between runs | {describe_interval(self.interval)} |",
            f"| Job | {self.path.name} |",
            f"| Directory | {_code(report.directory)} |",
        ]
        if self._failures:
            lines += ["", "## Failures", "", "| Run | Step | Reason | First error or warning | Log |", "|---|---|---|---|---|"]
            for name, failed in self._failures:
                for step in failed.steps:
                    if step.status == "failed":
                        issue = _code(step.issues[0].text) if step.issues else ""
                        log = f"[log]({_link(self.path, step.log)})" if step.log else ""
                        lines.append(f"| {name} | {step.stage}.{step.name} | {_code(step.failure)} | {issue} | {log} |")
            if len(self._failed) > len(self._failures):
                lines += ["", f"Only the first {len(self._failures)} of {len(self._failed)} failed runs are listed."]
        lines += test_table(self.tests)
        lines += ["", f"## Last Run: {last}", "", "| Step | Result | Pause before | Seconds | Values |", "|---|---|---|---|---|"]
        for step in report.steps:
            values = ", ".join(f"{name} = {value:g}" for name, value in step.values.items())
            lines.append(f"| {step.stage}.{step.name} | {step.status} | {step.pause_seconds:g} | {step.seconds:g} | {values} |")
        if self.captures:
            lines += ["", f"## Captures: {last}"]
        for title, path in self.captures[:MAX_CAPTURES]:
            title = re.sub(r"[\[\]\n|`]", " ", title)
            lines += ["", f"**{title}**", "", f"![{title}]({_link(self.path, str(path))})"]
        return "\n".join(lines) + "\n"


def describe_interval(seconds: float) -> str:
    return f"{seconds:g} s" if seconds else "none, as fast as possible"


def redact(text: str) -> str:
    """Hide what identifies this server. Issues and branches of a public repository are public."""
    text = text.replace(str(Path.home()), "~")
    for name, shown in ((getpass.getuser(), "<user>"), (socket.gethostname(), "<server>")):
        text = re.sub(rf"\b{re.escape(name)}\b", shown, text)
    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<address>", text)
    text = re.sub(r"\b[0-9A-Fa-f]{2}(?:([:-])[0-9A-Fa-f]{2})(?:\1[0-9A-Fa-f]{2}){4}\b", "<mac>", text)
    text = re.sub(r"(/dev/serial/by-id/)[^\s'\",;)]+", r"\1<adapter>", text)  # has the serial number
    return text.replace("```", "'''").replace("@", "@\u200b")  # do not end the code block or notify anyone


def _code(text: str) -> str:
    """Show text from a log as it is, inside a table."""
    text = " ".join(text.split())[:200].replace("`", "'").replace("|", "\\|")
    return f"`{text}`" if text else ""


def _link(folder: Path, log: str) -> str:
    return quote(os.path.relpath(log, folder))


def _write(path: Path, data: dict) -> None:
    _replace(path, json.dumps(data, indent=2) + "\n")


def _replace(path: Path, text: str) -> None:
    """Replace a file at once, so that nobody reads half of it."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
