"""The issue runner with a fake GitHub CLI."""

import json
import os
import subprocess
import sys

import pytest

from linux_dev_mcp.main_mcp.locks import LockManager

FAKE_GH = """#!{python}
import json, sys
with open("{log}", "a") as log:
    log.write(json.dumps({{"arguments": sys.argv[1:], "input": sys.stdin.read()}}) + "\\n")
if sys.argv[1:3] == ["issue", "list"]:
    print(open("{issues}").read())
"""


@pytest.fixture
def run(tmp_path):
    def _run(labels, settings=""):
        (tmp_path / "gh.log").write_text("")
        issues = [{"number": 7, "labels": [{"name": label} for label in ("test:repeat", *labels)]}]
        (tmp_path / "issues.json").write_text(json.dumps(issues))
        gh = tmp_path / "bin" / "gh"
        gh.parent.mkdir(exist_ok=True)
        gh.write_text(FAKE_GH.format(python=sys.executable, log=tmp_path / "gh.log", issues=tmp_path / "issues.json"))
        gh.chmod(0o755)
        # Every third run fails, naming the home directory and an address.
        flaky = "echo x >> runs; [ $(( $(wc -l < runs) % 3 )) -ne 0 ] || { echo ERROR 10.1.2.3 in $HOME/a; exit 1; }"
        config = tmp_path / "devices.toml"
        config.write_text(f"""
lock_dir = "{tmp_path}"
result_dir = "{tmp_path}/result"
[devices.board-a]
[pipelines.flaky]
directory = "{tmp_path}"
test = {{ unit = {{ command = ["sh", "-c", {json.dumps(flaky)}] }} }}
[pipelines.good]
directory = "{tmp_path}"
device = "board-a"
test = {{ unit = {{ command = ["true"] }} }}
[pipelines.secret]
directory = "{tmp_path}"
build = {{ unit = {{ command = ["touch", "secret-ran"] }} }}
[issues]
repository = "owner/name"
pipelines = ["flaky", "good"]
repeat = 6
{settings}
""")
        environment = {
            **os.environ,
            "LINUX_DEV_MCP_CONFIG": str(config),
            "PATH": f"{gh.parent}:{os.environ['PATH']}",
        }
        result = subprocess.run(
            [sys.executable, "-m", "linux_dev_mcp.pipeline.issues"], env=environment, capture_output=True, text=True, timeout=60
        )
        assert result.returncode == 0, result.stderr
        calls = [json.loads(line) for line in (tmp_path / "gh.log").read_text().splitlines()]
        assert all(call["arguments"][-2:] == ["--repo", "owner/name"] for call in calls)
        edits = [call["arguments"][3:-2] for call in calls if call["arguments"][1] == "edit"]
        comments = [call["input"] for call in calls if call["arguments"][1] == "comment"]
        return result.stdout, edits, comments

    return _run


def test_failures_are_counted(run, tmp_path):
    output, edits, [comment] = run(["pipeline:flaky", "local-llm"])
    assert output == "#7: needs-agent\n"
    assert edits == [
        ["--remove-label", "test:repeat", "--add-label", "test:running"],
        ["--remove-label", "test:running", "--add-label", "needs-agent"],
    ]
    assert "2 of 6 runs failed: 33.3% (95% confidence: 9.7% to 70%)" in comment
    assert "| `test.unit` | 4 | 2 | 0 |" in comment
    assert "10.1.2.3" not in comment and "ERROR" not in comment  # details stay on the server
    [report] = (tmp_path / "result" / "reports").glob("*-issue-7.md")
    assert "2x test.unit: Exit code 1. | ERROR 10.1.2.3" in report.read_text()
    assert "No [local_llm] table" in report.read_text()


def test_published_details_are_redacted(run):
    _, _, [comment] = run(["pipeline:flaky"], "publish_details = true")
    assert "ERROR <address> in ~/a" in comment and "10.1.2.3" not in comment


def test_success_and_busy_device(run, tmp_path, monkeypatch):
    output, edits, [comment] = run(["pipeline:good"])
    assert output == "#7: test:passed\n" and edits[-1][-1] == "test:passed"
    assert "0 of 6 runs failed: 0%" in comment

    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(tmp_path / "devices.toml"))
    locks = LockManager(lambda _: None)
    locks.acquire("board-a", "codex", "debug", 60)
    output, edits, comments = run(["pipeline:good"])
    locks.release("board-a")
    assert "waiting" in output and not edits and not comments


@pytest.mark.parametrize("labels", [["pipeline:secret"], ["pipeline:../x"], [], ["pipeline:good", "pipeline:flaky"]])
def test_only_enabled_pipelines_start(run, tmp_path, labels):
    output, edits, [comment] = run(labels)
    assert "not started" in output and comment.startswith("Not started.")
    assert edits == [["--remove-label", "test:repeat"]]
    assert not (tmp_path / "secret-ran").exists() and not (tmp_path / "runs").exists()
