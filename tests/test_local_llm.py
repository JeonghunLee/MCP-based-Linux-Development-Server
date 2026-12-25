"""Local LLM tools against a fake Ollama server."""

import asyncio
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from linux_dev_mcp.sub_mcp.local_llm.local_llm import extract_file, split_text


@pytest.fixture
def ollama(tmp_path, connect):
    """Run a fake Ollama and configure it. Returns the received requests."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.reply(200, {"models": [{"name": "small:1b"}, {"name": "big:7b"}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            prompt = body["messages"][-1]["content"]
            if body["model"] not in ("small:1b", "big:7b"):
                self.reply(404, {"error": "model not found"})
            elif prompt.count("dense") > 100:
                self.reply(400, {"error": "request (9 tokens) exceeds the available context size (1 tokens)"})
            elif "only-thinking" in prompt:
                self.reply(200, {"message": {"content": "", "thinking": "hmm"}, "done_reason": "length"})
            else:
                if "slow" in prompt:
                    time.sleep(1.5 if "slow-ish" in prompt else 3)
                if "Reply with the complete content" in prompt:
                    self.reply(200, {"message": {"content": "Sure:\n```c\nint a;\n```\n"}, "done_reason": "stop"})
                    return
                answer = f" found {prompt.count('ERROR')} "
                self.reply(200, {"message": {"content": answer, "thinking": "hmm"}, "done_reason": "stop"})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(
            f'\n[local_llm]\nurl = "http://127.0.0.1:{server.server_port}/"\nmodel = "small:1b"\n'
            "context_tokens = 1024\ntimeout_seconds = 2\n"
        )
    yield requests
    server.shutdown()
    server.server_close()


def run(connect, *calls):
    async def scenario():
        async with connect("claude") as client:
            return [await client.call_tool(tool, arguments) for tool, arguments in calls]

    return asyncio.run(scenario())


def ask(**arguments):
    return "ask_local_llm", {"task": "Count the errors", "wait_seconds": 10, **arguments}


def test_model_is_configurable(connect, ollama, tmp_path):
    info, default, other, missing = run(
        connect, ("get_local_llm", {}), ask(text="ERROR"), ask(text="x", model="big:7b"), ask(text="x", model="nope")
    )
    assert info.structured_content["model"] == "small:1b"
    assert info.structured_content["installed_models"] == ["big:7b", "small:1b"]
    assert default.structured_content["result"] == {
        "model": "small:1b",
        "written_file": None,
        "answers": [{"source": "text, lines 1-1", "answer": "found 1", "cut_off": False}],
        "unprocessed": [],
    }
    assert other.structured_content["result"]["model"] == "big:7b"
    assert "model not found" in missing.content[0].text
    assert [request["model"] for request in ollama] == ["small:1b", "big:7b", "nope"]
    assert ollama[0]["options"]["num_ctx"] == 1024 and ollama[0]["truncate"] is False


def test_configuration_change_applies_to_the_next_call(connect, ollama, tmp_path):
    async def scenario():
        config = tmp_path / "devices.toml"
        async with connect("claude") as client:
            await client.call_tool(*ask(text="x"))
            config.write_text(config.read_text().replace("small:1b", "big:7b"))
            return (await client.call_tool(*ask(text="x"))).structured_content["result"]["model"]

    assert asyncio.run(scenario()) == "big:7b"


def test_long_file_is_split(connect, ollama, tmp_path):
    log = tmp_path / "boot.log"
    log.write_text("\n".join(["ok"] * 400 + ["ERROR"] * 3))
    [result] = run(connect, ask(files=[str(log)]))
    answers = result.structured_content["result"]["answers"]
    assert [answer["source"] for answer in answers] == [f"{log}, lines 1-341", f"{log}, lines 342-403"]
    assert [answer["answer"] for answer in answers] == ["found 0", "found 3"]


def test_part_that_does_not_fit_is_halved(connect, ollama):
    [result] = run(connect, ask(text="\n".join(["dense"] * 160)))
    assert [answer["source"] for answer in result.structured_content["result"]["answers"]] == [
        "text, lines 1-80",
        "text, lines 81-160",
    ]


def test_timeout_keeps_finished_answers(connect, ollama):
    partial, nothing = run(connect, ask(text="a" * 1020 + "\nslow\n" + "b" * 1020), ask(text="slow"))
    assert [answer["source"] for answer in partial.structured_content["result"]["answers"]] == ["text, lines 1-1"]
    assert partial.structured_content["result"]["unprocessed"] == ["text, lines 2-2", "text, lines 3-3"]
    assert "did not answer within 2 seconds" in nothing.content[0].text


def test_agent_works_while_the_local_llm_is_busy(connect, ollama):
    async def scenario():
        async with connect("claude") as client:

            async def call(tool, **arguments):
                result = await client.call_tool(tool, arguments)
                assert not result.is_error, result.content
                return result.structured_content

            start = time.monotonic()
            first = await call("ask_local_llm", task="Count", text="slow-ish ERROR")
            second = await call("ask_local_llm", task="Count", text="ERROR ERROR")
            record = first.pop("record")
            assert first == {"job_id": 1, "finished": False, "result": None}
            assert (record["who"], record["what"], record["finished_at"]) == ("claude", "Count", None)
            assert not second["finished"]

            # Even while one call waits for the answer, other tools respond.
            waiting = asyncio.create_task(call("get_local_llm_result", job_id=1, wait_seconds=10))
            await call("get_system_info")
            assert not (await call("lock_device", device="board-a", purpose="test")).get("finished")
            assert not waiting.done() and time.monotonic() - start < 1

            done = await waiting
            assert done["finished"] and done["result"]["answers"][0]["answer"] == "found 1"
            done = await call("get_local_llm_result", job_id=2, wait_seconds=10)
            assert done["result"]["answers"][0]["answer"] == "found 2"
            assert (await client.call_tool("get_local_llm_result", {"job_id": 9})).is_error

    asyncio.run(scenario())


def test_parallel_jobs(connect, ollama, tmp_path):
    config = tmp_path / "devices.toml"
    config.write_text(config.read_text() + "parallel_jobs = 2\n")

    async def scenario():
        async with connect("claude") as client:
            await client.call_tool(*ask(text="x"))  # starts the Local LLM MCP
            start = time.monotonic()
            for _ in range(2):
                await client.call_tool("ask_local_llm", {"task": "Count", "text": "slow-ish"})
            for job_id in (2, 3):
                result = await client.call_tool("get_local_llm_result", {"job_id": job_id, "wait_seconds": 10})
                assert result.structured_content["finished"]
            return time.monotonic() - start

    assert asyncio.run(scenario()) < 2.5  # each job takes 1.5 seconds


def test_write_file(connect, ollama, tmp_path):
    worktree = tmp_path / "project-ollama"
    (worktree / ".git").mkdir(parents=True)
    (worktree / "out").symlink_to(tmp_path)
    config = tmp_path / "devices.toml"

    def write(name):
        return ask(text="x", output_file=str(worktree / name))

    [result] = run(connect, write("a.c"))
    assert "Set output_dir" in result.content[0].text

    config.write_text(config.read_text() + f'output_dir = "{worktree}"\n')
    good, *bad = run(
        connect, write("a.c"), write("../a.c"), write("out/a.c"), write(".git/config"), write("no/a.c"), write("")
    )
    assert good.structured_content["result"]["written_file"] == str(worktree / "a.c")
    assert (worktree / "a.c").read_text() == "int a;\n"
    messages = ("only write files in", "only write files in", "hidden", "existing directory", "only write files in")
    for result, message in zip(bad, messages, strict=True):
        assert result.is_error and message in result.content[0].text
    assert not (tmp_path / "a.c").exists()

    [result] = run(connect, ask(text="only-thinking", output_file=str(worktree / "b.c")))
    assert result.is_error and not (worktree / "b.c").exists()


def test_extract_file():
    assert extract_file("```python\nx = 1\n```", False) == "x = 1\n"
    assert extract_file("x = 1", False) == "x = 1\n"
    page = "# Title\n\n```bash\nls\n```"
    assert extract_file(page, True) == page + "\n"  # the fence belongs to the page


def test_errors(connect, ollama, tmp_path):
    (tmp_path / ".env").write_text("TOKEN=1")
    (tmp_path / "link").symlink_to(tmp_path / ".env")
    (tmp_path / "firmware.bin").write_bytes(b"\0\1")
    cases = [
        ({"text": "only-thinking"}, "used up its context"),
        ({"files": ["notes.txt"]}, "absolute path"),
        ({"files": [str(tmp_path / "missing.txt")]}, "No file"),
        ({"files": [str(tmp_path / ".env")]}, "hidden"),
        ({"files": [str(tmp_path / "link")]}, "hidden"),
        ({"files": [str(tmp_path / "firmware.bin")]}, "not a text file"),
        ({"text": "x\n" * 60_000}, "at most 50"),
    ]
    for result, (arguments, message) in zip(run(connect, *(ask(**a) for a, _ in cases)), cases, strict=True):
        assert result.is_error and message in result.content[0].text, arguments


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ("", "No [local_llm] table"),
        ("[local_llm]", "needs a model"),
        ('[local_llm]\nmodel = "a"\nurl = "file:///etc/passwd"', "must look like"),
        ('[local_llm]\nmodel = "a"\ntimeout_seconds = "5"', "type int"),
        ('[local_llm]\nmodle = "a"', "Unknown"),
        ('[local_llm]\nmodel = "a"\nurl = "http://127.0.0.1:9"', "Ollama at http://127.0.0.1:9"),
    ],
)
def test_bad_configuration(connect, tmp_path, settings, message):
    with (tmp_path / "devices.toml").open("a") as config:
        config.write("\n" + settings)
    [result] = run(connect, ("get_local_llm", {}))
    assert result.is_error and message in result.content[0].text


def test_split_text_keeps_every_line():
    text = "a\n\n" + "b" * 50 + "\nc\n"
    parts = split_text("log", text, 10)
    assert "\n".join(line for part in parts for line in part.lines) == text
    assert [part.source for part in parts] == ["log, lines 1-2", "log, lines 3-3", "log, lines 4-5"]
