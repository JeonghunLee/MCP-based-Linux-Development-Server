"""Repeat tests or pipelines for GitHub issues that carry the label test:repeat.

It reads and writes the issues with the official GitHub MCP. Runs once and exits, so start it from cron or a systemd
timer. Issue titles, bodies, and comments are never read: anyone can write them. Labels, which need write access,
select a test, or a configured pipeline.
"""

import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import (
    FIXTURE_MODES,
    IssuesConfig,
    PipelineConfig,
    has_db_branch,
    load_db_branch_config,
    load_issues_config,
    load_local_llm_config,
    load_pipeline,
    load_pipelines,
    load_result_dir,
    load_tests,
    select_test,
    select_worktree,
)
from main_mcp.locks import DeviceBusy, when_free
from main_mcp.process_name import show_command
from pipeline_runner import db_branch, github
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.results import ResultFolder, describe_interval, describe_statistics, measure, redact
from pipeline_runner.test_results import summary_table
from sub_mcp.boards.devices import lock_for, locks, pipeline_runs, tested_hardware
from sub_mcp.local_llm.work import describe_problems, summarize
from sub_mcp.local_llm.work_queue import ticket

AGENT = "issue-runner"
REPEAT, RUNNING, PASSED, NEEDS_AGENT = "test:repeat", "test:running", "test:passed", "needs-agent"
PIPELINE_PREFIX, TEST_PREFIX, MODE_PREFIX, REPEAT_PREFIX = "pipeline:", "id:", "mode:", "repeat:"
SERVER_PREFIX = "server:"  # without it, any server can take the issue
INTERVAL_PREFIX, MOST_INTERVAL = "interval:", 60  # seconds; the runner does nothing else meanwhile
LOCAL_LLM = "local-llm"
LOCK_SECONDS = 3600
WAIT_SECONDS = 600  # for a device that is in use; then the issue waits for the next start
MOST_LINES = 200  # of the table of tests in a comment; the result page has all


@dataclass
class Links:
    """Where the result of a job can be read. Empty without [db_branch]."""

    page: str = ""
    index: str = ""
    address: str = ""  # on the db branch
    server: str = ""
    result: str = ""  # the item "Result page": the link, or why there is none
    captures: list[tuple[str, str]] = field(default_factory=list)  # titles and addresses of the pictures


@dataclass
class Times:
    """When a request came in, and what the server did when."""

    received: datetime | None  # the last change of the issue: normally the label test:repeat
    started: datetime
    tested: datetime
    answered: datetime

    def table(self) -> list[str]:
        stages = [("Waiting for the server", self.received, self.started), ("Runs", self.started, self.tested),
                  ("Report and result page", self.tested, self.answered)]  # fmt: skip
        stages = [stage for stage in stages if stage[1]]
        lines = ["## Request Latency", "", "| Stage | Start | Duration |", "|---|---|---|"]
        lines += [f"| {name} | {_time(start)} | {_duration(end - start)} |" for name, start, end in stages]
        return [*lines, f"| **Total** | | **{_duration(self.answered - stages[0][1])}** |"]


def open_issues(config: IssuesConfig) -> list[tuple[int, set[str], datetime | None]]:
    """Return the issues to test, their labels, and when they were changed. Their text is not even asked for."""
    answer = github.call(
        "list_issues", config.repository, state="OPEN", labels=[REPEAT], fields=["number", "labels", "updated_at"], perPage=100
    )
    issues = [(int(issue["number"]), set(issue.get("labels", [])), _moment(issue.get("updated_at"))) for issue in answer["issues"]]
    return sorted((issue for issue in issues if REPEAT in issue[1]), key=lambda issue: issue[0])


def _moment(text: object) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(text)).astimezone()
    except ValueError:
        return None
    return min(moment, datetime.now().astimezone())  # the clocks can differ


def comment(config: IssuesConfig, number: int, text: str) -> None:
    github.call("add_issue_comment", config.repository, issue_number=number, body=text)


def change_labels(config: IssuesConfig, number: int, remove: str, add: str = "") -> None:
    """The GitHub MCP sets all labels at once, so read them again: someone may have changed them during the runs."""
    answer = github.call("issue_read", config.repository, method="get_labels", issue_number=number)
    labels = {label["name"] for label in answer["labels"]} - {remove} | ({add} if add else set())
    github.call("issue_write", config.repository, method="update", issue_number=number, labels=sorted(labels))


def is_for_this_server(labels: set[str]) -> bool:
    """An issue can name its server. Every other server leaves it alone: it neither answers nor changes a label."""
    wanted = {label.removeprefix(SERVER_PREFIX).casefold() for label in labels if label.startswith(SERVER_PREFIX)}
    if not wanted:
        return True
    try:
        return load_db_branch_config().server.casefold() in wanted
    except ToolError:
        return False  # a server without a name


