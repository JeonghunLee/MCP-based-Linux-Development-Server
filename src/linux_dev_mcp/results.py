"""Failure rates, and the folder in which the runs of a pipeline keep their logs and reports."""

import json
import math
import os
from collections import Counter
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from mcp.server.mcpserver.exceptions import ToolError

if TYPE_CHECKING:
    from linux_dev_mcp.pipeline import PipelineReport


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


class ResultFolder:
    """<results>/<job_id> with one folder for each run, and the statistics of all of them in report.json."""

    def __init__(self, pipeline: str, results: Path) -> None:
        self._pipeline, self._results = pipeline, results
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
        """Save the report of a run and update the statistics."""
        self._finished += 1
        self._steps.update(failed_steps(report))
        if not report.passed:
            self._failed.append(folder.name)
        summary = {
            "job_id": self.path.name,
            "pipeline": self._pipeline,
            "directory": report.directory,
            "statistics": asdict(estimate(self._finished, len(self._failed), self._steps)),
            "failed_runs": self._failed,
        }
        reports = folder / "reports"
        reports.mkdir(exist_ok=True)
        _write(reports / "report.json", asdict(report))
        _write(self.path / "report.json", summary)


def _write(path: Path, data: dict) -> None:
    """Replace a file at once, so that nobody reads half of it."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
