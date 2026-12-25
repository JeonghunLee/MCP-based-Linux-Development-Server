"""Publish the report of a pipeline on GitHub, on a branch that stores only test results: db_result_00, db_result_01, ...

Every server pushes its own files, so any browser shows the results of all servers without a connection to them. The
repository can be public: numbers and names of steps are published, but text from logs only with publish_details.
"""

import base64
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DbBranchConfig, PipelineConfig, load_db_branch_config
from pipeline_runner.github import read_token
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.results import ResultFolder, Statistics, describe_statistics, failed_steps, measure, redact
from pipeline_runner.test_results import test_table
from sub_mcp.local_llm.work import describe_problems

PLACE = "db-branch"  # in "report" of a pipeline
API = "https://api.github.com"
FOLDER = "docs/tests"  # as in AI-driven-CI-CT
MOST_REPORTS = 1000  # on one branch; then the next one starts, so that no branch grows without end
MOST_ROWS = 100  # in the overview of a branch
MOST_IMAGES, IMAGE_BYTES = 60, 1_000_000
ATTEMPTS = 6  # other servers may push at the same time
GIT_SECONDS = 120
PAGE_SECONDS = 420  # until GitHub has built the site again; it usually needs one or two minutes


@dataclass
class Published:
    address: str  # of the report on the branch
    page: str = ""  # of the MkDocs site, which shows it a little later; empty without a site
    problem: str = ""  # why the site is not built again


def publish(config: PipelineConfig, results: ResultFolder, reports: list[PipelineReport], summary: str = "") -> Published:
    """Push the report, and let GitHub build the site again."""
    if results.path is None or not (reports := [report for report in reports if not report.stopped]):
        raise ToolError("There is no finished run.")
    settings = load_db_branch_config()
    data = public_data(config, results, reports, settings.server)
    page = public_page(data)
    if settings.publish_details:
        if problems := describe_problems(reports, warnings=True):
            page += f"\n## Errors and Warnings\n\n{_block(redact(problems))}"
        if summary:
            page += f"\n## Summary by the Local LLM (unverified)\n\n{_block(redact(summary))}"
    images = [(title, path) for title, path in results.captures if path.stat().st_size <= IMAGE_BYTES][:MOST_IMAGES]
    for attempt in range(1, ATTEMPTS + 1):
        with tempfile.TemporaryDirectory(prefix="db-branch-") as folder:
            branch = _open(Path(folder), settings)
            _add(Path(folder), data, page, images, results.path)
            if _push(Path(folder), settings, branch, f"result: {settings.server} {data['job_id']}", attempt == ATTEMPTS):
                published = Published(
                    f"https://github.com/{settings.repository}/blob/{branch}/{FOLDER}/{settings.server}/{data['job_id']}.md"
                )
                if settings.site:
                    published.page = f"{settings.site}/tests/{settings.server}/{data['job_id']}.html"
                    published.problem = _build_site(settings.repository)
                return published
    raise AssertionError  # the last attempt returns or raises


