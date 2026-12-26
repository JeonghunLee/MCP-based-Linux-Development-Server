"""Reports on the branches db_result_NN, with a repository in a folder instead of GitHub."""

import getpass
import json
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from main_mcp.config import ToolError, load_pipeline
from pipeline_runner import db_branch, issues
from pipeline_runner.pipeline import PipelineReport, StepReport
from pipeline_runner.reports import send_reports
from pipeline_runner.results import ResultFolder


def git(*arguments, folder):
    return subprocess.run(["git", *arguments], cwd=folder, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def remote(tmp_path, monkeypatch):
    path = tmp_path / "remote.git"
    git("init", "--quiet", "--bare", str(path), folder=tmp_path)
    monkeypatch.setattr(db_branch, "remote_url", lambda repository: str(path))
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "secret-token")
    configure(tmp_path, monkeypatch)
    return path


def configure(tmp_path, monkeypatch, settings='server = "server-a"', report='["db-branch"]'):
    config = tmp_path / "devices.toml"
    config.write_text(f"""
lock_dir = "{tmp_path}"
[pipelines.hello]
directory = "{tmp_path}"
report = {report}
test = {{ unit = {{ command = ["true"] }}, end = {{ command = ["true"] }} }}
[db_branch]
repository = "owner/name"
{settings}
""")
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(config))


def job(tmp_path, failure="", image=False):
    """Return the folder and the reports of one finished run."""
    results = ResultFolder("hello", tmp_path / "result", "sim-1", "MOCK sim-1")
    folder = results.add_run()
    step = StepReport("test", "unit", "failed" if failure else "passed", failure=failure, seconds=1.5, values={"volt": 3.3})
    report = PipelineReport(run_id=1, pipeline="hello", directory=str(tmp_path), folder=str(folder), steps=[step], finished=True, passed=not failure)
    if image:
        (folder / "wave 1.svg").write_text("<svg/>")
    results.finish_run(folder, report)
    return results, [report]


def files(remote, branch):
    return git("ls-tree", "-r", "--name-only", branch, folder=remote).splitlines()


def show(remote, name):
    return git("show", name, folder=remote)


def branches(remote):
    return git("branch", "--format=%(refname:short)", folder=remote).split()


def test_report_and_overview(remote, tmp_path):
    results, reports = job(tmp_path, image=True)
    [line] = send_reports(load_pipeline("hello"), results, reports, "claude")
    name = results.path.name
    assert line == f"Report on GitHub: https://github.com/owner/name/blob/db_result_00/docs/tests/server-a/{name}.md"
    folder = f"docs/tests/server-a/{name}"
    assert files(remote, "db_result_00") == ["README.md", f"{folder}.json", f"{folder}.md", f"{folder}/run-001-wave_1.svg", "docs/tests/server-a/server.json", "docs/tests/server-a/settings/devices.toml"]
    page = show(remote, f"db_result_00:{folder}.md")
    assert "0 of 1 runs failed" in page and "| test.unit | passed | 1.5 | volt = 3.3 |" in page
    assert f"({name}/run-001-wave_1.svg)" in page
    assert f"| [{name}]({folder}.md) | server-a | - | hello | MOCK sim-1 | **passed** | 0 of 1 |" in show(remote, "db_result_00:README.md")
    assert "secret-token" not in git("log", "--all", "-p", folder=remote)


def test_nothing_internal_is_published(remote, tmp_path, monkeypatch):
    failure = f"ERROR 10.1.2.3 in {Path.home()}/a by {getpass.getuser()}"
    results, reports = job(tmp_path, failure)
    db_branch.publish(load_pipeline("hello"), results, reports, "summary")
    everything = git("log", "--all", "-p", folder=remote)
    assert "| Failed steps | test.unit |" in everything and "**failed**" in everything
    for text in ("ERROR", "summary", str(tmp_path), str(Path.home())):
        assert text not in everything

    configure(tmp_path, monkeypatch, 'server = "server-a"\npublish_details = true')
    db_branch.publish(load_pipeline("hello"), *job(tmp_path, failure), "summary of 10.1.2.3")
    everything = git("log", "--all", "-p", folder=remote)
    assert "ERROR <address> in ~/a by <user>" in everything and "summary of <address>" in everything
    assert "10.1.2.3" not in everything and str(Path.home()) not in everything


