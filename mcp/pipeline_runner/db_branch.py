"""Publish the report of a pipeline on GitHub, on a branch that stores only test results: db_result_00, db_result_01, ...

Each server has its own branch, so any browser shows the results of all servers without a connection to them. The
repository can be public: numbers and names of steps are published, but text from logs only with publish_details.
"""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DbBranchConfig, PipelineConfig, load_db_branch_config, tests_folder
from main_mcp.saved_settings import FILE, own_pipelines, public_files
from pipeline_runner.github import read_token
from pipeline_runner.pipeline import PipelineReport
from pipeline_runner.results import ResultFolder, Statistics, describe_statistics, failed_steps, measure, redact
from pipeline_runner.server_info import describe_server
from pipeline_runner.test_results import summary_table
from sub_mcp.boards.devices import tested_hardware
from sub_mcp.boards.known_tests import read_tests
from sub_mcp.local_llm.work import describe_problems

PLACE = "db-branch"  # in "report" of a pipeline
API = "https://api.github.com"
FOLDER = "docs/tests"  # as in AI-driven-CI-CT
SERVER_FILE = "server.json"  # in the folder of each server: what the page Remote Server shows
SETTINGS = "settings"  # next to it: the settings files, without private values
MOST_REPORTS = 1000  # on one branch; then the server takes the next free number, so that no branch grows without end
MOST_ROWS = 100  # in the overview of a branch
MOST_IMAGES, IMAGE_BYTES = 60, 1_000_000
MOST_LOGS, LOG_LINES, LINE_CHARACTERS = 40, 300, 300  # the end of each log; the server keeps all of it
ATTEMPTS = 6  # other servers may take the same free number at the same time
GIT_SECONDS = 120
PAGE_SECONDS = 420  # until GitHub has built the site again; it usually needs one or two minutes


@dataclass
class Published:
    address: str  # of the report on the branch
    page: str = ""  # of the MkDocs site, which shows it a little later; empty without a site
    problem: str = ""  # why the site is not built again
    captures: list[tuple[str, str]] = field(default_factory=list)  # "<Test ID>: <name>", and the address of the picture


def publish(config: PipelineConfig, results: ResultFolder, reports: list[PipelineReport], summary: str = "", issue: int | None = None) -> Published:
    """Push the report, and let GitHub build the site again. issue is the number of the GitHub issue that asked for it."""
    if results.path is None or not (reports := [report for report in reports if not report.stopped]):
        raise ToolError("There is no finished run.")
    settings = load_db_branch_config()
    data = public_data(config, results, reports, settings.server)
    if issue:
        data["issue"] = issue
    images = [(title, path) for title, path in results.captures if path.stat().st_size <= IMAGE_BYTES][:MOST_IMAGES]
    files = {f"{data['job_id']}/{_image_name(path, results.path)}": path for _, path in images}
    captures = [(_title(title), name) for (title, _), name in zip(images, files)]
    page = public_page(data, captures)
    logs = {}
    if settings.publish_details:
        logs = public_logs(results, reports)
        if problems := describe_problems(reports, warnings=True):
            page += f"\n## Errors and Warnings\n\n{_block(redact(problems))}"
        if summary:
            page += f"\n## Summary by the Local LLM (unverified)\n\n{_block(redact(summary))}"
        if logs:  # scripts/add_results.py shows the text of each file here
            page += "\n## Log\n\n" + "".join(f"- [{title}]({data['job_id']}/{name})\n" for name, (title, _) in logs.items())
    try:
        server, saved = describe_server(settings.server, settings.former_names), _saved_files(settings)
    except Exception as exc:  # the result is more important
        print(f"The server is not described: {exc}", file=sys.stderr)
        server = None
    for attempt in range(1, ATTEMPTS + 1):
        with tempfile.TemporaryDirectory(prefix="db-branch-") as folder:
            branch = _open(Path(folder), settings)
            _add(Path(folder), data, page, files, {f"{data['job_id']}/{name}": text for name, (_, text) in logs.items()})
            if server:
                _add_server(Path(folder), server, saved)
            if _push(Path(folder), settings, branch, f"result: {settings.server} {data['job_id']}", attempt == ATTEMPTS):
                published = Published(
                    f"https://github.com/{settings.repository}/blob/{branch}/{FOLDER}/{settings.server}/{data['job_id']}.md"
                )
                raw = f"https://raw.githubusercontent.com/{settings.repository}/{branch}/{FOLDER}/{settings.server}"
                published.captures = [(title, f"{raw}/{name}") for title, name in captures]
                if settings.site:
                    published.page = f"{settings.site}/tests/{settings.server}/{data['job_id']}.html"
                    published.problem = _build_site(settings.repository)
                return published
    raise AssertionError  # the last attempt returns or raises


