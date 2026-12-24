"""Repeat pipelines for GitHub issues that carry the label test:repeat.

Runs once and exits, so start it from cron or a systemd timer. Issue titles, bodies, and comments
are never read: anyone can write them. Labels, which need write access, select a configured pipeline.
"""

import getpass
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.config import (
    IssuesConfig,
    PipelineConfig,
    load_artifacts_dir,
    load_config,
    load_issues_config,
    load_local_llm_config,
    load_pipelines,
    select_worktree,
)
from linux_dev_mcp.local_llm import run_task
from linux_dev_mcp.pipeline import PipelineReport
from linux_dev_mcp.server import lock_for, locks, pipeline_runs

AGENT = "issue-runner"
REPEAT, RUNNING, PASSED, NEEDS_AGENT = "test:repeat", "test:running", "test:passed", "needs-agent"
PIPELINE_PREFIX = "pipeline:"
LOCAL_LLM = "local-llm"
LOCK_SECONDS = 3600
SUMMARY_TASK = (
    "Group these test failures by likely cause. For each group give the number of failures, "
    "the failing step, and the most telling line. At most 10 lines."
)


def gh(config: IssuesConfig, *arguments: str, text: str | None = None) -> str:
    if not shutil.which("gh"):
        raise ToolError("The GitHub CLI (gh) is not installed. See https://cli.github.com")
    try:
        result = subprocess.run(
            ["gh", *arguments, "--repo", config.repository], input=text or "", capture_output=True, text=True, timeout=60
        )
    except subprocess.TimeoutExpired:
        raise ToolError("gh did not finish in time.") from None
    if result.returncode:
        raise ToolError(f"gh {' '.join(arguments[:2])} failed: {result.stderr.strip()[-500:]}")
    return result.stdout


def select_pipeline(config: IssuesConfig, labels: set[str]) -> PipelineConfig:
    names = [label.removeprefix(PIPELINE_PREFIX) for label in labels if label.startswith(PIPELINE_PREFIX)]
    if len(names) != 1:
        raise ToolError(f"The issue needs exactly one label {PIPELINE_PREFIX}<name>.")
    pipelines = load_pipelines()
    if names[0] not in config.pipelines or names[0] not in pipelines:
        raise ToolError("The pipeline of this issue is not enabled for issues.")
    pipeline = pipelines[names[0]]
    return select_worktree(pipeline, config.worktree or None if "{worktree}" in str(pipeline.directory) else None)


def repeat_pipeline(pipeline: PipelineConfig, count: int, purpose: str) -> list[PipelineReport]:
    reports = []
    for _ in range(count):
        if pipeline.device:
            lock_for(pipeline.device, AGENT, purpose, LOCK_SECONDS)  # extends the lock
        run_id = pipeline_runs.start(pipeline, load_artifacts_dir())
        while not (report := pipeline_runs.report(run_id, 60)).finished:
            pass
        reports.append(report)
    return reports


def describe_failures(reports: list[PipelineReport]) -> str:
    failures: Counter[str] = Counter()
    for report in reports:
        for step in report.steps:
            if step.status == "failed":
                errors = [issue.text for issue in step.issues if issue.level == "error"][:5]
                failures[" | ".join([f"{step.stage}.{step.name}: {step.failure}", *errors])] += 1
    return "\n".join(f"{count}x {text}" for text, count in failures.most_common(30))


def summarize(failures: str) -> str:
    try:
        config = load_local_llm_config()
        answers = run_task(config, config.model, SUMMARY_TASK, [("failures", failures)]).answers
        return "\n\n".join(answer.answer for answer in answers)
    except ToolError as exc:
        return f"The local LLM gave no summary: {exc}"


def redact(text: str) -> str:
    """Hide what identifies this server. Issues of a public repository are public."""
    text = text.replace(str(Path.home()), "~")
    text = re.sub(rf"\b{re.escape(getpass.getuser())}\b", "<user>", text)
    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<address>", text)
    return text.replace("```", "'''").replace("@", "@\u200b")  # do not end the code block or notify anyone


def write_comment(pipeline: str, reports: list[PipelineReport]) -> str:
    failed = sum(not report.passed for report in reports)
    counts: dict[str, Counter[str]] = {}
    for report in reports:
        for step in report.steps:
            counts.setdefault(f"{step.stage}.{step.name}", Counter())[step.status] += 1
    lines = [
        f"Pipeline `{pipeline}`: {len(reports) - failed} of {len(reports)} runs passed "
        f"(failure rate {100 * failed / len(reports):.0f}%).",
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
        gh(config, "issue", "comment", str(number), "--body-file", "-", text=f"Not started. {exc}\n")
        gh(config, "issue", "edit", str(number), "--remove-label", REPEAT)
        return f"not started: {exc}"

    purpose = f"issue #{number}"
    if pipeline.device:
        try:
            lock_for(pipeline.device, AGENT, purpose, LOCK_SECONDS)
        except ToolError as exc:
            return f"waiting: {exc}"  # keeps the label, so the next start tries again
    result = NEEDS_AGENT
    try:
        gh(config, "issue", "edit", str(number), "--remove-label", REPEAT, "--add-label", RUNNING)
        try:
            reports = repeat_pipeline(pipeline, config.repeat, purpose)
            comment = write_comment(pipeline.name, reports)
            details = ""
            if failures := describe_failures(reports):
                details = f"\n## Failures\n\n```text\n{failures}\n```\n"
                if LOCAL_LLM in labels:
                    details += f"\n## Summary by the local LLM (unverified)\n\n```text\n{summarize(failures)}\n```\n"
            if artifacts := load_artifacts_dir():
                folder = artifacts / "reports"
                folder.mkdir(parents=True, exist_ok=True)
                name = f"{datetime.now():%Y%m%d-%H%M%S}-issue-{number}.md"
                (folder / name).write_text(comment + details, encoding="utf-8")
                comment += f"\nFull report: `artifacts/reports/{name}` on the development server.\n"
            if config.publish_details:
                comment += redact(details)[:50_000]
            if all(report.passed for report in reports):
                result = PASSED
        except (ToolError, OSError) as exc:
            comment = "The runs were interrupted. See the output of the issue runner on the development server.\n"
            print(f"#{number}: {exc}", file=sys.stderr)
        gh(config, "issue", "comment", str(number), "--body-file", "-", text=comment)
        gh(config, "issue", "edit", str(number), "--remove-label", RUNNING, "--add-label", result)
    finally:
        if pipeline.device:
            try:
                locks.release(pipeline.device)
            except ToolError:
                pass  # expired
    return result


def main() -> int:
    try:
        config = load_issues_config()
        # Only one runner at a time, even if cron starts the next one early.
        locks.acquire(AGENT, load_config().lock_dir / f"{AGENT}.lock", AGENT, "issues", 7 * 86400)
        output = gh(config, "issue", "list", "--label", REPEAT, "--state", "open", "--json", "number,labels")
        for issue in sorted(json.loads(output), key=lambda issue: issue["number"]):
            labels = {label["name"] for label in issue["labels"]}
            print(f"#{issue['number']}: {handle(config, issue['number'], labels)}", flush=True)
    except ToolError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
