"""The request and response queue in the Main MCP, and the Local LLM MCP as a process of its own."""

import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from linux_dev_mcp.config import ToolError, load_local_llm_config
from linux_dev_mcp.main_mcp.locks import main_client
from linux_dev_mcp.main_mcp.request_queue import RequestQueue
from linux_dev_mcp.sub_mcp.local_llm.local_llm import run_task
from linux_dev_mcp.sub_mcp.local_llm.work_queue import ticket


@pytest.fixture
def ollama(tmp_path, monkeypatch):
    """A fake Ollama. A task with a number takes so many seconds. Returns the tasks, and those that were cut off."""
    seen, cut_off = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][-1]["content"]
            task = prompt.splitlines()[0].removeprefix("Task: ")
            seen.append(task)
            end = time.monotonic() + float(task.split()[-1])
            self.connection.setblocking(False)
            while time.monotonic() < end:
                try:
                    if not self.connection.recv(1, socket.MSG_PEEK):
                        cut_off.append(task)
                        return
                except BlockingIOError:
                    pass
                time.sleep(0.02)
            self.connection.setblocking(True)
            data = json.dumps({"message": {"content": "the answer"}, "done_reason": "stop"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config = tmp_path / "devices.toml"
    config.write_text(
        f'lock_dir = "{tmp_path}"\n[local_llm]\nurl = "http://127.0.0.1:{server.server_port}"\nmodel = "small"\n'
    )
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    yield seen, cut_off
    server.shutdown()
    server.server_close()


def ask(task):
    config = load_local_llm_config()
    with ticket(config, "test", task) as job:
        return run_task(job, config, config.model, task, [("text", "x")]).answers[0].answer


def in_background(task):
    answers = []

    def run():
        try:
            answers.append(ask(task))
        except ToolError as exc:
            answers.append(str(exc))

    thread = threading.Thread(target=run)
    thread.start()
    return thread, answers


def eventually(check, seconds=15):
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline
        time.sleep(0.02)


def test_the_local_llm_mcp_is_started_again(main_mcp, ollama):
    seen, _ = ollama
    assert main_mcp.sub_mcps.local_llm.process._process is None  # not before the first request
    assert ask("first 0") == "the answer"
    first = main_mcp.sub_mcps.local_llm.process._process.pid
    thread, answers = in_background("second 1")
    eventually(lambda: "second 1" in seen)
    os.kill(first, signal.SIGKILL)
    thread.join(20)
    assert answers == ["the answer"] and seen == ["first 0", "second 1", "second 1"]
    assert main_mcp.sub_mcps.local_llm.process._process.pid != first


def test_a_request_that_stops_it_twice_is_given_up(main_mcp, ollama):
    seen, _ = ollama
    thread, answers = in_background("bad 20")
    for times in (1, 2):
        eventually(lambda: len(seen) == times)
        os.kill(main_mcp.sub_mcps.local_llm.process._process.pid, signal.SIGKILL)
    thread.join(20)
    assert "(attempt 2)" in answers[0]
    assert ask("next 0") == "the answer"


def test_a_local_llm_mcp_that_hangs_is_started_again(main_mcp, ollama, monkeypatch):
    seen, _ = ollama
    assert ask("first 0") == "the answer"
    first = main_mcp.sub_mcps.local_llm.process._process.pid
    os.kill(first, signal.SIGSTOP)
    main_mcp.sub_mcps.local_llm.process._last_sign -= 60
    assert ask("second 0") == "the answer"
    assert main_mcp.sub_mcps.local_llm.process._process.pid != first


def test_requests_of_an_agent_that_is_gone_are_stopped(main_mcp, ollama):
    seen, cut_off = ollama
    code = (
        "from linux_dev_mcp.config import load_local_llm_config as load\n"
        "from linux_dev_mcp.sub_mcp.local_llm.local_llm import run_task\n"
        "from linux_dev_mcp.sub_mcp.local_llm.work_queue import ticket\n"
        "with ticket(load(), 'gone', 'x') as job: run_task(job, load(), 'small', 'long 30', [('text', 'x')])\n"
    )
    process = subprocess.Popen([sys.executable, "-c", code])
    eventually(lambda: seen == ["long 30"])
    process.kill()
    process.wait()
    start = time.monotonic()
    assert ask("next 0") == "the answer"
    assert time.monotonic() - start < 10 and cut_off == ["long 30"]


def test_a_restart_of_the_main_mcp_loses_no_request(main_mcp, ollama):
    seen, _ = ollama
    main_mcp.server_close()  # this test needs one that can be killed
    main_mcp.shutdown()

    def serve():
        command = [sys.executable, "-m", "linux_dev_mcp.main_mcp.main_mcp", "serve"]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
        assert "is running" in process.stdout.readline()
        return process

    first = serve()
    running, answers = in_background("running 1")
    eventually(lambda: seen == ["running 1"])
    waiting, more = in_background("waiting 0")
    time.sleep(0.3)
    first.kill()
    first.communicate()
    second = serve()
    try:
        running.join(20)
        waiting.join(20)
        assert answers == more == ["the answer"]
        assert seen == ["running 1", "running 1", "waiting 0"]  # in the order of the requests
    finally:
        second.terminate()
        second.communicate(timeout=10)


def test_only_the_sub_mcp_takes_requests(main_mcp, ollama):
    assert ask("first 0") == "the answer"
    for message in ({"action": "take", "seconds": 0}, {"action": "respond", "id": "x", "response": {}}):
        fields = {name: value for name, value in message.items() if name != "action"}
        with pytest.raises(ToolError, match="only a Sub MCP"):
            main_client().request(message["action"], **fields)


def entry(name, requested, **changes):
    settings = {"priority": "normal", "limit": None, "by_priority": False, "parallel": 1}
    return {"id": name, "requested": requested, "body": {"n": name}, **settings, **changes}


def test_a_sub_mcp_that_ended_gets_no_request():
    queue, taken = RequestQueue(), []
    old = threading.Thread(target=lambda: taken.append(queue.take(1)))  # its connection still waits
    old.start()
    time.sleep(0.2)
    queue.start_again()
    queue.submit("a", entry("new", 1))
    old.join()
    assert taken[0]["request"] is None
    assert queue.take(0)["request"]["id"] == "new"


def test_order_places_and_limit():
    queue = RequestQueue()
    assert queue.submit("a", entry("place", 1, body=None))["ok"]
    queue.submit("a", entry("late", 3))
    queue.submit("b", entry("early", 2))
    assert queue.submit("b", entry("too many", 4, limit=3)) == {"ok": False, "waiting": 3}
    assert queue.take(0)["request"]["id"] == "early"  # a place without input does not hold up the others
    assert queue.take(0)["request"] is None  # one at a time
    queue.submit("a", entry("place", 1))
    queue.respond("early", {"answers": []})
    assert queue.response("a", "early")["state"] == "unknown"  # it belongs to someone else
    assert queue.response("b", "early")["response"] == {"answers": []}
    assert queue.take(0)["request"]["id"] == "place"
    queue.forget("a")
    assert queue.waiting()["waiting"] == 0 and queue.take(0)["cancelled"] == ["place"]
    queue.respond("place", {})
    queue.submit("b", entry("low", 5, by_priority=True, priority="low"))
    queue.submit("b", entry("high", 6, by_priority=True, priority="high"))
    assert queue.take(0)["request"]["id"] == "high"