def test_logs_are_files_on_the_branch(remote, tmp_path, monkeypatch):
    """Only with publish_details: the last and the first failed run, the end of each log, and nothing internal."""
    results, reports = job(tmp_path, "broken")
    for number, passed in ((2, True), (3, True)):
        folder = results.add_run()
        reports.append(PipelineReport(run_id=number, pipeline="hello", directory=str(tmp_path), folder=str(folder), steps=[], finished=True, passed=passed))
        results.finish_run(folder, reports[-1])
    for number in (1, 2, 3):
        logs = results.path / f"run-00{number}" / "logs"
        logs.mkdir()
        (logs / "_uart.log").write_text(f"\x1b[32mrun {number}\x1b[0m at 10.1.2.3 MAC: 24:0a:c4:11:22:33 {{b'\\xaa4\\x12', b'ok'}}\n/dev/serial/by-id/usb-FTDI_FT4SECRET-if00\n```\n--8<-- x")
        (logs / "empty.log").write_text("\n")
    (results.path / "run-003/logs/long.log").write_text("".join(f"line {number}\n" for number in range(1000)))
    db_branch.publish(load_pipeline("hello"), results, reports)
    assert not [name for name in files(remote, "db_result_00") if name.endswith(".log")]

    configure(tmp_path, monkeypatch, 'server = "server-a"\npublish_details = true')
    db_branch.publish(load_pipeline("hello"), results, reports)
    folder = f"docs/tests/server-a/{results.path.name}"
    names = [name for name in files(remote, "db_result_00") if name.endswith(".log")]
    assert names == [f"{folder}/{name}" for name in ("run-001-logs-_uart.log", "run-003-logs-_uart.log", "run-003-logs-long.log")]
    text = show(remote, f"db_result_00:{names[0]}")
    assert text.startswith("run 1 at <address> MAC: <mac> {<bytes>, b'ok'}\n/dev/serial/by-id/<adapter>\n") and "SECRET" not in text
    long = show(remote, f"db_result_00:{names[2]}")
    assert long.startswith("... the first 700 lines are only on the server\nline 700\n") and long.rstrip().endswith("line 999")
    assert f"- [run-001/logs/_uart.log]({results.path.name}/run-001-logs-_uart.log)" in show(remote, f"db_result_00:{folder}.md")

    clone = tmp_path / "clone"
    clone.mkdir()
    git("init", "--quiet", folder=clone)
    git("remote", "add", "origin", str(remote), folder=clone)
    (clone / "mkdocs.yml").write_text("repo_url: https://github.com/owner/name\nnav:\n      - Remote Server:\n          - All Servers: tests/remote-server.md\n")
    for name in ("index.md", "pytest-results.md", "pipeline-results.md", "remote-server.md"):
        (tmp_path / name).write_text("<!-- result-tabs -->")
    script = Path(__file__).parents[2] / "scripts" / "add_results.py"
    subprocess.run([sys.executable, str(script), "--index", str(tmp_path / "index.md")], cwd=clone, check=True)
    page = (clone / f"{folder}.md").read_text()
    assert '??? example "run-001/logs/_uart.log"\n\n    ```text\n    run 1 at <address>' in page
    assert "--8<--" not in page and page.index("## Log") < page.index("## JSON") < page.index("## Other Results")
    assert '"job_id": "' in page and '"db_branch"' not in page


def test_each_server_has_its_own_branch(remote, tmp_path, monkeypatch):
    configs = []
    for number in range(4):
        configure(tmp_path, monkeypatch, f'server = "server-{number}"')
        configs.append((load_pipeline("hello"), db_branch.load_db_branch_config(), *job(tmp_path)))
    names = iter(configs)
    monkeypatch.setattr(db_branch, "load_db_branch_config", lambda: next(names)[1])
    with ThreadPoolExecutor() as pool:  # all of them want the first free number
        links = list(pool.map(lambda item: db_branch.publish(item[0], item[2], item[3]).address, configs))
    assert len(set(links)) == 4 and branches(remote) == [f"db_result_0{number}" for number in range(4)]
    owners = {}
    for branch in branches(remote):
        [server] = {name.split("/")[2] for name in files(remote, branch) if name.startswith("docs/tests/")}
        owners[server] = branch
        assert f"This branch belongs to {server}" in show(remote, f"{branch}:README.md")
    assert sorted(owners) == [f"server-{number}" for number in range(4)]

    monkeypatch.undo()
    for name, former, owner in (("server-1", "[]", "server-1"), ("Server-New", '["server-2"]', "server-2")):
        configure(tmp_path, monkeypatch, f'server = "{name}"\nformer_names = {former}')
        monkeypatch.setattr(db_branch, "remote_url", lambda _: str(remote))
        assert f"/{owners[owner]}/" in db_branch.publish(load_pipeline("hello"), *job(tmp_path)).address
    assert len(branches(remote)) == 4


