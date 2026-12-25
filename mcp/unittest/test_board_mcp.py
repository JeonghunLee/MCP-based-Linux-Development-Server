"""The Target Board MCP: one process for each board that an agent has reserved."""

import asyncio
import os
import signal
import subprocess
import tty
from pathlib import Path

import pytest

from main_mcp.config import ToolError
from main_mcp.locks import main_client
from main_mcp.request_queue import LOG_BYTES


@pytest.fixture
def board(tmp_path, connect, monkeypatch):
    """A board with a serial port. Returns the board's end of the line."""
    master, slave = os.openpty()
    tty.setraw(slave)
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(f'\n[devices.board-s]\nserial = "{os.ttyname(slave)}"\n')
        config.write(f'[pipelines.boot]\ndirectory = "{tmp_path}"\ndevice = "board-s"\ntest = {{ boot = {{ expect = "ready" }}, end = {{ command = ["true"] }} }}\n')
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(tmp_path / "devices.toml"))
    yield master
    os.close(master)
    os.close(slave)


async def call(client, tool, **arguments):
    return await client.call_tool(tool, {"device": "board-s", **arguments})


async def ok(client, tool, **arguments):
    result = await call(client, tool, **arguments)
    assert not result.is_error, result.content
    return result.structured_content


def board_process(main_mcp):
    return main_mcp.sub_mcps.boards["board-s"].process._process


def test_the_process_exists_only_while_the_board_is_reserved(connect, board, main_mcp):
    async def scenario():
        async with connect("claude") as claude, connect("codex") as codex:
            await ok(claude, "lock_device", purpose="test")
            process = board_process(main_mcp)
            [claim] = main_mcp.registry.status()["claims"]
            assert process.poll() is None and process.pid != claim["pid"]
            await ok(claude, "unlock_device")
            assert process.poll() == 0 and not main_mcp.sub_mcps.boards

            await ok(codex, "lock_device", purpose="test")  # the serial port is free at once
            process = board_process(main_mcp)
        async with asyncio.timeout(10):  # the connection has closed
            while main_mcp.sub_mcps.boards or process.poll() is None:
                await asyncio.sleep(0.05)

    asyncio.run(scenario())


def test_a_job_that_was_cut_off_is_not_repeated(connect, board, main_mcp):
    async def scenario():
        async with connect("claude") as claude:
            await ok(claude, "lock_device", purpose="test")
            first = board_process(main_mcp)
            waiting = asyncio.create_task(call(claude, "read_uart_log", wait_for="never", timeout_seconds=50))
            queue = main_mcp.sub_mcps.boards["board-s"].queue
            async with asyncio.timeout(10):
                while "running" not in [request.state for request in queue._requests.values()]:
                    await asyncio.sleep(0.02)
            assert Path(f"/proc/{first.pid}/cmdline").read_bytes().rstrip(b"\0") == b"lnxdev-sub_mcp_boards board-s"
            os.kill(first.pid, signal.SIGKILL)
            result = await waiting
            assert result.is_error and "attempt 1" in result.content[0].text
            assert board_process(main_mcp).pid != first.pid
            assert (await ok(claude, "read_uart_log"))["text"] == ""  # the port is open again, with a new log
            os.write(board, b"hello")
            assert (await ok(claude, "read_uart_log", wait_for="hello"))["text"] == "hello"

    asyncio.run(scenario())


def test_a_pipeline_of_the_agent_uses_the_same_process(connect, board):
    async def scenario():
        async with connect("claude") as claude:
            await ok(claude, "lock_device", purpose="test")
            run = asyncio.create_task(claude.call_tool("run_pipeline", {"pipeline": "boot", "wait_seconds": 20}))
            await asyncio.sleep(1)
            os.write(board, b"ready")
            report = (await run).structured_content
            assert report["passed"], report
            assert (await ok(claude, "read_uart_log"))["text"] == "ready"  # still there after the run

    asyncio.run(scenario())


def test_only_the_one_who_has_reserved_the_board(connect, board, main_mcp):
    request = {
        "id": "x", "priority": "normal", "requested": 1, "limit": None, "by_priority": False, "parallel": 1,
        "body": {"action": "write_uart", "arguments": {"text": "x"}},
    }  # fmt: skip

    async def scenario():
        async with connect("claude") as claude:
            await ok(claude, "lock_device", purpose="test")
            with pytest.raises(ToolError, match="not locked by this connection"):
                main_client().request("submit", board="board-s", config="x", request=request)
            assert main_client().request("response", board="board-s", id="x")["state"] == "unknown"

    asyncio.run(scenario())


def test_a_command_uses_the_board_directly(connect, board, main_mcp):
    environment = {**os.environ, "PYTHONUNBUFFERED": "1"}
    command = ["python3", "-m", "pipeline_runner.pipeline_cli", "run", "boot", "--approved"]
    command[0] = str(Path(os.sys.executable))
    process = subprocess.Popen(command, env=environment, stdout=subprocess.PIPE, text=True)
    while not main_mcp.registry.owner("board-s"):
        assert process.poll() is None
    for _ in range(50):
        os.write(board, b"ready\n")
        try:
            process.wait(0.2)
            break
        except subprocess.TimeoutExpired:
            assert not main_mcp.sub_mcps.boards
    assert process.returncode == 0, process.stdout.read()
    process.stdout.close()


def test_each_board_has_its_own_log(connect, board, main_mcp, tmp_path):
    log = tmp_path / "sub_mcp" / "boards" / "board-s" / "log.txt"
    log.parent.mkdir(parents=True)
    log.write_text("x" * (LOG_BYTES + 1))

    async def scenario():
        async with connect("claude") as claude:
            await ok(claude, "lock_device", purpose="test")

    asyncio.run(scenario())
    assert log.read_text().endswith("sub_mcp.boards.board_mcp is started.\n") and len(log.read_text()) < 1000
    assert (log.parent / "log.old.txt").stat().st_size > LOG_BYTES
    message = {"board": "../x", "config": "", "request": {}}
    assert "invalid name" in main_mcp.sub_mcps.submit("client", os.getuid(), message)["error"]
