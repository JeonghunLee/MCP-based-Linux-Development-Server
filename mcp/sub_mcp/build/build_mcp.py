"""The Build MCP: runs only the build steps of a pipeline.

The Main MCP starts this process with the first request and keeps its queues. build() is the side of the client.
"""

import os
import sys
import threading
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import PipelineConfig, load_pipeline, load_result_dir, select_worktree
from main_mcp.locks import main_client
from main_mcp.mcp_status import BUILD, SINGLE_BUILD
from main_mcp.sub_mcp import area_job, serve_area
from pipeline_runner.pipeline import Issue, PipelineReport, PipelineRuns, StepReport
from sub_mcp.boards.devices import JOB_LOCK_SECONDS, PipelineActions, locks, run_name


class _BuildActions(PipelineActions):
    """Registers a build like a run of its pipeline, so that both never work in the same directory at once."""

    def __init__(self, agent: str) -> None:
        self._agent = agent

    def reserve(self, config: PipelineConfig) -> Callable[[], None]:
        job, name = object(), run_name(config)
        locks.acquire(name, self._agent, SINGLE_BUILD, JOB_LOCK_SECONDS, job, [BUILD])
        return lambda: locks.release_job(name, job)


_builds: dict[int, tuple[PipelineRuns, int]] = {}  # the running build of each thread
_all_runs: list[PipelineRuns] = []  # they keep temporary results until this process ends


def build_config(pipeline: str, worktree: str | None) -> PipelineConfig:
    """Return only the build steps of a pipeline."""
    config = select_worktree(load_pipeline(pipeline, one_step=True), worktree)
    if config.script:
        raise ToolError(f"{pipeline} is a script, so its build cannot run alone. Use a pipeline that only builds.")
    if not config.build:
        raise ToolError(f"Pipeline {pipeline} has no build steps.")
    return replace(config, device=None, firmware=None, deploy=[], test=[], check=[])


def _build(pipeline: str, worktree: str | None, agent: str, search_path: str) -> dict:
    config = build_config(pipeline, worktree)
    # This process was started by a service. The toolchains are in the search path of the agent.
    steps = [replace(step, command=["/usr/bin/env", f"PATH={search_path}", *step.command]) for step in config.build]
    config = replace(config, build=steps)
    runs = PipelineRuns(_BuildActions(agent))
    # The name keeps builds out of the statistics of the whole pipeline.
    results = runs.result_folder(replace(config, name=f"{pipeline}-build"), load_result_dir())
    run_id = runs.start(config, results)
    _all_runs.append(runs)
    _builds[threading.get_ident()] = runs, run_id
    try:
        while not (report := runs.report(run_id, 60)).finished:
            pass
    finally:
        del _builds[threading.get_ident()]
    return asdict(report)


def _stop(thread: int) -> None:
    """The agent of a build is gone."""
    if build := _builds.get(thread):
        runs, run_id = build
        runs.request_stop(run_id)


def _end() -> None:
    for runs in _all_runs:
        runs.close()


ACTIONS = {"build": _build}


def build(pipeline: str, worktree: str | None, agent: str) -> PipelineReport:
    search_path = os.environ.get("PATH", os.defpath)
    report = area_job("build", ACTIONS, "build", pipeline=pipeline, worktree=worktree, agent=agent, search_path=search_path)
    steps = [StepReport(**step | {"issues": [Issue(**issue) for issue in step["issues"]]}) for step in report["steps"]]
    return PipelineReport(**report | {"steps": steps})


if __name__ == "__main__":
    sys.exit(serve_area(Path(sys.argv[1]), ACTIONS, _stop, _end))