def test_next_branch(remote, tmp_path, monkeypatch):
    monkeypatch.setattr(db_branch, "MOST_REPORTS", 2)
    config = load_pipeline("hello")
    links = [db_branch.publish(config, *job(tmp_path)).address for _ in range(3)]
    assert [re.search(r"db_result_\d+", link)[0] for link in links] == ["db_result_00", "db_result_00", "db_result_01"]
    assert len(files(remote, "db_result_01")) == 5  # begins empty
    git("branch", "db_result_07", "db_result_00", folder=remote)  # full as well
    assert "db_result_08" in db_branch.publish(config, *job(tmp_path)).address


def test_problems_do_not_change_the_result(remote, tmp_path, monkeypatch):
    hook = remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'Permission denied' >&2\nexit 1\n")
    hook.chmod(0o755)
    config, (results, reports) = load_pipeline("hello"), job(tmp_path)
    [line] = send_reports(config, results, reports, "claude")
    assert line.startswith("No report on GitHub: git push failed") and "secret-token" not in line
    monkeypatch.setattr(db_branch, "remote_url", lambda repository: str(tmp_path / "missing"))
    [line] = send_reports(config, results, reports, "claude")
    assert line.startswith("No report on GitHub: git ls-remote failed")
    reports[0].stopped = True
    assert send_reports(config, results, reports, "claude") == []


@pytest.mark.parametrize("settings", ["", 'server = "../x"', 'server = "a"\nbranch = "main"', 'server = "a"\npublish_details = 1', 'server = "a"\nsite = "http://x"'])
def test_wrong_settings(remote, tmp_path, monkeypatch, settings):
    configure(tmp_path, monkeypatch, settings)
    with pytest.raises(ToolError, match=r"\[db_branch\]"):
        db_branch.load_db_branch_config()


def test_json_can_be_read_by_programs(remote, tmp_path):
    results, reports = job(tmp_path)
    db_branch.publish(load_pipeline("hello"), results, reports)
    data = json.loads(show(remote, f"db_result_00:docs/tests/server-a/{results.path.name}.json"))
    assert data["statistics"]["runs"] == 1 and data["last_run"][0]["values"] == {"volt": 3.3}


@pytest.fixture
def site(monkeypatch):
    """GitHub and its site: the page appears with the third request."""
    seen = []

    class Site(BaseHTTPRequestHandler):
        def answer(self, code):
            seen.append((self.command, self.path, self.headers.get("Authorization")))
            self.send_response(code)
            self.end_headers()

        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.answer(204)

        def do_GET(self):
            self.answer(200 if len(seen) >= 4 else 404)

        def log_message(self, *arguments):
            pass

    with HTTPServer(("127.0.0.1", 0), Site) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setattr(db_branch, "API", f"http://127.0.0.1:{server.server_port}")
        yield seen
        server.shutdown()


def test_page_on_the_site(remote, tmp_path, monkeypatch, site):
    configure(tmp_path, monkeypatch, 'server = "server-a"\nsite = "https://owner.github.io/name/"')
    results, reports = job(tmp_path)
    published = db_branch.publish(load_pipeline("hello"), results, reports)
    path = f"/tests/server-a/{results.path.name}.html"
    assert published.page == f"https://owner.github.io/name{path}" and not published.problem
    assert site == [{"event_type": "db-result"}, ("POST", "/repos/owner/name/dispatches", "Bearer secret-token")]

    monkeypatch.setattr(db_branch.time, "sleep", lambda seconds: None)
    published.page = f"{db_branch.API}{path}"
    assert db_branch.wait_for_page(published)
    assert site[2:] == [("GET", f"{path}?attempt={number}", None) for number in (1, 2, 3)]  # the token stays at GitHub
    published.problem = "not started"
    assert not db_branch.wait_for_page(published)


