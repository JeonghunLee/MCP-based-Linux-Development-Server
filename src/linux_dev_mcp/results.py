"""Failure rates, and the folder in which the runs of a pipeline keep their logs and reports."""

import json
import math
import os
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from statistics import median
from pathlib import Path
from typing import TYPE_CHECKING

from mcp.server.mcpserver.exceptions import ToolError

if TYPE_CHECKING:
    from linux_dev_mcp.pipeline import PipelineReport

MIN_RUNS = 5  # with fewer runs, an estimate would be a guess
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

    def __init__(self, pipeline: str, results: Path, device: str | None = None) -> None:
        self._pipeline, self._results, self._device = pipeline, results, device
        self._started = 0
        self._finished = 0
        self._failed: list[str] = []
        self._steps: Counter[str] = Counter()
        self.path: Path | None = None  # created by the first run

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
        summary = {
            "job_id": self.path.name,
            "pipeline": self._pipeline,
            "directory": report.directory,
            "device": self._device,
            "statistics": asdict(estimate(self._finished, len(self._failed), self._steps)),
            "failed_runs": self._failed,
        }
        _write(self.path / "report.json", summary)


def _write(path: Path, data: dict) -> None:
    """Replace a file at once, so that nobody reads half of it."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