def select_pipeline(config: IssuesConfig, labels: set[str]) -> PipelineConfig:
    """Return what the labels ask for: a pipeline, or only a test. Tests without hardware need no entry in the settings."""
    if len([label for label in labels if label.startswith(SERVER_PREFIX)]) > 1:
        raise ToolError(f"The issue can have only one label {SERVER_PREFIX}<name>.")
    names, tests, modes = (
        [label.removeprefix(prefix) for label in labels if label.startswith(prefix)]
        for prefix in (PIPELINE_PREFIX, TEST_PREFIX, MODE_PREFIX)
    )
    if len(tests) > 1 or len(modes) > 1:
        raise ToolError(f"The issue can have only one label {TEST_PREFIX}<Test ID> and one {MODE_PREFIX}<mock or hil>.")
    if modes and modes[0] not in FIXTURE_MODES:
        raise ToolError(f"The label {MODE_PREFIX}<mode> must be {' or '.join(MODE_PREFIX + mode for mode in FIXTURE_MODES)}.")
    if modes == ["hil"] and not config.hil:
        raise ToolError("Tests with real hardware are not enabled for issues on this server.")
    if not names and tests:  # only tests: a single job, which needs no pipeline
        return load_tests(tests[0], modes[0] if modes else "mock")
    if len(names) != 1:
        raise ToolError(f"The issue needs one label {TEST_PREFIX}<Test ID> for a test, or {PIPELINE_PREFIX}<name> for a pipeline.")
    pipelines, _ = load_pipelines()
    if names[0] not in config.pipelines or names[0] not in pipelines:
        raise ToolError("The pipeline of this issue is not enabled for issues.")
    pipeline = select_test(load_pipeline(names[0]), *(value[0] if value else None for value in (tests, modes)))
    return select_worktree(pipeline, config.worktree or None if "{worktree}" in str(pipeline.directory) else None)


def select_repeat(config: IssuesConfig, labels: set[str]) -> int:
    numbers = [label.removeprefix(REPEAT_PREFIX) for label in labels if label.startswith(REPEAT_PREFIX)]
    if not numbers:
        return config.repeat
    if len(numbers) > 1 or not re.fullmatch(r"[1-9]\d{0,3}", numbers[0]) or int(numbers[0]) > config.most_repeats:
        raise ToolError(f"The issue can have one label {REPEAT_PREFIX}<number>, up to {config.most_repeats}.")
    return int(numbers[0])


def select_interval(labels: set[str]) -> int:
    """Return the pause between two runs in seconds: 0 without a label."""
    numbers = [label.removeprefix(INTERVAL_PREFIX) for label in labels if label.startswith(INTERVAL_PREFIX)]
    if not numbers:
        return 0
    if len(numbers) > 1 or not re.fullmatch(r"0|[1-9]\d?", numbers[0]) or int(numbers[0]) > MOST_INTERVAL:
        raise ToolError(f"The issue can have one label {INTERVAL_PREFIX}<seconds>, up to {MOST_INTERVAL}.")
    return int(numbers[0])


def repeat_pipeline(pipeline: PipelineConfig, count: int, purpose: str, interval: int = 0) -> tuple[list[PipelineReport], ResultFolder]:
    reports, results = [], pipeline_runs.result_folder(pipeline, load_result_dir())
    results.planned, results.interval = count, interval
    for number in range(count):
        if number:
            time.sleep(interval)
        if pipeline.device:
            lock_for(pipeline.device, AGENT, purpose, LOCK_SECONDS)  # extends the lock
        run_id = when_free(lambda: pipeline_runs.start(pipeline, results), WAIT_SECONDS)
        while not (report := pipeline_runs.report(run_id, 60)).finished:
            pass
        reports.append(report)
    return reports, results


def summarize_issue(number: int, failures: str) -> str:
    try:
        config = load_local_llm_config()
        with ticket(config, AGENT, f"Summarize the failures of issue #{number}", "low") as job:
            summary = summarize(job, config, failures)
            job.add("Summary", summary)
            return summary
    except ToolError as exc:
        return f"The local LLM gave no summary: {exc}"


def _time(moment: datetime) -> str:
    zone = f"{moment:%z}"
    return f"{moment:%Y-%m-%d %H:%M:%S} (UTC{zone[:3]}:{zone[3:]})"


def _duration(time: timedelta) -> str:
    minutes, seconds = divmod(round(max(0, time.total_seconds())), 60)
    hours, minutes = divmod(minutes, 60)
    return " ".join(f"{value} {unit}" for value, unit in ((hours, "h"), (minutes, "min"), (seconds, "s")) if value) or "0 s"