def test_results_in_the_documentation(remote, tmp_path, monkeypatch):
    monkeypatch.setattr(db_branch, "MOST_REPORTS", 1)
    names = []
    for issue, failure in ((None, ""), (12, "broken")):
        results, reports = job(tmp_path, failure, image=True)
        db_branch.publish(load_pipeline("hello"), results, reports, issue=issue)
        names.append(results.path.name)
    clone = tmp_path / "clone"
    clone.mkdir()
    git("init", "--quiet", folder=clone)
    git("remote", "add", "origin", str(remote), folder=clone)
    index = tmp_path / "index.md"
    for name in ("index.md", "pytest-results.md", "pipeline-results.md", "remote-server.md"):
        (tmp_path / name).write_text("# Test Results\n\n<!-- result-tabs -->\n<!-- issue-table -->\n## Local\n<!-- db-list -->\n<!-- server-list -->\n### Continuous\n<!-- continuous-table -->\n### Recent\n<!-- recent-table -->\n")
    script = Path(__file__).parents[2] / "scripts" / "add_results.py"
    (clone / "mkdocs.yml").write_text("repo_url: https://github.com/owner/name\nnav:\n      - Remote Server:\n          - All Servers: tests/remote-server.md\n      - Next: a.md\n")
    subprocess.run([sys.executable, str(script), "--index", str(index)], cwd=clone, check=True)
    menu = "          - All Servers: tests/remote-server.md\n          - server-a: tests/server-a/server.md\n      - Next: a.md\n"
    assert (clone / "mkdocs.yml").read_text().endswith(menu)
    page = (clone / "docs/tests/index.md").read_text()
    assert page.index('=== "db_result_01: server-a"') < page.index('=== "db_result_00: server-a"')
    assert f"](server-a/{names[1]}.md) | - | hello | [server-a](server-a/server.md) | none | - | **failed** | 1 of 1 |" in page
    page = (clone / "docs/tests/pipeline-results.md").read_text()
    issues, local = page.split("## Local")
    assert "**Jobs of GitHub issues: 1**, 0 passed, 1 failed." in issues and f"{names[0]}.md" not in issues
    assert f"| **[#12](https://github.com/owner/name/issues/12)** | [hello](server-a/{names[1]}.md) | - |" in issues
    assert f"{names[1]}.md" not in local and "-table -->" not in page and "-list -->" not in page
    branches, continuous = local.split("### Continuous")
    assert "| **[db_result_00](https://github.com/owner/name/tree/db_result_00)** | 1 |" in branches
    assert "| **[server-a](server-a/server.md)** |" in branches
    continuous, recent = continuous.split("### Recent")
    assert f"| none | **hello** | - | mock | **passed**, [" in continuous and f"](server-a/{names[0]}.md) | 1 | [server-a]" in continuous
    assert f"| [hello](server-a/{names[0]}.md) |" in recent
    assert f"[db_result_00](https://github.com/owner/name/blob/db_result_00/docs/tests/server-a/{names[0]}.md)" in recent
    assert "| GitHub Issue | [#12](" in (clone / f"docs/tests/server-a/{names[1]}.md").read_text()
    assert "no results of GitHub issues yet" in (clone / "docs/tests/pytest-results.md").read_text()
    assert "no results yet" in (clone / "docs/tests/pytest-results.md").read_text()
    page = (clone / "docs/tests/remote-server.md").read_text()
    assert page.count("**[server-a](server-a/server.md)**") == 1  # one row, although both branches describe it
    page = (clone / "docs/tests/server-a/server.md").read_text()
    titles = ["Operating System", "Settings", "Setup Target Board", "Setup Equipment", "Setup Interface", "Supported Test IDs"]
    assert re.findall(r"^## (.+)$", page, re.MULTILINE)[:6] == titles
    assert "## Installed Programs" in page and f"](../server-a/{names[1]}.md) | - | hello |" in page
    for name, other in (names, names[::-1]):
        text = (clone / f"docs/tests/server-a/{name}.md").read_text()
        assert text.split("\n")[2].startswith("Go Back to the [Test Results Index](../index.md) or to all [Pipeline Results](../pipeline-results.md)")
        assert f"](../server-a/{other}.md) | [server-a](../server-a/server.md) |" in text and text.count("this page") == 1
        assert (clone / f"docs/tests/server-a/{name}/run-001-wave_1.svg").exists()


