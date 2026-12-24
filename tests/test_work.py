"""Work delegated to the local LLM, with a fake Ollama and a real Git repository."""

import asyncio
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


@pytest.fixture
def worktree(tmp_path, connect):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][-1]["content"]
            answer = "`fix: change a`" if "commit message" in prompt else f"grouped {prompt.count('1x ')}"
            data = json.dumps({"message": {"content": answer}, "done_reason": "stop"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(f"""
[local_llm]
url = "http://127.0.0.1:{server.server_port}"
model = "small"
[pipelines.build]
directory = "{tmp_path}/{{worktree}}"
build = {{ app = {{ command = ["sh", "-c", "touch output; echo warning: old; grep good a"] }} }}
""")
    subprocess.run(["git", "init", "-q", "--bare", tmp_path / "origin"], check=True)
    work = tmp_path / "project-ollama"
    subprocess.run(["git", "init", "-q", "-b", "main", work], check=True)

    def git(*arguments):
        return subprocess.run(["git", "-C", work, *arguments], check=True, capture_output=True, text=True).stdout.strip()

    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    git("remote", "add", "origin", str(tmp_path / "origin"))
    (work / "a").write_text("good\n")
    git("add", "a")
    git("commit", "-m", "feat: add a")
    yield work, git
    server.shutdown()
    server.server_close()


def delegate(connect, **arguments):
    async def scenario():
        async with connect("claude") as claude:
            arguments_ = {"pipeline": "build", "worktree": "project-ollama", **arguments}
            started = await claude.call_tool("delegate_work", arguments_)
            if started.is_error:
                return started.content[0].text
            job_id = started.structured_content["job_id"]
            done = await claude.call_tool("get_delegated_work", {"job_id": job_id, "wait_seconds": 20})
            assert not done.is_error, done.content
            return done.structured_content["result"]

    return asyncio.run(scenario())


def test_commit_and_push(connect, worktree):
    work, git = worktree
    git("switch", "-q", "-c", "fix/a")
    (work / "a").write_text("good again\n")
    (work / "new file").write_text("x\n")
    result = delegate(connect, commit=True, push=True)
    assert result["passed"] and not result["git_error"], result
    assert result["summary"] == "grouped 1"  # the warning
    assert result["commit_message"] == git("log", "-1", "--format=%s") == "fix: change a"
    assert git("show", "--name-only", "--format=", "HEAD").splitlines() == ["a", "new file"]  # not "output"
    assert result["pushed_branch"] == "fix/a"
    assert git("ls-remote", "origin", "fix/a").split()[0] == git("rev-parse", "HEAD")


def test_failure_is_reported_and_not_committed(connect, worktree):
    work, git = worktree
    git("switch", "-q", "-c", "fix/a")
    before = git("rev-parse", "HEAD")
    (work / "a").write_text("bad\n")
    result = delegate(connect, commit=True)
    assert not result["passed"] and "nothing was committed" in result["git_error"]
    assert result["report"]["steps"][0]["failure"] == "Exit code 1." and result["summary"] == "grouped 2"
    assert git("rev-parse", "HEAD") == before


def test_failure_rate(connect, worktree, tmp_path):
    work, git = worktree
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(f"""
[pipelines.flaky]
directory = "{work}"
test = {{ unit = {{ command = ["sh", "-c", "echo x >> ../runs; [ $(( $(wc -l < ../runs) % 5 )) -ne 0 ]"] }} }}
""")
    result = delegate(connect, pipeline="flaky", worktree=None, repeat=10)
    assert result["statistics"] == {
        "runs": 10,
        "failed_runs": 2,
        "failure_percent": 20.0,
        "lowest_percent": 5.7,
        "highest_percent": 51.0,
        "failures_by_step": {"test.unit": 2},
    }
    assert not result["passed"] and not result["report"]["passed"] and not result["stopped_early"]


def test_refusals(connect, worktree):
    work, git = worktree
    assert "not on a work branch" in delegate(connect, commit=True)
    assert "push needs commit" in delegate(connect, push=True)
    git("switch", "-q", "-c", "fix/a")
    (work / ".env").write_text("TOKEN=1")
    assert "may hold a secret" in delegate(connect, commit=True)
    (work / ".env").unlink()
    result = delegate(connect, commit=True)
    assert result["passed"] and result["git_error"] == "There was nothing to commit."
    assert delegate(connect)["commit"] is None