def _build_site(repository: str) -> str:
    """Start the workflow github_pages.yaml, which adds the results of all db branches. Return why it did not start."""
    request = urllib.request.Request(
        f"{API}/repos/{repository}/dispatches",
        data=json.dumps({"event_type": "db-result"}).encode(),
        headers={"Authorization": f"Bearer {read_token()}", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30):
            return ""
    except (OSError, ToolError) as exc:
        return f"The site is not built again: {exc}"


def wait_for_page(published: Published, seconds: float = PAGE_SECONDS) -> bool:
    """Wait until the site shows the report, so that nobody gets a link to a missing page."""
    if not published.page or published.problem:
        return False
    end, attempt = time.monotonic() + seconds, 0
    while True:
        attempt += 1
        try:  # another address each time, because a missing page is cached
            with urllib.request.urlopen(f"{published.page}?attempt={attempt}", timeout=10):
                return True
        except OSError:
            if time.monotonic() >= end:
                return False
        time.sleep(min(10, seconds))


def public_data(config: PipelineConfig, results: ResultFolder, reports: list[PipelineReport], server: str) -> dict:
    """Return what may be public: no paths, no addresses, and no text from logs."""
    failed = [name for report in reports for name in failed_steps(report)]
    return {
        "job_id": results.path.name,
        "server": server,
        "pipeline": config.name if config.kind == "pipeline" else config.variables["TEST_ID"],
        "test_id": config.variables.get("TEST_ID", ""),
        "fixture_mode": config.variables.get("FIXTURE_MODE", ""),
        "board": results.board,
        "source": _source(config.directory),
        "statistics": asdict(measure(reports)),
        "failed_steps": sorted(set(failed)),
        "last_run": [
            {"step": f"{step.stage}.{step.name}", "status": step.status, "seconds": step.seconds, "values": step.values}
            for step in reports[-1].steps
        ],
        "tests": {redact(name): test for name, test in results.tests.items()},
    }


def public_page(data: dict) -> str:
    lines = [
        f"# {data['pipeline']}: {data['board']}",
        "",
        "| | |",
        "|---|---|",
        f"| **Result** | {describe_statistics(Statistics(**data['statistics']))} |",
        f"| Job | {data['job_id']} |",
        f"| Server | {data['server']} |",
        f"| Tested source | {data['source'] or '-'} |",
    ]
    lines += [f"| {title} | {data[key]} |" for key, title in (("test_id", "Test ID"), ("fixture_mode", "Fixture Mode")) if data[key]]
    if data["failed_steps"]:
        lines.append(f"| Failed steps | {', '.join(data['failed_steps'])} |")
    lines += test_table(data.get("tests", {}))
    lines += ["", "## Last Run", "", "| Step | Result | Seconds | Values |", "|---|---|---|---|"]
    for step in data["last_run"]:
        values = ", ".join(f"{name} = {value:g}" for name, value in step["values"].items())
        lines.append(f"| {step['step']} | {step['status']} | {step['seconds']:g} | {values} |")
    return "\n".join(lines) + "\n"


def _block(text: str) -> str:
    return "```text\n" + text.replace("```", "'''")[:20_000] + "\n```\n"


def _source(directory: Path) -> str:
    """Return the tested commit, if the project is in Git."""
    command = ["git", "-C", str(directory), "describe", "--always", "--dirty", "--exclude=*"]
    try:
        process = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return process.stdout.strip() if process.returncode == 0 else ""


def remote_url(repository: str) -> str:
    return f"https://github.com/{repository}.git"


def _git(folder: Path, *arguments: str) -> subprocess.CompletedProcess:
    """Run Git without the settings of the user. The token is in the environment, where other accounts cannot see it."""
    environment = {
        "PATH": os.environ.get("PATH", os.defpath), "HOME": str(folder), "LC_ALL": "C",
        "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1",
    }  # fmt: skip
    if token := read_token():
        login = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        environment |= {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {login}",
        }
    command = ["git", "-c", "user.name=linux-dev-mcp", "-c", "user.email=linux-dev-mcp@localhost", *arguments]
    try:
        return subprocess.run(command, cwd=folder, env=environment, capture_output=True, text=True, timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ToolError(f"git {arguments[0]} failed: {exc}") from exc


def _run(folder: Path, *arguments: str) -> str:
    process = _git(folder, *arguments)
    if process.returncode:
        raise ToolError(f"git {arguments[0]} failed: {_reason(process.stderr)}")
    return process.stdout


def _reason(errors: str) -> str:
    lines = [line for line in errors.splitlines() if line.startswith(("fatal:", "error:", "remote:", " !"))]
    text = " ".join(lines or errors.splitlines())[:400]
    if any(sign in text for sign in ("403", "Authentication failed", "could not read Username", "Permission")):
        text += " The GitHub token needs the permission Contents: Read and write for this repository."
    return text


def _open(folder: Path, settings: DbBranchConfig) -> str:
    """Check out the newest db branch without its history, or begin the first or the next one. Return its name."""
    url = remote_url(settings.repository)
    heads = _run(folder, "ls-remote", "--heads", url, "refs/heads/db_result_*")
    numbers = [int(number) for number in re.findall(r"refs/heads/db_result_(\d{2,})$", heads, re.MULTILINE)]
    _run(folder, "init", "--quiet")
    _run(folder, "remote", "add", "origin", url)
    if not numbers:
        return "db_result_00"
    branch = f"db_result_{max(numbers):02}"
    _run(folder, "fetch", "--quiet", "--depth=1", "origin", f"refs/heads/{branch}")
    if len(_run(folder, "ls-tree", "-r", "--name-only", "FETCH_HEAD", f"{FOLDER}/").split(".json\n")) > MOST_REPORTS:
        return f"db_result_{max(numbers) + 1:02}"
    _run(folder, "checkout", "--quiet", "--detach", "FETCH_HEAD")
    return branch


def _add(folder: Path, data: dict, page: str, images: list[tuple[str, Path]], job: Path) -> None:
    target = folder / FOLDER / data["server"]
    target.mkdir(parents=True, exist_ok=True)
    if images:
        page += "\n## Captures\n"
        (target / data["job_id"]).mkdir(exist_ok=True)
    for title, image in images:
        name = re.sub(r"[^\w.-]", "_", "-".join(image.relative_to(job).parts))
        (target / data["job_id"] / name).write_bytes(image.read_bytes())
        title = re.sub(r"[\[\]\n|`<>*]", " ", redact(title))
        page += f"\n### {title}\n\n![{title}]({data['job_id']}/{name})\n"
    (target / f"{data['job_id']}.md").write_text(page, encoding="utf-8")
    (target / f"{data['job_id']}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (folder / "README.md").write_text(_overview(folder), encoding="utf-8")


def _overview(folder: Path) -> str:
    """Return the first page of the branch. It is written again from all reports, so servers never edit the same lines."""
    reports = []
    for path in (folder / FOLDER).glob("*/*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            passed = "failed" if data["statistics"]["failed_runs"] else "passed"
            row = f"| [{data['job_id']}]({FOLDER}/{data['server']}/{data['job_id']}.md) | {data['server']} | {data['pipeline']} "
            row += f"| {data['board']} | **{passed}** | {data['statistics']['failed_runs']} of {data['statistics']['runs']} |"
            reports.append((data["job_id"], row))
        except (OSError, ValueError, KeyError, TypeError):
            continue  # a file that somebody has changed
    reports.sort(reverse=True)
    lines = ["# Test Results", "", "Written by the development servers. Do not merge, edit, or delete this branch.", ""]
    lines += ["| Job | Server | Test or pipeline | Board | Result | Failed runs |", "|---|---|---|---|---|---|"]
    lines += [row for _, row in reports[:MOST_ROWS]]
    if len(reports) > MOST_ROWS:
        lines += ["", f"The latest {MOST_ROWS} of {len(reports)} reports. All are in `{FOLDER}`."]
    return "\n".join(lines) + "\n"


def _push(folder: Path, settings: DbBranchConfig, branch: str, message: str, last: bool) -> bool:
    """Return False if another server was faster, so that its state must be fetched first."""
    _run(folder, "add", "--all")
    if not _run(folder, "status", "--porcelain"):
        return True  # this report is already there
    _run(folder, "commit", "--quiet", "--message", message)
    process = _git(folder, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")  # never with force
    if process.returncode == 0:
        return True
    faster = any(sign in process.stderr for sign in ("fetch first", "non-fast-forward", "cannot lock ref", "already exists"))
    if faster and not last:
        return False
    raise ToolError(f"git push failed: {_reason(process.stderr)}")