def test_continuous_tests_count_all_runs(tmp_path, monkeypatch):
    """The newest result of each test and mode, and the runs of all jobs. A test that was only skipped is left out."""
    monkeypatch.chdir(tmp_path)  # without a mkdocs.yml, so without links to GitHub
    monkeypatch.syspath_prepend(Path(__file__).parents[2] / "scripts")
    from add_results import continuous_table, result_rows

    def result(day, passed, failed, skipped=0):
        test = {"mode": "mock", "category": "timing", "passed": passed, "failed": failed, "skipped": skipped}
        return {"job_id": f"2026010{day}-100000-t", "server": "s", "board": "MOCK", "kind": "test", "db_branch": "db_result_00", "tests": {"CT-A-001": test, "CT-A-002": test | {"passed": 0, "failed": 0}}}

    inside = result(1, 5, 0) | {"kind": "pipeline", "pipeline": "all-of-it", "statistics": {"runs": 5, "failed_runs": 5}}
    [row] = result_rows([inside], "test", {})
    assert row.startswith("| [CT-A-001](s/20260101-100000-t.md#ct-a-001), [CT-A-002](") and "| [all-of-it](s/20260101-100000-t.md) | MOCK | mock | **passed** | 0 of 5 |" in row
    [row] = result_rows([inside], "pipeline", {})
    assert row.startswith("| [all-of-it](s/20260101-100000-t.md) | [CT-A-001](") and "| **failed** | 5 of 5 |" in row
    assert "| MOCK | **all-of-it** | [CT-A-001](" in continuous_table([inside], "pipeline", {})
    table = continuous_table([result(2, 9, 1), inside], "test", {})
    assert "| timing | **CT-A-001** | all-of-it | mock | **failed**, [2026-01-02 10:00](s/20260102-100000-t.md#ct-a-001) | 15 | s | db_result_00 |" in table
    assert "CT-A-002" not in table
    named = result(3, 1, 0)
    named["tests"]["CT-A-001"]["sources"] = "[Board](https://example.com/b) of | Example"
    assert "| **CT-A-001**<br/>[Board](https://example.com/b) of Example | all-of-it |" in continuous_table([named, inside], "test", {})
    [row] = result_rows([named | {"statistics": {"runs": 1, "failed_runs": 0}, "test_id": "CT-A-*"}], "test", {})
    assert row.startswith("| [CT-A-*](s/20260103-100000-t.md)<br/>[Board](https://example.com/b) of Example | - |")


def test_instrument_that_is_a_board_is_in_the_table_of_boards(monkeypatch):
    monkeypatch.syspath_prepend(Path(__file__).parents[2] / "scripts")
    from add_results import board_tables

    sniffer = ["wifi-sniffer", "Listens to Wi-Fi on ESP32-S3-DevKitC-1", "no board", "303a:4001", "-", "Connected"]
    adapter = ["ft2232", "Adapter on ESP-Prog", "board-a", "0403:6010", "-", "Connected"]
    lines = board_tables([], [["USB-UART", "board-a", "ft2232", "115200 baud", "Connected"]], [sniffer, adapter])
    assert lines[3:] == [
        "| **board-a** | Real | USB-UART | Connected |",
        "| **ESP32-S3-DevKitC-1** | Real, used as the instrument [wifi-sniffer](#setup-equipment) | USB | Connected |",
    ]


@pytest.mark.parametrize(
    "data, names",
    [
        ({"test_id": "CT-A-001", "pipeline": "CT-A-001"}, ("CT-A-001", "-")),  # a single test
        ({"test_id": "", "pipeline": "hello"}, ("-", "hello")),
        ({"kind": "pipeline", "test_id": "", "pipeline": "hello", "tests": {"CT-B-001": {}, "CT-A-001": {}}}, ("CT-A-001, CT-B-001", "hello")),
        ({"test_id": "CT-A-001", "pipeline": "hello"}, ("CT-A-001", "hello")),  # a pipeline with a Test ID
    ],
)
def test_test_id_and_pipeline_have_their_own_columns(data, names, monkeypatch):
    monkeypatch.syspath_prepend(Path(__file__).parents[2] / "scripts")
    from add_results import names_of

    assert names_of(data) == names


