"""Repeat pipelines for GitHub issues that carry the label test:repeat.

It reads and writes the issues with the official GitHub MCP. Runs once and exits, so start it from cron or a systemd timer. Issue titles, bodies, and comments
are never read: anyone can write them. Labels, which need write access, select a configured pipeline.
"""

import getpass
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import (
    IssuesConfig,
    PipelineConfig,
    load_issues_config,
    load_local_llm_config,
    load_pipelines,
    load_result_dir,
    select_worktree,
)
from main_mcp.process_name import show_command
from pipeline_runner import github
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.results import describe_statistics, measure
from sub_mcp.boards.devices import lock_for, locks, pipeline_runs
from sub_mcp.local_llm.work import describe_problems, summarize
from sub_mcp.local_llm.work_queue import ticket

AGENT = "issue-runner"
REPEAT, RUNNING, PASSED, NEEDS_AGENT = "test:repeat", "test:running", "test:passed", "needs-agent"
PIPELINE_PREFIX = "pipeline:"
LOCAL_LLM = "local-llm"
LOCK_SECONDS = 3600


def open_issues(config: IssuesConfig) -> list[tuple[int, set[str]]]:
    """Return the issues to test and their labels. Their text is not even asked for."""
    answer = github.call(
        "list_issues", config.repository, state="OPEN", labels=[REPEAT], fields=["number", "labels"], perPage=100
    )
    issues = [(int(issue["number"]), set(issue.get("labels", []))) for issue in answer["issues"]]
    return sorted((number, labels) for number, labels in issues if REPEAT in labels)


def comment(config: IssuesConfig, number: int, text: str) -> None:
    github.call("add_issue_comment", config.repository, issue_number=number, body=text)


def change_labels(config: IssuesConfig, number: int, remove: str, add: str = "") -> None:
    """The GitHub MCP sets all labels at once, so read them again: someone may have changed them during the runs."""
    answer = github.call("issue_read", config.repository, method="get_labels", issue_number=number)
    labels = {label["name"] for label in answer["labels"]} - {remove} | ({add} if add else set())
    github.call("issue_write", config.repository, method="update", issue_number=number, labels=sorted(labels))


def select_pipeline(config: IssuesConfig, labels: set[str]) -> PipelineConfig:
    names = [label.removeprefix(PIPELINE_PREFIX) for label in labels if label.startswith(PIPELINE_PREFIX)]
    if len(names) != 1:
        raise ToolError(f"The issue needs exactly one label {PIPELINE_PREFIX}<name>.")
    pipelines, _ = load_pipelines()
    if names[0] not in config.pipelines or names[0] not in pipelines:
        raise ToolError("The pipeline of this issue is not enabled for issues.")
    pipeline = pipelines[names[0]]
    return select_worktree(pipeline, config.worktree or None if "{worktree}" in str(pipeline.directory) else None)


def repeat_pipeline(pipeline: PipelineConfig, count: int, purpose: str) -> list[PipelineReport]:
    reports, results = [], pipeline_runs.result_folder(pipeline, load_result_dir())
    results.planned = count
    for _ in range(count):
        if pipeline.device:
            lock_for(pipeline.device, AGENT, purpose, LOCK_SECONDS)  # extends the lock
        run_id = pipeline_runs.start(pipeline, results)
        while not (report := pipeline_runs.report(run_id, 60)).finished:
            pass
        reports.append(report)
    return reports


def summarize_issue(number: int, failures: str) -> str:
    try:
        config = load_local_llm_config()
        with ticket(config, AGENT, f"Summarize the failures of issue #{number}", "low") as job:
            summary = summarize(job, config, failures)
            job.add("Summary", summary)
            return summary
    except ToolError as exc:
        return f"The local LLM gave no summary: {exc}"


def redact(text: str) -> str:
    """Hide what identifies this server. Issues of a public repository are public."""
    text = text.replace(str(Path.home()), "~")
    text = re.sub(rf"\b{re.escape(getpass.getuser())}\b", "<user>", text)
    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<address>", text)
    return text.replace("```", "'''").replace("@", "@\u200b")  # do not end the code block or notify anyone


def write_comment(pipeline: str, reports: list[PipelineReport]) -> str:
    counts: dict[str, Counter[str]] = {}
    for report in reports:
        for step in report.steps:
            counts.setdefault(f"{step.stage}.{step.name}", Counter())[step.status] += 1
    lines = [
        f"Pipeline `{pipeline}`: {describe_statistics(measure(reports))}.",
        "",
        "| Step | Passed | Failed | Skipped |",
        "|---|---|---|---|",
        *(f"| `{name}` | {count['passed']} | {count['failed']} | {count['skipped']} |" for name, count in counts.items()),
    ]
    return "\n".join(lines) + "\n"


def handle(config: IssuesConfig, number: int, labels: set[str]) -> str:
    try:
        pipeline = select_pipeline(config, labels)
    except ToolError as exc:
        comment(config, number, f"Not started. {exc}\n")
        change_labels(config, number, REPEAT)
        return f"not started: {exc}"

    purpose = f"issue #{number}"
    if pipeline.device:
        try:
            lock_for(pipeline.device, AGENT, purpose, LOCK_SECONDS)
        except ToolError as exc:
            return f"waiting: {exc}"  # keeps the label, so the next start tries again
    result = NEEDS_AGENT
    try:
        change_labels(config, number, REPEAT, RUNNING)
        try:
            reports = repeat_pipeline(pipeline, config.repeat, purpose)
            text = write_comment(pipeline.name, reports)
            details = ""
            if failures := describe_problems(reports):
                details = f"\n## Failures\n\n```text\n{failures}\n```\n"
                if LOCAL_LLM in labels:
                    summary = summarize_issue(number, failures)
                    details += f"\n## Summary by the local LLM (unverified)\n\n```text\n{summary}\n```\n"
            if results := load_result_dir():
                folder = results / "reports"
                folder.mkdir(parents=True, exist_ok=True)
                name = f"{datetime.now():%Y%m%d-%H%M%S}-issue-{number}.md"
                (folder / name).write_text(text + details, encoding="utf-8")
                text += f"\nFull report: `result/reports/{name}` on the development server.\n"
            if config.publish_details:
                text += redact(details)[:50_000]
            if all(report.passed for report in reports):
                result = PASSED
        except (ToolError, OSError) as exc:
            text = "The runs were interrupted. See the output of the issue runner on the development server.\n"
            print(f"#{number}: {exc}", file=sys.stderr)
        comment(config, number, text)
        change_labels(config, number, RUNNING, result)
    finally:
        if pipeline.device:
            try:
                locks.release(pipeline.device)
            except ToolError:
                pass  # expired
    return result


def main() -> int:
    show_command()
    try:
        config = load_issues_config()
        # Only one runner at a time, even if cron starts the next one early.
        locks.acquire(f"runner/{AGENT}", AGENT, "issues", 7 * 86400)
        for number, labels in open_issues(config):
            print(f"#{number}: {handle(config, number, labels)}", flush=True)
    except ToolError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
