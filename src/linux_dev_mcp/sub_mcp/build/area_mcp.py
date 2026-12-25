"""The Build MCP and the Profiling MCP: single jobs that need no board, each area in a process of its own.

The Main MCP starts such a process with the first request and keeps its queues. area_job() is the side of the client.
"""

import os
import sys
import threading
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.config import PipelineConfig, load_pipeline, load_result_dir, select_worktree
from linux_dev_mcp.main_mcp.locks import main_client
from linux_dev_mcp.main_mcp.mcp_status import BUILD, SINGLE_BUILD
from linux_dev_mcp.main_mcp.sub_mcp import ask, serve
from linux_dev_mcp.pipeline.pipeline import Issue, PipelineReport, PipelineRuns, StepReport
from linux_dev_mcp.sub_mcp.boards.devices import JOB_LOCK_SECONDS, PipelineActions, locks, run_name
from linux_dev_mcp.sub_mcp.profiling.profiler import largest_processes, profile_process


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
    config = select_worktree(load_pipeline(pipeline), worktree)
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


def _cpu(pid: int, seconds: int) -> list[dict]:
    return [asdict(entry) for entry in profile_process(pid, seconds)]


def _memory(limit: int) -> list[dict]:
    return [asdict(entry) for entry in largest_processes(limit)]


ACTIONS: dict[str, dict[str, Callable]] = {
    "build": {"build": _build},
    "profiling": {"cpu": _cpu, "memory": _memory},
}


def area_job(area: str, action: str, **arguments: object) -> Any:
    """Let the Sub MCP of an area do a job. Other accounts than that of the Main MCP work in their own process."""
    if not main_client().same_account():
        return ACTIONS[area][action](**arguments)
    response = ask({"area": area}, {"action": action, "arguments": arguments})
    if response is None:
        raise ToolError(f"The {area.capitalize()} MCP ended during this job. Start it again.")
    if "error" in response:
        raise ToolError(response["error"])
    return response["result"]


def build(pipeline: str, worktree: str | None, agent: str) -> PipelineReport:
    search_path = os.environ.get("PATH", os.defpath)
    report = area_job("build", "build", pipeline=pipeline, worktree=worktree, agent=agent, search_path=search_path)
    steps = [StepReport(**step | {"issues": [Issue(**issue) for issue in step["issues"]]}) for step in report["steps"]]
    return PipelineReport(**report | {"steps": steps})


def main() -> int:
    path, area = Path(sys.argv[1]), sys.argv[2]

    def work(body: dict) -> dict:
        return {"result": ACTIONS[area][body["action"]](**body["arguments"])}

    return serve(path, work, _stop, _end)


if __name__ == "__main__":
    sys.exit(main())