def test_answer_to_an_issue_links_to_the_page(remote, tmp_path, monkeypatch, site, capsys):
    from datetime import datetime

    configure(tmp_path, monkeypatch, 'server = "server-a"\nsite = "https://owner.github.io/name"', "[]")
    monkeypatch.setattr(db_branch, "wait_for_page", lambda published: not published.problem)
    pipeline, (results, reports) = load_pipeline("hello"), job(tmp_path)

    def answer():
        links = issues.link_result(pipeline, results, reports, 7)
        now = datetime.now().astimezone()
        return issues.write_comment(pipeline, results, reports, issues.Times(None, now, now, now), links)

    text, name = answer(), results.path.name
    page = f"https://owner.github.io/name/tests/server-a/{name}.html"
    assert text.startswith(f"# Test Result: 1 of 1 runs passed\n\nGo to the [Test Results Index](https://owner.github.io/name/tests/index.html)")
    assert f"| Result page | [{name}]({page}) |" in text and "| Server | server-a |" in text
    assert f"/blob/db_result_00/docs/tests/server-a/{name}.md) |" in text and "| **Target Board** | none |" in text

    monkeypatch.setattr(db_branch, "API", "nothing://site")  # the report is there, but not the page
    text = answer()
    assert "| Result page | not available yet, see the report on GitHub |" in text and page not in text
    monkeypatch.setattr(db_branch, "remote_url", lambda repository: str(tmp_path / "missing"))
    assert "| Result page | not published" in answer()
    assert "git ls-remote failed" in capsys.readouterr().err


def test_page_describes_each_test():
    values = {"mode": "mock", "passed": 2, "failed": 1, "skipped": 0, "seconds": 0.5, "values": {"error": [0.01, 0.03, 0.02]}}
    test = values | {"description": "Check it", "category": "timing", "fixture_id": "FIXTURE-001", "picture": "A flat line is right.", "sources": "[Board](https://example.com/board)", "why": "It breaks often.", "measured": "`error` is small.", "terms": {"Edge": "A change."}}
    data = {
        "job_id": "20260115-100000-board-test", "server": "server-a", "pipeline": "CT-A-001", "test_id": "CT-A-001", "source": "",
        "fixture_mode": "mock", "board": "MOCK", "target_board": "sim-1 (virtual)", "equipment": "none", "failed_steps": [], "last_run": [], "tests": {"CT-A-001": test},
        "statistics": {"runs": 3, "failed_runs": 1, "failure_percent": 33.3, "lowest_percent": 6, "highest_percent": 79, "failures_by_step": {}},
    }  # fmt: skip
    page = db_branch.public_page(data, [("CT-A-001: Wave", "x/wave.svg"), ("other", "x/other.svg")])
    assert "| [CT-A-001](#ct-a-001) | Check it | **FAIL** | 2 of 3 | 0.5 |" in page and "| Fixture ID | FIXTURE-001 |" in page
    assert "| Sources | [Board](https://example.com/board) |" in page
    assert "| error | 0.02 | 0.01 | 0.03 |" in page and "Pipeline" not in page
    parts = ["**Terms:**\n\n- **Edge**: A change.\n", "**Why this test:** It breaks", "| error |", "**What the values mean:** `error` is", "**What the picture shows:**"]
    assert sorted(parts, key=page.index) == parts
    assert page.index("### CT-A-001") < page.index("**What the picture shows:** A flat line is right.") < page.index("![Wave](x/wave.svg)") < page.index("## Captures") < page.index("![other]")


def test_each_server_describes_itself(remote, tmp_path, monkeypatch, capsys):
    from main_mcp import make_config

    board = """
[devices.board-a]
serial = "/dev/serial/by-id/usb-SECRET-if01"
equipments = ["ft2232"]
"""
    (tmp_path / "pytest.test_equipments.ftdi.toml").write_text("""
[equipment.ft2232]
description = "FT2232H"
usb_id = "ffff:ffff"
serial_number = "SECRET"
channels = { A = ["jtag"], B = ["uart"] }
""")
    for name in ("Server-JH", "server-b"):
        configure(tmp_path, monkeypatch, f'server = "{name}"' + board)
        monkeypatch.setattr(sys, "argv", ["lnxdev-config", "--server"])
        assert make_config.main() == 0 and "Nothing was sent" in capsys.readouterr().out
        assert not branches(remote) or name not in "".join(files(remote, "db_result_00"))
        monkeypatch.setattr(sys, "argv", ["lnxdev-config", "--server", "--publish"])
        assert make_config.main() == 0
    for number, name in enumerate(("Server-JH", "server-b")):
        settings = [f"docs/tests/{name}/settings/{file}" for file in ("devices.toml", "pytest.test_equipments.ftdi.toml")]
        assert files(remote, f"db_result_0{number}") == [f"docs/tests/{name}/server.json", *settings]
    assert "SECRET" not in git("log", "--all", "-p", folder=remote)
    text = show(remote, "db_result_00:docs/tests/Server-JH/server.json")
    data = json.loads(text)
    assert "SECRET" not in text and getpass.getuser() not in text.replace("root", "")
    assert ["USB-UART", "board-a", "ft2232", "115200 baud", "Not connected"] in data["interfaces"]
    assert data["equipment"] == [["ft2232", "FT2232H", "board-a", "ffff:ffff", "A: jtag, B: uart", "Not connected"]]
    assert data["pipelines"] == [["hello", "none", "Yes", "No"]] and data["version"] == "from the source"
    settings = {(part, setting): value for part, setting, value, _ in data["settings"]}
    assert settings["Results on This Site", "server"] == "Server-JH" and settings["Tests From GitHub Issues", "[issues]"] == "off"
    assert settings["Equipment: ft2232", "allow_outputs"] == "off" and settings["Equipment: ft2232", "channels"] == "A: jtag, B: uart"
    assert settings["Board: board-a", "equipments"] == "ft2232" and "/dev/" not in text and "github.com" not in text
    assert ["Base", "git"] in [row[:2] for row in data["programs"] if row[3] == "Installed"]