def publish_server() -> str:
    """Push only the description of this server. Return why the site is not built again, or ""."""
    settings = load_db_branch_config()
    server, saved = describe_server(settings.server, settings.former_names), _saved_files(settings)
    for attempt in range(1, ATTEMPTS + 1):
        with tempfile.TemporaryDirectory(prefix="db-branch-") as folder:
            branch = _open(Path(folder), settings)
            _add_server(Path(folder), server, saved)
            if _push(Path(folder), settings, branch, f"server: {settings.server}", attempt == ATTEMPTS):
                return _build_site(settings.repository) if settings.site else ""
    raise AssertionError  # the last attempt returns or raises


def _saved_files(settings: DbBranchConfig) -> dict[str, str]:
    """Return the settings files. Scripts of pipelines are texts, so they are published only like logs, with publish_details."""
    return public_files() | (own_pipelines()[0] if settings.publish_details else {})


def read_saved_settings(repository: str, server: str) -> dict[str, str]:
    """Return the settings files that a server has saved. A public repository needs no token."""
    url = remote_url(repository)
    with tempfile.TemporaryDirectory(prefix="db-branch-") as folder:
        place = Path(folder)
        heads = _run(place, "ls-remote", "--heads", url, "refs/heads/db_result_*")
        _run(place, "init", "--quiet")
        for number in sorted(re.findall(r"refs/heads/db_result_(\d{2,})$", heads, re.MULTILINE), key=int, reverse=True):
            _run(place, "fetch", "--quiet", "--depth=1", url, f"refs/heads/db_result_{number}")
            start = f"{FOLDER}/{server}/{SETTINGS}/"
            names = [name for name in _run(place, "ls-tree", "-r", "--name-only", "FETCH_HEAD", start).splitlines() if FILE.fullmatch(name.removeprefix(start))]
            if names:
                return {name.removeprefix(start): _run(place, "show", f"FETCH_HEAD:{name}") for name in names}
    raise ToolError(f"{repository} has no saved settings of {server}.")