def write_comment(pipeline: PipelineConfig, job: ResultFolder, reports: list[PipelineReport], times: Times, links: Links) -> str:
    """Return the answer to an issue: the result, the links to its pages, and the counts of each step."""
    counts: dict[str, Counter[str]] = {}
    for report in reports:
        for step in report.steps:
            counts.setdefault(f"{step.stage}.{step.name}", Counter())[step.status] += 1
    lines = [f"# Test Result: {sum(report.passed for report in reports)} of {len(reports)} runs passed", ""]
    if links.index:
        lines += [f"Go to the [Test Results Index]({links.index})", ""]
    lines += [*times.table(), "", "## Test Summary", ""]
    known: dict[str, dict[str, str]] = {}
    if job.tests:
        known = db_branch.describe_tests(job.tests)
        tests = {name: test | known[name] for name, test in job.tests.items()}
        lines += [*(redact(line) for line in summary_table(tests, links.page or None)[:MOST_LINES]), ""]
    if pipeline.kind == "pipeline":
        lines += ["| Step | Passed | Failed | Skipped |", "|---|---|---|---|"]
        lines += [f"| `{name}` | {count['passed']} | {count['failed']} | {count['skipped']} |" for name, count in counts.items()]
        lines.append("")
    target_board, equipment = tested_hardware(pipeline)
    lines += [
        "### Test envs",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| Pipeline ID | {f'`{pipeline.name}`' if pipeline.kind == 'pipeline' else '-'} |",
        *([f"| Test ID | {test} |"] if (test := pipeline.variables.get("TEST_ID")) else []),
        *([f"| Fixture Mode | {mode} |"] if (mode := pipeline.variables.get("FIXTURE_MODE")) else []),
        f"| **Target Board** | {target_board} |",
        f"| Equipment | {equipment} |",
        *([f"| Server | {links.server} |"] if links.server else []),
        f"| Failure rate | {describe_statistics(measure(reports))} |",
        f"| Pause between runs | {describe_interval(job.interval)} |",
        *([f"| Result page | {links.result} |"] if links.result else []),
        *([f"| DB Branch | [report on GitHub]({links.address}) |"] if links.address else []),
    ]
    if links.captures:
        lines += ["", "### Captures", ""]
    groups: dict[str, list[tuple[str, str]]] = {}
    for title, address in links.captures:
        name, _, part = title.rpartition(": ")
        groups.setdefault(name or part, []).append((part, address))
    for name, pictures in groups.items():
        lines += [f"<details><summary>{name}</summary>", ""]
        if text := known.get(name, {}).get("why"):
            lines += [f"{db_branch.WHY} {text}", ""]
        if text := known.get(name, {}).get("picture"):
            lines += [f"{db_branch.PICTURE} {text}", ""]
        if text := known.get(name, {}).get("sources"):
            lines += [f"**Sources:** {text}", ""]
        for title, address in pictures:
            lines += [f"**{title}**", "", f"![{title}]({address})", ""]
        lines.append("</details>")
    return "\n".join(lines) + "\n"


def link_result(pipeline: PipelineConfig, job: ResultFolder, reports: list[PipelineReport], number: int) -> Links:
    """Publish the report on the db branch, and wait until the site shows it."""
    if not has_db_branch():
        return Links()
    try:
        settings = load_db_branch_config()
        published = db_branch.publish(pipeline, job, reports, issue=number)
    except Exception as exc:  # the result of the runs is more important
        print(f"#{number}: No report on GitHub: {exc}", file=sys.stderr)
        return Links(result="not published, see the output of the issue runner on the server")
    links = Links(address=published.address, server=settings.server, captures=published.captures)
    if settings.site:
        links.index = f"{settings.site}/tests/index.html"
    if db_branch.wait_for_page(published):
        links.page = published.page
        links.result = f"[{job.path.name}]({published.page})"
    elif published.page:
        print(f"#{number}: {published.problem or 'The result page is not available yet.'}", file=sys.stderr)
        links.result = "not available yet, see the report on GitHub"
    return links


def release(pipeline: PipelineConfig) -> None:
    if pipeline.device and locks.held(pipeline.device):
        try:
            locks.release(pipeline.device)
        except ToolError:
            pass  # expired


def handle(config: IssuesConfig, number: int, labels: set[str], received: datetime | None = None) -> str:
    try:
        pipeline, repeat, interval = select_pipeline(config, labels), select_repeat(config, labels), select_interval(labels)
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
            started = datetime.now().astimezone()
            reports, job = repeat_pipeline(pipeline, repeat, purpose, interval)
            release(pipeline)  # the board is not needed for the report
            tested = datetime.now().astimezone()
            links = link_result(pipeline, job, reports, number)
            times = Times(received, started, tested, datetime.now().astimezone())
            text = write_comment(pipeline, job, reports, times, links)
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
        except DeviceBusy as exc:
            change_labels(config, number, RUNNING, REPEAT)
            return f"waiting: {exc}"
        except (ToolError, OSError) as exc:
            text = "The runs were interrupted. See the output of the issue runner on the development server.\n"
            print(f"#{number}: {exc}", file=sys.stderr)
        comment(config, number, text)
        change_labels(config, number, RUNNING, result)
    finally:
        release(pipeline)
    return result


def main() -> int:
    show_command()
    try:
        config = load_issues_config()
        # Only one runner at a time, even if cron starts the next one early.
        locks.acquire(f"runner/{AGENT}", AGENT, "issues", 7 * 86400)
        for number, labels, received in open_issues(config):
            if not is_for_this_server(labels):
                continue
            print(f"#{number}: {handle(config, number, labels, received)}", flush=True)
    except ToolError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
