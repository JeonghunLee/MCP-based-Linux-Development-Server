"""lnxdev-board-test: run one test of mcp/pytest or a group, once or repeatedly. It is a single job, not a pipeline.

Several steps one after another, such as build, flash, and test, are a pipeline: lnxdev-pipeline.
"""

import argparse
import sys
import threading
from dataclasses import dataclass, field

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import FIXTURE_MODES, PipelineConfig, load_result_dir, load_test_groups, load_tests, tests_folder
from main_mcp.locks import TURN_SECONDS, when_free
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.pipeline_cli import PASSED, add_run_arguments, run_config, start_command
from pipeline_runner.results import ResultFolder, describe_statistics, measure
from pipeline_runner.test_results import test_table
from sub_mcp.boards.devices import board_label, pipeline_runs
from sub_mcp.boards.known_tests import read_tests
from sub_mcp.local_llm.work import describe_problems


@dataclass
class TestResult:
    __test__ = False  # not for pytest

    job_id: int
    test_id: str
    board: str  # MOCK, or HIL with the instruments
    finished: bool
    planned_runs: int
    runs: int
    failed_runs: int
    statistics: str
    folder: str
    tests: list[str] = field(default_factory=list)  # one row for each test
    failures: str = ""  # what failed, how often, and the first errors
    stopped: str = ""  # why it ended early


class TestJobs:
    """The test jobs of one agent connection. They end with it."""

    __test__ = False

    def __init__(self) -> None:
        self._jobs: list[_Job] = []

    def start(self, config: PipelineConfig, repeat: int, interval: float = 0) -> int:
        self._jobs.append(_Job(config, repeat, interval))
        return len(self._jobs)

    def result(self, job_id: int, wait_seconds: float = 0) -> TestResult:
        job = self._find(job_id)
        job.thread.join(wait_seconds)
        return job.result(job_id)

    def stop(self, job_id: int) -> TestResult:
        job = self._find(job_id)
        job.stop()
        return self.result(job_id, 10)

    def _find(self, job_id: int) -> "_Job":
        if not 1 <= job_id <= len(self._jobs):
            raise ToolError(f"No test job {job_id} in this connection.")
        return self._jobs[job_id - 1]


class _Job:
    def __init__(self, config: PipelineConfig, repeat: int, interval: float) -> None:
        self._config, self._repeat, self._interval = config, repeat, interval
        self._results: ResultFolder = pipeline_runs.result_folder(config, load_result_dir())
        self._results.planned, self._results.interval = repeat, interval
        self._reports: list[PipelineReport] = []
        self._stopped, self._end = "", threading.Event()
        self._run_id = pipeline_runs.start(config, self._results)  # an instrument in use is reported at once
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def _work(self) -> None:
        while True:
            while not (report := pipeline_runs.report(self._run_id, 60)).finished:
                pass
            if report.stopped or self._end.is_set():
                self._stopped = "Stopped. A run that was not finished is not counted."
                return
            self._reports.append(report)
            if len(self._reports) == self._repeat:
                return
            if self._end.wait(self._interval):
                self._stopped = "Stopped between two runs."
                return
            try:
                self._run_id = when_free(
                    lambda: pipeline_runs.start(self._config, self._results), TURN_SECONDS, stopped=self._end.is_set
                )
            except ToolError as exc:
                self._stopped = "Stopped between two runs." if self._end.is_set() else str(exc)
                return

    def stop(self) -> None:
        if self.thread.is_alive():
            self._end.set()
            pipeline_runs.request_stop(self._run_id)

    def result(self, job_id: int) -> TestResult:
        reports = list(self._reports)
        return TestResult(
            job_id, self._config.variables["TEST_ID"], board_label(self._config), not self.thread.is_alive(), self._repeat,
            len(reports), sum(not report.passed for report in reports),
            describe_statistics(measure(reports)) if reports else "no run has ended yet", str(self._results.path or ""),
            [line for line in test_table(self._results.tests) if line] if reports else [],
            describe_problems(reports) if reports else "", self._stopped,
        )  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-board-test", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="show all tests and your own groups")
    command = commands.add_parser("run", help="run a test, a group such as CT-FTDI-*, or a group of your own in tests.toml")
    command.add_argument("test_id", nargs="?", default="CT-*", metavar="ID", help="without it, all tests")
    command.add_argument("--fixture-mode", choices=FIXTURE_MODES, default="mock", help="hil uses real hardware; mock is the default")
    add_run_arguments(command)
    arguments = parser.parse_args()

    def work() -> int:
        if arguments.action == "run":
            return run_config(load_tests(arguments.test_id, arguments.fixture_mode), arguments)
        for test in read_tests(tests_folder()):
            print(f"{test['test_id']:16} {'mock, hil' if test['hil'] else 'mock':10} {test['description']}")
        for name, tests in load_test_groups().items():
            print(f"{name:16} {'group':10} {', '.join(tests)}")
        return PASSED

    return start_command(work)


if __name__ == "__main__":
    sys.exit(main())
