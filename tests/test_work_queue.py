"""The queue of the local LLM across agent connections."""

import asyncio
import json
import os
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


@pytest.fixture
def ollama(tmp_path, connect):
    """Configure a fake Ollama that takes a moment, and return the tasks in the order they arrive."""
    order = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][-1]["content"]
            order.append(prompt.splitlines()[0].removeprefix("Task: "))
            time.sleep(0.8)
            data = json.dumps({"message": {"content": "the answer"}, "done_reason": "stop"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except BrokenPipeError:
                pass

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(f'\n[local_llm]\nurl = "http://127.0.0.1:{server.server_port}"\nmodel = "small"\n')
    yield order
    server.shutdown()
    server.server_close()


async def ask(client, task, priority="normal"):
    result = await client.call_tool("ask_local_llm", {"task": task, "text": "x", "priority": priority})
    assert not result.is_error, result.content
    return result.structured_content["job_id"]


async def jobs(client):
    return (await client.call_tool("get_local_llm_jobs", {})).structured_content["result"]


@pytest.mark.parametrize(
    ("queue", "expected"), [("fifo", ["a", "low", "b", "high"]), ("priority", ["a", "high", "b", "low"])]
)
def test_order_across_agents(connect, ollama, tmp_path, queue, expected):
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(f'queue = "{queue}"\n')

    async def scenario():
        async with connect("claude") as claude, connect("codex") as codex:
            await ask(claude, "a")
            async with asyncio.timeout(10):
                while (await jobs(claude))[0]["status"] != "running":  # so the next ones have to wait
                    await asyncio.sleep(0.02)
            await ask(claude, "low", "low")
            await ask(codex, "b")
            last = await ask(codex, "high", "high")
            open_jobs = await jobs(claude)
            assert [(job["who"], job["what"], job["status"]) for job in open_jobs] == [
                ("claude", "a", "running"),
                ("claude", "low", "waiting"),
                ("codex", "b", "waiting"),
                ("codex", "high", "waiting"),
            ]
            for client, job_id in ((codex, last), (codex, 1), (claude, 2)):
                done = await client.call_tool("get_local_llm_result", {"job_id": job_id, "wait_seconds": 20})
                record = done.structured_content["record"]
                assert record["status"] == "finished" and [r["text"] for r in record["results"]] == ["the answer"]
                assert record["requested_at"] <= record["started_at"] <= record["finished_at"]
            assert {job["status"] for job in await jobs(codex)} == {"finished"}

    asyncio.run(scenario())
    assert ollama == expected


def test_busy_queue_is_left_to_the_agent(connect, ollama, tmp_path):
    with (tmp_path / "devices.toml").open("a") as config:
        config.write("queue_limit = 1\n")

    async def scenario():
        async with connect("claude") as claude, connect("codex") as codex:
            await ask(claude, "a")
            async with asyncio.timeout(10):
                while ollama != ["a"]:
                    await asyncio.sleep(0.02)
            await ask(claude, "b")
            result = await codex.call_tool("ask_local_llm", {"task": "c", "text": "x"})
            assert result.is_error and "Do this task yourself" in result.content[0].text
            await claude.call_tool("get_local_llm_result", {"job_id": 2, "wait_seconds": 20})
            await ask(codex, "c")  # there is room again

    asyncio.run(scenario())


def test_collect_logs_and_report(connect, ollama, tmp_path):
    (tmp_path / "secret").write_text("key")
    files = ["/proc/loadavg", "/proc/self/environ", f"/proc/self/root{tmp_path}/secret", str(tmp_path / "boot.log")]
    (tmp_path / "boot.log").write_text("boot ok\n")
    with (tmp_path / "devices.toml").open("r+") as config:
        text = config.read()
        config.seek(0)
        config.write(f'result_dir = "{tmp_path}/result"\n{text}')

    async def scenario():
        async with connect("codex") as codex:
            result = await codex.call_tool("collect_logs", {"request": "check", "uart_device": "board-a"})
            assert result.is_error  # not locked
            arguments = {"request": "check the boot log and proc", "files": files, "wait_seconds": 20}
            done = (await codex.call_tool("collect_logs", arguments)).structured_content
            results = done["record"]["results"]
            assert [r["name"] for r in results[:4]] == files
            assert results[0]["text"].count("/") == 1 and results[3]["text"] == "boot ok\n"
            assert "Not read" in results[1]["text"] and "leads out" in results[2]["text"]
            assert results[4]["text"] == "the answer"
            report = (await codex.call_tool("get_local_llm_report", {"id": done["record"]["id"]})).content[0].text
            assert report.startswith("A. AI Agent: codex\nB. Date and Time: 20")
            assert "C. Request\n   1. Request: check the boot log and proc\n   1. Request Time: 20" in report
            assert "   4. Result: " in report and "      boot ok\n   4. Result Time: 20" in report
            [saved] = (tmp_path / "result" / "reports").iterdir()
            assert saved.read_text() == report

    asyncio.run(scenario())


def test_jobs_of_a_killed_server_do_not_block_others(connect, ollama, tmp_path):
    async def scenario():
        async with connect("codex") as codex:
            try:
                async with connect("claude") as claude:
                    await ask(claude, "lost")
                    async with asyncio.timeout(10):
                        while ollama != ["lost"]:
                            await asyncio.sleep(0.02)
                    [path] = (tmp_path / f"linux-dev-mcp-queue-{os.getuid()}").glob("*.json")
                    os.kill(json.loads(path.read_text())["pid"], signal.SIGKILL)
            except Exception:
                pass  # the connection is gone
            job_id = await ask(codex, "next")
            done = await codex.call_tool("get_local_llm_result", {"job_id": job_id, "wait_seconds": 20})
            assert done.structured_content["finished"]
            assert [(job["what"], job["status"]) for job in await jobs(codex)] == [
                ("next", "finished"),
                ("lost", "interrupted"),
            ]

    asyncio.run(scenario())


def test_bad_queue_setting(connect, ollama, tmp_path):
    with (tmp_path / "devices.toml").open("a") as config:
        config.write('queue = "random"\n')

    async def scenario():
        async with connect("claude") as claude:
            result = await claude.call_tool("get_local_llm", {})
            assert result.is_error and '"fifo" or "priority"' in result.content[0].text

    asyncio.run(scenario())
