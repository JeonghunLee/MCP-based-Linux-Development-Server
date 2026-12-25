"""Work that the local LLM does for the lead agent: run a pipeline, collect the logs, and manage Git.

Programs do each step, and the model only writes the texts: the log summary and the commit message.
So a wrong answer of a small model cannot start a wrong command.
"""

import re
from collections import Counter
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.config import LocalLlmConfig
from linux_dev_mcp.pipeline.pipeline import PipelineReport
from linux_dev_mcp.pipeline.results import ResultFolder, Statistics, describe_statistics, measure
from linux_dev_mcp.sub_mcp.build.build_state import SameBuild
from linux_dev_mcp.sub_mcp.local_llm.local_llm import run_task
from linux_dev_mcp.sub_mcp.local_llm.pull_request import TITLE, git
from linux_dev_mcp.sub_mcp.local_llm.work_queue import Ticket

SUMMARY_TASK = (
    "Group these errors and warnings by likely cause. For each group give the count, "
    "the step, and the most telling line. At most 10 lines."
)
COMMIT_TASK = (
    "Write the commit message for this change. Reply with one line in the form <type>: <summary>, "
    "at most 70 characters. <type> is one of feat, fix, docs, refactor, test, chore."
)
SECRET_FILES = re.compile(r"\.env(\..*)?|id_(rsa|dsa|ecdsa|ed25519)|.*\.(pem|key|p12|pfx)|credentials.*", re.IGNORECASE)


@dataclass
class WorkResult:
    passed: bool  # every run passed
    statistics: Statistics
    stopped_early: str  # why fewer runs were made than requested
    report: PipelineReport  # of the last failed run, or else of the last run
    summary: str  # of errors and warnings, by the local LLM; unverified
    commit: str | None
    commit_message: str | None
    pushed_branch: str | None
    git_error: str  # why the commit or push was not made


def describe_problems(reports: list[PipelineReport], warnings: bool = False) -> str:
    """List failed steps with their errors, and warnings if wanted, each different text once."""
    problems: Counter[str] = Counter()
    for report in reports:
        for step in report.steps:
            name = f"{step.stage}.{step.name}"
            if step.status == "failed" or step.stage == "diagnose":
                errors = [issue.text for issue in step.issues if issue.level == "error"][:5]
                problems[" | ".join([f"{name}: {step.failure}", *errors])] += 1
            if warnings:
                for issue in step.issues[:20]:
                    if issue.level == "warning":
                        problems[f"{name}: {issue.text}"] += issue.count
    return "\n".join(f"{count}x {text}" for text, count in problems.most_common(30))


def summarize(ticket: Ticket, config: LocalLlmConfig, problems: str) -> str:
    try:
        answers = run_task(ticket, config, config.model, SUMMARY_TASK, [("problems", problems)]).answers
        return "\n\n".join(answer.answer for answer in answers)
    except ToolError as exc:
        return f"The local LLM gave no summary: {exc}"


class GitWork:
    """The changes that a worktree has now. Files that the pipeline creates later are not committed."""

    def __init__(self, directory: Path) -> None:
        self._root = Path(git("rev-parse", "--show-toplevel", directory=directory))
        self.branch = git("branch", "--show-current", directory=self._root)
        if self.branch in ("", "main", "master"):
            raise ToolError(f"{self._root} is not on a work branch, so nothing can be committed there.")
        changed = git("diff", "--name-only", "--no-renames", "-z", "HEAD", directory=self._root)
        new = git("ls-files", "--others", "--exclude-standard", "-z", directory=self._root)
        self._files = [name for name in (changed + "\0" + new).split("\0") if name]
        for name in self._files:
            if SECRET_FILES.fullmatch(PurePosixPath(name).name):
                raise ToolError(f"{name} may hold a secret, so nothing is committed. Remove or ignore it first.")

    def commit(self, ticket: Ticket, config: LocalLlmConfig) -> tuple[str, str]:
        """Commit the files and return the commit and its message."""
        if not self._files:
            raise ToolError("There was nothing to commit.")
        git("add", "--", *self._files, directory=self._root)
        changes = git("diff", "--cached", "--stat=100", directory=self._root) + "\n\n"
        changes += git("diff", "--cached", "--unified=1", directory=self._root)
        message = ""
        try:
            changes = changes[: config.context_tokens // 2]
            answers = run_task(ticket, config, config.model, COMMIT_TASK, [("changes", changes)]).answers
            lines = [line.strip(" `*\"'") for answer in answers for line in answer.answer.splitlines()]
            message = next((line for line in lines if TITLE.fullmatch(line)), "")
        except ToolError:
            pass  # use the plain message
        if not message:
            message = f"chore: update {', '.join(self._files)[:60]}"
        git("commit", "-m", message, "-m", f"Commit message by {config.model} (local LLM).", directory=self._root)
        return git("rev-parse", "--short", "HEAD", directory=self._root), message

    def push(self) -> None:
        git("push", "--set-upstream", "origin", self.branch, directory=self._root)


def finish_work(
    ticket: Ticket,
    device: AbstractContextManager[None],
    run: Callable[[bool], PipelineReport],
    repeat: int,
    results: ResultFolder,
    build: SameBuild | None,
    config: LocalLlmConfig,
    changes: GitWork | None,
    push: bool,
) -> WorkResult:
    """Run the pipeline while holding the device (with build, only test again if nothing has changed), measure and summarize its failures, and commit if every run passed."""
    reports, stopped = [], ""
    with device:
        for _ in range(repeat):
            try:
                same_build = build is not None and build.check(bool(reports) and reports[-1].passed)
                reports.append(run(same_build))
            except ToolError as exc:
                if not reports:
                    raise
                stopped = str(exc)  # for example, the device lock has expired
                break
    statistics = measure(reports)
    report = next((report for report in reversed(reports) if not report.passed), reports[-1])
    problems = describe_problems(reports, warnings=True)
    steps = "\n".join(f"{step.stage}.{step.name}: {step.status}" for step in report.steps)
    ticket.add("Pipeline", f"{describe_statistics(statistics)}\n{steps}\n{problems}\n{stopped}".strip())
    result = WorkResult(
        not statistics.failed_runs and not stopped, statistics, stopped, report, "", None, None, None, ""
    )
    if problems:
        result.summary = summarize(ticket, config, problems)
    if result.summary:
        ticket.add("Summary", result.summary)
        try:
            results.add_summary(config.model, result.summary)
        except OSError:
            pass  # the agent still gets it
    if changes is None:
        return result
    if not result.passed:
        result.git_error = "Not every run passed, so nothing was committed."
        return result
    try:
        result.commit, result.commit_message = changes.commit(ticket, config)
        ticket.add("Commit", f"{result.commit} {result.commit_message}")
        if push:
            changes.push()
            result.pushed_branch = changes.branch
            ticket.add("Push", changes.branch)
    except ToolError as exc:
        result.git_error = str(exc)
        ticket.add("Git", result.git_error)
    return result
