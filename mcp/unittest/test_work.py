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
build = {{ app = {{ command = ["sh", "-c", "touch output; echo warning: old; grep good a"] }}, end = {{ command = ["true"] }} }}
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
test = {{ unit = {{ command = ["sh", "-c", "echo x >> ../runs; [ $(( $(wc -l < ../runs) % 5 )) -ne 0 ]"] }}, end = {{ command = ["true"] }} }}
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


def test_continuous_and_summary_in_the_report(connect, worktree, tmp_path):
    work, git = worktree
    config = tmp_path / "devices.toml"
    config.write_text(f'result_dir = "{tmp_path}/result"\n{config.read_text()}')
    with config.open("a") as file:
        file.write(f"""
[pipelines.flaky]
directory = "{work}"
build = {{ app = {{ command = ["sh", "-c", "echo x >> ../builds"] }} }}
test = {{ unit = {{ command = ["sh", "-c", "echo x >> ../runs; [ $(wc -l < ../runs) -ne 3 ]"] }} }}
""")
    result = delegate(connect, pipeline="flaky", worktree=None, repeat=5, continuous=True)
    assert result["statistics"]["failed_runs"] == 1
    assert (tmp_path / "builds").read_text().count("x") == 2  # the first run, and the one after the failure
    [page] = (tmp_path / "result").glob("*-flaky/report.md")
    assert "1 of 5 runs failed" in page.read_text()
    assert page.read_text().endswith("## Summary by small (local LLM, unverified)\n\n> grouped 1\n")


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


@pytest.fixture
def board_pipeline(worktree, tmp_path):
    """A pipeline that notes when it uses board-a."""
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(f"""
[pipelines.board]
directory = "{tmp_path}"
device = "board-a"
test = {{ unit = {{ command = ["sh", "-c", "echo start >> uses; sleep 0.7; echo end >> uses"] }}, end = {{ command = ["true"] }} }}
""")
    return tmp_path / "uses"


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


async def holder(client):
    devices = (await call(client, "get_devices"))["result"]
    [device] = [device for device in devices if device["name"] == "board-a"]
    return device["holder"]["agent"] if device["locked"] else None


def test_jobs_lock_the_device_and_take_turns(connect, board_pipeline):
    async def scenario():
        async with connect("claude") as claude, connect("codex") as codex:
            jobs = [
                (client, (await call(client, "delegate_work", pipeline="board", repeat=2))["job_id"])
                for client in (claude, claude, codex)
            ]
            results = [await call(client, "get_delegated_work", job_id=job, wait_seconds=30) for client, job in jobs]
            assert all(result["result"]["passed"] for result in results), results
            texts = [[entry["text"] for entry in result["record"]["results"]] for result in results]
            assert texts[0][0] == "board-a is locked for this job."
            assert "Waiting: board-a is locked by local LLM for claude" in texts[1][0] + texts[2][0]
            assert await holder(claude) is None

    asyncio.run(scenario())
    assert board_pipeline.read_text().split() == ["start", "end"] * 6


def test_agent_keeps_its_own_lock(connect, board_pipeline):
    async def scenario():
        async with connect("claude") as claude:
            await call(claude, "lock_device", device="board-a", purpose="debug")
            await call(claude, "delegate_work", pipeline="board", wait_seconds=20)
            assert await holder(claude) == "claude"
            await call(claude, "unlock_device", device="board-a")

            # Locking the device while a job uses it keeps it after the job.
            job = await call(claude, "delegate_work", pipeline="board")
            async with asyncio.timeout(10):
                while await holder(claude) != "local LLM for claude":
                    await asyncio.sleep(0.02)
            await call(claude, "lock_device", device="board-a", purpose="debug")
            done = await call(claude, "get_delegated_work", job_id=job["job_id"], wait_seconds=20)
            assert done["result"]["passed"] and await holder(claude) == "claude"

    asyncio.run(scenario())


def test_unknown_device(connect, board_pipeline, tmp_path):
    config = tmp_path / "devices.toml"
    config.write_text(config.read_text().replace('device = "board-a"', 'device = "board-x"'))
    assert "board-x" in delegate(connect, pipeline="board", worktree=None)
