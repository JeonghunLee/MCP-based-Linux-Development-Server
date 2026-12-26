"""The issue runner and lnxdev-github-mcp, with a fake GitHub MCP server."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.locks import LockManager
from pipeline_runner import github, issues

TESTS = Path(__file__).parents[1] / "pytest"
FAKE = """#!{python}
import json, os, pathlib, sys
from mcp.server import MCPServer

folder = pathlib.Path("{folder}")
mcp = MCPServer("github")


def log(tool, **values):
    values |= {{"arguments": sys.argv[1:], "token": os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN")}}
    with (folder / "github.log").open("a") as file:
        file.write(json.dumps({{"tool": tool, **values}}) + "\\n")


def labels():
    return json.loads((folder / "labels.json").read_text())


@mcp.tool()
def list_issues(owner: str, repo: str, state: str, labels: list[str], fields: list[str], perPage: int) -> str:
    log("list_issues", repo=f"{{owner}}/{{repo}}", state=state, fields=fields)
    return json.dumps({{"issues": [{{"number": 7, "labels": json.loads((folder / "labels.json").read_text())}}]}})


@mcp.tool()
def issue_read(owner: str, repo: str, method: str, issue_number: int) -> str:
    return json.dumps({{"labels": [{{"name": name}} for name in labels()], "totalCount": len(labels())}})


@mcp.tool()
def issue_write(owner: str, repo: str, method: str, issue_number: int, labels: list[str]) -> str:
    log("issue_write", labels=labels, number=issue_number)
    (folder / "labels.json").write_text(json.dumps(labels))
    return "{{}}"


@mcp.tool()
def add_issue_comment(owner: str, repo: str, issue_number: int, body: str) -> str:
    log("add_issue_comment", body=body)
    return "{{}}"


mcp.run("stdio")
"""


@pytest.fixture
def run(tmp_path):
    def _run(labels, settings=""):
        (tmp_path / "github.log").write_text("")
        (tmp_path / "labels.json").write_text(json.dumps(["test:repeat", *labels]))
        server = tmp_path / "tools" / "github-mcp-server"
        server.parent.mkdir(exist_ok=True)
        server.write_text(FAKE.format(python=sys.executable, folder=tmp_path))
        server.chmod(0o755)
        # Every third run fails, naming the home directory and an address.
        flaky = "echo x >> runs; [ $(( $(wc -l < runs) % 3 )) -ne 0 ] || { echo ERROR 10.1.2.3 in $HOME/a; exit 1; }"
        config = tmp_path / "devices.toml"
        config.write_text(f"""
lock_dir = "{tmp_path}"
result_dir = "{tmp_path}/result"
[devices.board-a]
[pipelines.flaky]
directory = "{tmp_path}"
test = {{ unit = {{ command = ["sh", "-c", {json.dumps(flaky)}] }}, end = {{ command = ["true"] }} }}
[pipelines.good]
directory = "{tmp_path}"
device = "board-a"
test = {{ unit = {{ command = ["true"] }}, end = {{ command = ["true"] }} }}
[pipelines.secret]
directory = "{tmp_path}"
build = {{ unit = {{ command = ["touch", "secret-ran"] }} }}
[pipelines.single]
directory = "{tmp_path}"
test = {{ unit = {{ command = ["touch", "secret-ran"] }} }}
[folders]
mcp = "{tmp_path}"
[issues]
repository = "owner/name"
pipelines = ["flaky", "good", "single"]
repeat = 6
{settings}
""")
        environment = {
            **os.environ,
            "LNXDEV_MCP_CONFIG": str(config),
            "GITHUB_PERSONAL_ACCESS_TOKEN": "secret",
        }
        result = subprocess.run(
            [sys.executable, "-m", "pipeline_runner.issues"], env=environment, capture_output=True, text=True, timeout=60
        )
        assert result.returncode == 0, result.stderr
        calls = [json.loads(line) for line in (tmp_path / "github.log").read_text().splitlines()]
        assert all(call["arguments"] == ["stdio", "--toolsets", "issues"] and call["token"] == "secret" for call in calls)
        assert calls[0]["repo"] == "owner/name" and calls[0]["fields"] == ["number", "labels", "updated_at"]  # never the text
        edits = [call["labels"] for call in calls if call["tool"] == "issue_write"]
        comments = [call["body"] for call in calls if call["tool"] == "add_issue_comment"]
        return result.stdout, edits, comments

    return _run


def test_failures_are_counted(run, tmp_path):
    output, edits, [comment] = run(["pipeline:flaky", "local-llm"])
    assert output == "#7: needs-agent\n"
    assert edits == [["local-llm", "pipeline:flaky", "test:running"], ["local-llm", "needs-agent", "pipeline:flaky"]]
    assert "2 of 6 runs failed: 33.3% (95% confidence: 9.7% to 70%)" in comment
    assert "| `test.unit` | 4 | 2 | 0 |" in comment
    assert "10.1.2.3" not in comment and "ERROR" not in comment  # details stay on the server
    [report] = (tmp_path / "result" / "reports").glob("*-issue-7.md")
    assert "2x test.unit: Exit code 1. | ERROR 10.1.2.3" in report.read_text()
    assert "No [local_llm] table" in report.read_text()


def test_number_of_runs_in_a_label(run):
    _, _, [comment] = run(["pipeline:good", "repeat:3"])
    assert "Test Result: 3 of 3 runs passed" in comment


DB_BRANCH = '[db_branch]\nrepository = "owner/name"\nserver = "Server-A"\n'


@pytest.mark.parametrize("labels, settings", [(["server:Server-B"], DB_BRANCH), (["server:Server-A"], "")])
def test_an_issue_for_another_server_is_left_alone(run, labels, settings):
    assert run(["pipeline:good", *labels], settings) == ("", [], [])


def test_issue_for_this_server(run, tmp_path, monkeypatch):
    _, _, [comment] = run(["pipeline:good", "server:Server-A", "server:Server-B"], DB_BRANCH)
    assert "only one label server:<name>" in comment
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(tmp_path / "devices.toml"))
    assert issues.is_for_this_server({"test:repeat"})
    assert issues.is_for_this_server({"test:repeat", "server:server-a"})  # GitHub ignores the case of a label
    assert not issues.is_for_this_server({"test:repeat", "server:Server-B"})


def test_only_a_test_needs_no_pipeline(run, tmp_path):
    (tmp_path / "pytest").symlink_to(TESTS)
    output, edits, [comment] = run(["id:CT-UART-001", "mode:mock", "repeat:2", "interval:1"])
    assert "| Pause between runs | 1 s |" in comment
    assert output == "#7: test:passed\n", comment
    assert "2 of 2 runs passed" in comment and "| Test ID | CT-UART-001 |" in comment and "| **Target Board** | imitated (mock) |" in comment
    assert "| Pipeline ID | - |" in comment and "| Step |" not in comment


def test_published_details_are_redacted(run):
    _, _, [comment] = run(["pipeline:flaky"], "publish_details = true")
    assert "ERROR <address> in ~/a" in comment and "10.1.2.3" not in comment


def test_success_and_busy_device(run, tmp_path, monkeypatch):
    output, edits, [comment] = run(["pipeline:good"])
    assert output == "#7: test:passed\n" and edits[-1] == ["pipeline:good", "test:passed"]
    assert "0 of 6 runs failed: 0%" in comment

    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(tmp_path / "devices.toml"))
    locks = LockManager(lambda _: None)
    locks.acquire("board-a", "codex", "debug", 60)
    output, edits, comments = run(["pipeline:good"])
    locks.release("board-a")
    assert "waiting" in output and not edits and not comments


@pytest.mark.parametrize("labels", [["pipeline:secret"], ["pipeline:../x"], ["pipeline:single"], ["id:CT-A-001; x"], ["id:CT-UART-001", "mode:hil"], [], ["pipeline:good", "pipeline:flaky"],
    ["pipeline:good", "mode:hil"], ["pipeline:good", "mode:x"], ["pipeline:good", "repeat:101"], ["pipeline:good", "interval:61"], ["pipeline:good", "interval:x"], ["pipeline:good", "id:CT-A-001", "id:CT-A-002"],
    ["pipeline:good", "id:CT-A-001"]])  # its steps are not in a script, so it cannot select a test
def test_only_enabled_pipelines_start(run, tmp_path, labels):
    output, edits, [comment] = run(labels)
    assert "not started" in output and comment.startswith("Not started.")
    assert edits == [sorted(labels)]
    assert not (tmp_path / "secret-ran").exists() and not (tmp_path / "runs").exists()


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """A server that prints how it was started."""
    config = tmp_path / "devices.toml"
    config.write_text(f'[folders]\nmcp = "{tmp_path}"\n')
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(config))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GITHUB_PERSONAL_ACCESS_TOKEN", raising=False)
    (tmp_path / "home/.config/lnxdev-mcp").mkdir(parents=True)

    def start(*arguments):
        command = [sys.executable, "-m", "pipeline_runner.github", *arguments]
        process = subprocess.run(command, capture_output=True, text=True, timeout=30)
        return process.returncode, process.stdout + process.stderr

    return config, start


def archive(name="github-mcp-server", program=b'#!/bin/sh\necho "$@ token=$GITHUB_PERSONAL_ACCESS_TOKEN"\n'):
    file = io.BytesIO()
    with tarfile.open(fileobj=file, mode="w:gz") as tar:
        entry = tarfile.TarInfo(name)
        entry.size = len(program)
        tar.addfile(entry, io.BytesIO(program))
    return file.getvalue()


def test_start_for_an_agent(tools, tmp_path):
    config, start = tools
    code, output = start()
    assert code == 1 and "lnxdev-github-mcp install" in output

    data = archive()
    with pytest.raises(ToolError, match="not installed"):
        github.unpack(data, "0" * 64, tmp_path / "tools")
    github.unpack(data, hashlib.sha256(data).hexdigest(), tmp_path / "tools")
    assert start() == (0, "stdio --toolsets issues token=\n")  # without a token, it lets the user log in

    text = config.read_text()
    config.write_text(text + '[github]\ntoolsets = ["issues", "pull_requests"]\n')
    token = tmp_path / "home/.config/lnxdev-mcp/github-token"
    token.write_text("abc\n")
    token.chmod(0o644)
    code, output = start()
    assert code == 1 and "chmod 600" in output and "abc" not in output
    token.chmod(0o600)
    assert start() == (0, "stdio --toolsets issues,pull_requests token=abc\n")

    config.write_text(text + '[github]\ntoolsets = ["all"]\n')
    code, output = start()
    assert code == 1 and "issues, pull_requests, not all" in output


def test_runner_without_a_token(tools, tmp_path):
    data = archive()
    github.unpack(data, hashlib.sha256(data).hexdigest(), tmp_path / "tools")
    with pytest.raises(ToolError, match="needs a GitHub token"):
        github.call("list_issues", "owner/name")


def test_report_names_the_target_board(tmp_path, monkeypatch):
    from main_mcp.config import PipelineConfig
    from sub_mcp.boards.devices import board_label, tested_hardware

    config = tmp_path / "devices.toml"
    config.write_text(f"""
[devices.board-a]
serial = "/dev/ttyUSB0"
equipments = ["ft2232"]
[devices.sim-1]
target = "qemu-mps2-an385"
""")
    (tmp_path / "pytest.test_equipments.ftdi.toml").write_text('[equipment.ft2232]\nusb_id = "0403:6010"\n')
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(config))

    def hardware(device, uses, mode):
        return tested_hardware(PipelineConfig("a", tmp_path, device, None, [], [], [], [], uses=uses, variables={"FIXTURE_MODE": mode}))

    assert hardware(None, ["ft2232"], "hil") == ("board-a, connected to ft2232", "ft2232")
    assert hardware("board-a", ["ft2232"], "hil") == ("board-a", "ft2232")
    assert hardware("sim-1", [], "mock") == ("sim-1 (virtual)", "imitated (mock)")
    assert hardware(None, [], "mock") == ("imitated (mock)", "imitated (mock)")

    def label(uses, **variables):
        return board_label(PipelineConfig("a", tmp_path, None, None, [], [], [], [], uses=uses, variables=variables))

    assert label(["ft2232"]) == "HIL ft2232"  # a pipeline whose tests open the board themselves
    assert label([]) == "no board"

    from pipeline_runner.pipeline_cli import describe_pipeline

    other = PipelineConfig("a", tmp_path, None, None, [], [], [], [], uses=["ft2232", "psu-9"])
    assert describe_pipeline(other).startswith("a: cannot run here, because psu-9 is not in the settings")  # listing it is no error
    assert label([], FIXTURE_MODE="mock") == "MOCK"