def test_a_server_that_cannot_describe_itself_still_publishes(remote, tmp_path, monkeypatch, capsys):
    def fail(*_):
        raise OSError("no /proc")

    monkeypatch.setattr(db_branch, "describe_server", fail)
    results, reports = job(tmp_path)
    db_branch.publish(load_pipeline("hello"), results, reports)
    assert "no /proc" in capsys.readouterr().err and "docs/tests/server-a/server.json" not in files(remote, "db_result_00")


def test_what_a_server_can_test(tmp_path, monkeypatch):
    """The same tests on two servers: one has the instrument, the other does not."""
    from main_mcp.config import DeviceEntry
    from pipeline_runner import server_info

    folder = tmp_path / "mcp"
    folder.mkdir()
    (folder / "pytest").symlink_to(Path(__file__).parents[1] / "pytest")
    config = tmp_path / "devices.toml"
    config.write_text(f'[folders]\nmcp = "{folder}"\nprograms = "{tmp_path}"\nproject = "{tmp_path}"\nresult = "{tmp_path}"\n')
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(config))
    chip = DeviceEntry("FT2232H", None, None, 0, None, usb_id="0403:6010", channels={"A": ["jtag"], "B": ["uart"]})

    def hil(entries, states):
        return {row[0]: row[3] for row in server_info.test_rows(entries, states)}

    without, unplugged = hil({}, {}), hil({"ft2232": chip}, {"ft2232": server_info.UNPLUGGED})
    ready = hil({"ft2232": chip}, {"ft2232": server_info.CONNECTED})
    assert without["CT-JTAG-001"] == "No: ft2232 is not registered"
    assert unplugged["CT-JTAG-001"] == "No: ft2232 is not connected"
    assert ready["CT-JTAG-001"] == "Yes" and ready["CT-DIGILENT-001"] == "No: digilent is not registered"
    assert ready["CT-FTDI-012"].startswith("Off: it drives pins") and ready["CT-FTDI-001"] == "Yes"
    assert ready["CT-UART-001"] == "Not implemented yet"


def test_version_comes_from_the_tag(tmp_path, monkeypatch):
    from pipeline_runner import server_info

    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    assert server_info.software_version() == "from the source"
    for text, shown in (("v0.7.0", "v0.7.0"), ("v0.7.0-46-g25c2b85", "v0.7.0 + 46 commits (25c2b85)")):
        (tmp_path / "version").write_text(f"{text}\n")
        assert server_info.software_version() == shown


def test_programs_have_one_table_for_each_kind(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "scripts"))
    from add_results import PROGRAM_KINDS, program_tables

    from pipeline_runner import server_info

    known = [name for _, _, uses in PROGRAM_KINDS for name in uses]
    assert sorted(known) == sorted([*(name for _, name, _ in server_info.PROGRAMS), server_info.WAVEFORMS])
    text = "\n".join(program_tables([
        ["Profile", "perf", "6.8", "Installed"], ["Profile", "strace", "-", "Not installed"],  # from version 0.9.0
        ["Base", "git", "2.4", "Installed"], ["New", "abc", "1.0", "Installed"],
    ]))  # fmt: skip
    assert [line for line in text.splitlines() if line.startswith("###")] == ["### Base", "### Test Tools", "### Profilers", "### Other: New"]
    assert "| **perf** | Functions that need the processor | 6.8 | Installed |" in text and "0 of 1 installed." in text
    assert program_tables([]) == ["", "None."]