def _add_server(folder: Path, server: dict, saved: dict[str, str]) -> None:
    target = folder / FOLDER / server["server"]
    target.mkdir(parents=True, exist_ok=True)
    (target / SERVER_FILE).write_text(json.dumps(server, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    shutil.rmtree(target / SETTINGS, ignore_errors=True)  # a file that the server no longer has
    for name, text in saved.items():
        (target / SETTINGS / name).parent.mkdir(parents=True, exist_ok=True)
        (target / SETTINGS / name).write_text(text, encoding="utf-8")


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


def public_logs(results: ResultFolder, reports: list[PipelineReport]) -> dict[str, tuple[str, str]]:
    """Return the name, title, and end of each log of the last run, and of the first failed run, without internal details."""
    failed = next((report for report in reports if not report.passed), reports[-1])
    logs = {}
    for folder in dict.fromkeys((Path(failed.folder), Path(reports[-1].folder))):
        for path in sorted(folder.rglob("*.log")):
            lines = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", path.read_text(encoding="utf-8", errors="replace")).splitlines()
            if not any(line.strip() for line in lines) or len(logs) == MOST_LOGS:
                continue
            lines = [re.sub(r"\bb(['\"])(?:(?!\1).)*\\x.*?\1", "<bytes>", line) for line in lines]  # can be addresses of other devices
            text = [re.sub(r"[^\t\x20-\x7e\xa0-\uffff]", "?", line)[:LINE_CHARACTERS] for line in redact("\n".join(lines)).split("\n")]
            if len(text) > LOG_LINES:
                text = [f"... the first {len(text) - LOG_LINES} lines are only on the server", *text[-LOG_LINES:]]
            title = re.sub(r"[^\w./-]", "_", redact(path.relative_to(results.path).as_posix()))
            logs[title.replace("/", "-")] = (title, "\n".join(text) + "\n")
    return logs


def public_data(config: PipelineConfig, results: ResultFolder, reports: list[PipelineReport], server: str) -> dict:
    """Return what may be public: no paths, no addresses, and no text from logs."""
    failed, known = [name for report in reports for name in failed_steps(report)], describe_tests(results.tests)
    target_board, equipment = tested_hardware(config)
    return {
        "job_id": results.path.name,
        "server": server,
        "kind": config.kind,
        "pipeline": config.name if config.kind == "pipeline" else config.variables["TEST_ID"],
        "test_id": config.variables.get("TEST_ID", ""),
        "fixture_mode": config.variables.get("FIXTURE_MODE", ""),
        "board": results.board,
        "target_board": target_board,
        "equipment": equipment,
        "source": _source(config.directory),
        "statistics": asdict(measure(reports)),
        "failed_steps": sorted(set(failed)),
        "last_run": [
            {"step": f"{step.stage}.{step.name}", "status": step.status, "seconds": step.seconds, "values": step.values}
            for step in reports[-1].steps
        ],
        "tests": {redact(name): test | known[name] for name, test in results.tests.items()},
    }


# scripts/add_results.py makes a box of each of these for MkDocs
TERMS, WHY = "**Terms:**", "**Why this test:**"
MEASURED, PICTURE = "**What the values mean:**", "**What the picture shows:**"


def public_page(data: dict, captures: list[tuple[str, str]]) -> str:
    """Return the result page: a summary, then the description, values, and pictures of each test."""
    statistics, day, tests = data["statistics"], data["job_id"], data["tests"]
    result = "FAIL" if statistics["failed_runs"] else "PASS"
    lines = [
        f"# {data['test_id'] or data['pipeline']} Test Result",
        "",
        "## Test Summary",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| Result | **{result}** |",
        f"| Runs | {describe_statistics(Statistics(**statistics))} |",
        *([f"| Pipeline ID | {data['pipeline']} |"] if data["pipeline"] != data["test_id"] else []),
        *([f"| Test ID | {data['test_id']} |"] if data["test_id"] else []),
        *([f"| Fixture Mode | {data['fixture_mode']} |"] if data["fixture_mode"] else []),
        f"| **Target Board** | {data['target_board']} |",
        f"| Equipment | {data['equipment']} |",
        f"| Server | {data['server']} |",
        f"| Execution date | {day[:4]}-{day[4:6]}-{day[6:8]} {day[9:11]}:{day[11:13]} |",
        f"| Execution ID | {day} |",
        *([f"| Test Source | {data['source']} |"] if data["source"] else []),
        *([f"| Failed steps | {', '.join(data['failed_steps'])} |"] if data["failed_steps"] else []),
    ]
    if tests:
        lines += ["", "## Tests", "", *summary_table(tests, "")]
    for name, test in tests.items():
        own = [(title.removeprefix(f"{name}: "), link) for title, link in captures if title.startswith(f"{name}: ")]
        facts = [("Description", test["description"]), ("Category", test["category"]), ("Fixture ID", test["fixture_id"])]
        facts += [("Sources", test.get("sources"))]  # links to designs and data of others
        facts += [("Fixture mode", test["mode"]), ("Result", "FAIL" if test["failed"] else "PASS" if test["passed"] else "SKIP")]
        lines += ["", f"### {_title(name)}", "", "| Item | Value |", "|---|---|"]
        lines += [f"| {title} | {value} |" for title, value in facts if value]
        if test.get("terms"):
            lines += ["", TERMS, "", *(f"- **{word}**: {meaning}" for word, meaning in test["terms"].items())]
        if test.get("why"):
            lines += ["", f"{WHY} {test['why']}"]
        if test["values"]:
            lines += ["", "| Measurement | Last run | Lowest | Highest |", "|---|---:|---:|---:|"]
            lines += [f"| {_title(key)} | {last:g} | {low:g} | {high:g} |" for key, (low, high, last) in test["values"].items()]
        if test["values"] and test.get("measured"):
            lines += ["", f"{MEASURED} {test['measured']}"]
        if own and test.get("picture"):
            lines += ["", f"{PICTURE} {test['picture']}"]
        for title, link in own:
            lines += ["", f"**{title}**", "", f"![{title}]({link})"]
    others = [(title, link) for title, link in captures if not any(title.startswith(f"{name}: ") for name in tests)]
    if others:
        lines += ["", "## Captures"]
    for title, link in others:
        lines += ["", f"### {title}", "", f"![{title}]({link})"]
    if data["pipeline"] == data["test_id"]:  # a single test has no other steps
        return "\n".join(lines) + "\n"
    lines += ["", "## Steps of the Last Run", "", "| Step | Result | Seconds | Values |", "|---|---|---|---|"]
    for step in data["last_run"]:
        values = ", ".join(f"{name} = {value:g}" for name, value in step["values"].items())
        lines.append(f"| {step['step']} | {step['status']} | {step['seconds']:g} | {values} |")
    return "\n".join(lines) + "\n"


def _title(text: str) -> str:
    return re.sub(r"[\[\]\n|`<>*]", " ", redact(text))


def _image_name(path: Path, job: Path) -> str:
    return re.sub(r"[^\w.-]", "_", "-".join(path.relative_to(job).parts))


def describe_tests(names: Iterable[str]) -> dict[str, dict]:
    """Return what the tests check, from their markers in mcp/pytest. Other tests get empty texts."""
    keys = ("description", "category", "fixture_id", "picture", "sources", "why", "measured")
    try:
        known = {test["test_id"]: test for test in read_tests(tests_folder())}
    except (ToolError, OSError, ValueError, LookupError, SyntaxError):
        known = {}
    return {name: {key: str(known.get(name, {}).get(key, "")) for key in keys} | {"terms": known.get(name, {}).get("terms", {})} for name in names}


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
    command = ["git", "-c", "user.name=lnxdev-mcp", "-c", "user.email=lnxdev-mcp@localhost", *arguments]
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
    """Check out the newest db branch of this server without its history, or begin the next free number. Return its name.

    A branch belongs to the server whose folder is the only one on it, also under a former name. Nothing has to be set.
    """
    url = remote_url(settings.repository)
    heads = _run(folder, "ls-remote", "--heads", url, "refs/heads/db_result_*")
    numbers = [int(number) for number in re.findall(r"refs/heads/db_result_(\d{2,})$", heads, re.MULTILINE)]
    _run(folder, "init", "--quiet")
    _run(folder, "remote", "add", "origin", url)
    for number in sorted(numbers, reverse=True):
        branch = f"db_result_{number:02}"
        _run(folder, "fetch", "--quiet", "--depth=1", "origin", f"refs/heads/{branch}")
        names = _run(folder, "ls-tree", "-r", "--name-only", "FETCH_HEAD", f"{FOLDER}/").splitlines()
        servers = {name.removeprefix(f"{FOLDER}/").split("/")[0] for name in names}
        if not servers or not servers <= {settings.server, *settings.former_names}:
            continue  # of another server
        if sum(name.endswith(".json") and not name.endswith(f"/{SERVER_FILE}") for name in names) >= MOST_REPORTS:
            break
        _run(folder, "checkout", "--quiet", "--detach", "FETCH_HEAD")
        return branch
    return f"db_result_{max(numbers, default=-1) + 1:02}"


def _add(folder: Path, data: dict, page: str, images: dict[str, Path], logs: dict[str, str]) -> None:
    target = folder / FOLDER / data["server"]
    (target / data["job_id"] if images or logs else target).mkdir(parents=True, exist_ok=True)
    for name, image in images.items():
        (target / name).write_bytes(image.read_bytes())
    for name, text in logs.items():
        (target / name).write_text(text, encoding="utf-8")
    (target / f"{data['job_id']}.md").write_text(page, encoding="utf-8")
    (target / f"{data['job_id']}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (folder / "README.md").write_text(_overview(folder, data["server"]), encoding="utf-8")


def _overview(folder: Path, server: str) -> str:
    """Return the first page of the branch, written again from all reports."""
    reports = []
    for path in (folder / FOLDER).glob("*/*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            passed = "failed" if data["statistics"]["failed_runs"] else "passed"
            test_id = data.get("test_id") or "-"
            pipeline = data["pipeline"] if data["pipeline"] != test_id else "-"  # a single test has no pipeline
            row = f"| [{data['job_id']}]({FOLDER}/{data['server']}/{data['job_id']}.md) | {data['server']} | {test_id} | {pipeline} "
            row += f"| {data['board']} | **{passed}** | {data['statistics']['failed_runs']} of {data['statistics']['runs']} |"
            reports.append((data["job_id"], row))
        except (OSError, ValueError, KeyError, TypeError):
            continue  # a file that somebody has changed
    reports.sort(reverse=True)
    lines = [f"# Test Results of {server}", "", f"This branch belongs to {server}: only this server writes here. Do not merge, edit, or delete this branch.", ""]
    lines += ["| Job | Server | Test ID | Test Pipeline | Board | Result | Failed runs |", "|---|---|---|---|---|---|---|"]
    lines += [row for _, row in reports[:MOST_ROWS]]
    if len(reports) > MOST_ROWS:
        lines += ["", f"The latest {MOST_ROWS} of {len(reports)} reports. All are in `{FOLDER}`."]
    return "\n".join(lines) + "\n"


def _push(folder: Path, settings: DbBranchConfig, branch: str, message: str, last: bool) -> bool:
    """Return False if another server has taken this branch, or another job of this server was faster."""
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
