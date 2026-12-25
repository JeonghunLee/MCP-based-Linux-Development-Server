"""Time estimates from the reports of earlier runs."""

import json

import pytest

from linux_dev_mcp.pipeline.pipeline import Issue, PipelineReport, StepReport
from linux_dev_mcp.pipeline.results import ResultFolder, estimate_end

SINCE = "2026-01-15T10:00:00+00:00"


@pytest.fixture
def add(tmp_path):
    def _add(*seconds, pipeline="ct", device="sim-1", directory="/p", passed=True, stopped=False, step="boot"):
        results = ResultFolder(pipeline, tmp_path, device)
        for value in seconds:
            folder = results.add_run()
            steps = [StepReport("build", "make", "passed", 1), StepReport("test", step, "passed", value - 1)]
            results.finish_run(folder, PipelineReport(1, pipeline, directory, str(folder), True, passed, steps, stopped))
        return results.path

    return _add


def test_estimate(add, tmp_path):
    add(10, 11, 12, 13)
    assert estimate_end(tmp_path, "ct", "/p", "sim-1", SINCE) is None  # too few
    add(60)
    result = estimate_end(tmp_path, "ct", "/p", "sim-1", SINCE)
    assert (result.runs, result.usual_seconds, result.slow_seconds) == (5, 12, 60)
    assert result.usual_end == "2026-01-15T10:00:12+00:00" and result.slow_end == "2026-01-15T10:01:00+00:00"


def test_only_the_same_work_counts(add, tmp_path):
    add(10, 10, 10, 10, 10)
    add(99, 99, passed=False)
    add(99, passed=False, stopped=True)
    add(99, 99, device="board-a")
    add(99, 99, directory="/other")
    add(99, 99, pipeline="ct-2")
    add(99, 99, pipeline="my-ct")
    broken = add(99)
    (broken / "report.json").write_text("{")
    assert estimate_end(tmp_path, "ct", "/p", "sim-1", SINCE).slow_seconds == 10
    assert estimate_end(tmp_path, "ct", "/p", None, SINCE) is None
    assert estimate_end(None, "ct", "/p", "sim-1", SINCE) is None


def test_changed_pipeline_and_latest_runs(add, tmp_path):
    old = add(*[90] * 40)
    old.rename(tmp_path / "20200101-000000-ct")
    add(*[10] * 29)
    assert (estimate := estimate_end(tmp_path, "ct", "/p", "sim-1", SINCE)).runs == 30 and estimate.usual_seconds == 10
    add(*[20] * 4, step="login")  # its steps are different, so the old runs do not count any more
    assert estimate_end(tmp_path, "ct", "/p", "sim-1", SINCE) is None


def test_page_for_people(tmp_path):
    results = ResultFolder("ct", tmp_path, "board-a", "HIL board-a")
    for number in range(52):
        folder = results.add_run()
        step = StepReport("test", "boot", "failed", 2, "a | b\n`c`", [Issue("error", 1, 1, "Kernel panic")], f"{folder}/logs/boot.log")
        passed = number == 51
        steps = [StepReport("test", "boot", "passed", 1, values={"voltage": 5.01})] if passed else [step]
        results.finish_run(folder, PipelineReport(1, "ct", "/p", str(folder), True, passed, steps))
    page = (results.path / "report.md").read_text()
    assert page.startswith("# ct: HIL board-a\n") and "51 of 52 runs failed" in page
    assert "| run-001 | test.boot | `a \\| b 'c'` | `Kernel panic` | [log](run-001/logs/boot.log) |" in page
    assert page.count("[log]") == 50 and "Only the first 50 of 51" in page
    assert "| test.boot | passed | 1 | voltage = 5.01 |" in page
    assert json.loads((results.path / "report.json").read_text())["board"] == "HIL board-a"


def test_progress(tmp_path):
    results = ResultFolder("ct", tmp_path)
    folder = results.add_run()
    assert results.progress(folder) == "run-001"
    results.planned = 100
    step = StepReport("test", "boot", "failed", 1, "x")
    results.finish_run(folder, PipelineReport(1, "ct", "/p", str(folder), True, False, [step]))
    assert results.progress(results.add_run()) == "run-002 of 100, 1 failed"


def test_stopped_run_is_not_counted(add):
    path = add(10)
    assert json.loads((path / "report.json").read_text())["statistics"]["runs"] == 1
    assert not (add(10, stopped=True, passed=False) / "report.json").exists()