def test_a_server_with_a_new_name_keeps_its_results(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "scripts"))
    from add_results import add_ways_back, known_servers, result_parts, server_table

    keys = ("system", "software", "programs", "interfaces", "equipment", "tests", "pipelines")
    new = {"server": "Server-JH", "former_names": "server-a, ../x", "version": "v1.0", "updated": "today"} | {key: [] for key in keys} | {"system": [["OS", "Ubuntu"]]}
    result = {"server": "server-a", "job_id": "20260101-000000-x", "test_id": "CT-A-001", "pipeline": "CT-A-001", "board": "b", "statistics": {"runs": 1, "failed_runs": 0}}
    known = known_servers({"Server-JH": new})
    assert known == {"server-a": "Server-JH", "Server-JH": "Server-JH"}
    assert known_servers({"Server-JH": new, "server-a": {}})["server-a"] == "server-a"  # another server really has this name
    for name in ("server-a", "Server-JH"):
        (tmp_path / "docs/tests" / name).mkdir(parents=True)
    page = tmp_path / "docs/tests/server-a/20260101-000000-x.md"
    page.write_text("# x\n\n| Server | server-a |\n\n**Terms:**\n\n- **Edge**: A change.\n- **Step**: A jump.\n\n**Why this test:** Because.\n\n**What the picture shows:** A line.\n")
    add_ways_back([result], tmp_path, known)
    assert '\n\n!!! abstract "Terms"\n    - **Edge**: A change.\n    - **Step**: A jump.\n\n!!! question "Why this test"\n    Because.\n\n' in page.read_text()
    assert '\n\n!!! info "What the picture shows"\n    A line.\n\n' in page.read_text()  # a box, which GitHub would not show
    assert "| Server | [Server-JH](../Server-JH/server.md) |" in page.read_text()
    table = server_table({"Server-JH": new}, [result], tmp_path, known)
    assert "server-a" not in table and "2026-01-01 00:00" in table
    text = (tmp_path / "docs/tests/Server-JH/server.md").read_text()
    assert "Its name was server-a before." in text and "](../server-a/20260101-000000-x.md)" in text and "](../Server-JH/server.md)" in text
    text = result_parts([result], "test", known, {"Server-JH": new})["recent-table"]
    assert "](server-a/20260101-000000-x.md)" in text and "| [Server-JH](Server-JH/server.md) |" in text


def test_test_ids_have_one_table_for_each_group(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "scripts"))
    from add_results import TEST_KINDS, test_tables

    from sub_mcp.boards.known_tests import read_tests

    tests = [test["test_id"] for test in read_tests(Path(__file__).parents[1] / "pytest")]
    known = {name for _, _, names in TEST_KINDS for name in names}
    assert {test.split("-")[1] for test in tests} == known  # a new group needs a name on the page
    text = "\n".join(test_tables([[test, "x", "Yes", "No: a"] for test in tests] + [["CT-NEW-001", "y", "Yes", "Yes"]]))
    assert all(text.count(f"| {test} |") == 1 for test in tests)
    assert "### Other\n\n#### CT-NEW\n" in text and "#### CT-UART\n\nSerial connection." in text and "| **Other** | [`CT-NEW-*`](#ct-new) | 1 | 1 | **1** |" in text
    assert test_tables([]) == ["", "None."]


def test_perf_of_ubuntu_that_refuses_the_kernel(monkeypatch):
    from pipeline_runner import server_info

    monkeypatch.setattr(server_info, "PROGRAMS", [("Profilers", "perf", "--version")])
    monkeypatch.setattr(server_info, "find_perf", lambda: sys.executable)
    assert server_info.read_programs()[0] == ["Profilers", "perf", sys.version.split()[0], "Installed"]


def test_version_links_to_github(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "scripts"))
    from add_results import version_links

    config = tmp_path / "mkdocs.yml"
    assert version_links("v0.7.0", config) == "v0.7.0"  # no such file
    config.write_text("site_name: x\nrepo_url: https://github.com/a/b\n")
    assert version_links("v0.7.0", config) == "[v0.7.0](https://github.com/a/b/releases/tag/v0.7.0)"
    text = version_links("v0.7.0 + 44 commits (506ebdc)", config)
    assert "[44 commits](https://github.com/a/b/compare/v0.7.0...506ebdc)" in text and "[506ebdc](https://github.com/a/b/commit/506ebdc)" in text
    for other in ("from the source", "v1.0 (x)](https://other.example)"):
        assert version_links(other, config) == other
