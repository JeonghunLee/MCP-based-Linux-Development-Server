"""Serial devices, using a pseudo terminal in place of a real port."""

import asyncio
import os
import tty

import pytest


@pytest.fixture
def board(tmp_path, connect):
    """Add board-s to the configuration and return the board's end of its serial line."""
    master, slave = os.openpty()
    tty.setraw(slave)
    link = tmp_path / "ttyBOARD"
    link.symlink_to(os.ttyname(slave))
    with (tmp_path / "devices.toml").open("a") as config:
        config.write(f'\n[devices.board-s]\nserial = "{link}"\nbaudrate = 9600\n')
    yield master
    for fd in (master, slave):
        try:
            os.close(fd)
        except OSError:
            pass


async def call(client, tool, **kwargs):
    return await client.call_tool(tool, {"device": "board-s", **kwargs})


def test_serial_port(connect, board):
    async def scenario():
        async with connect("codex") as codex:
            assert (await call(codex, "read_uart_log")).is_error  # not locked

            assert not (await call(codex, "lock_device", purpose="test")).is_error
            os.write(board, b"login: ")
            log = (await call(codex, "read_uart_log", wait_for="login: ")).structured_content
            assert log == {"text": "login: ", "truncated": False, "running": True}

            assert not (await call(codex, "write_uart", text="root\r")).is_error
            assert os.read(board, 100) == b"root\r"

            # Extending the lock keeps the port and its log.
            assert not (await call(codex, "lock_device", purpose="test")).is_error
            assert (await call(codex, "read_uart_log")).structured_content["text"] == "login: "

            os.write(board, b"x" * 3000 + b"y" * 40000 + b"end")
            log = (await call(codex, "read_uart_log", wait_for="end")).structured_content
            assert log["truncated"] and len(log["text"]) == 32 * 1024 and "x" not in log["text"]

            result = await call(codex, "reset_target")
            assert "It needs openocd in devices.toml, or target" in result.content[0].text

            # A new lock starts a new log.
            assert not (await call(codex, "unlock_device")).is_error
            assert not (await call(codex, "lock_device", purpose="test")).is_error
            assert (await call(codex, "read_uart_log")).structured_content["text"] == ""

    asyncio.run(scenario())


def test_local_llm_listens_without_a_lock_of_the_agent(connect, board, tmp_path):
    with (tmp_path / "devices.toml").open("a") as config:
        config.write('[local_llm]\nmodel = "small"\n')

    async def scenario():
        async with connect("codex") as codex, connect("claude") as claude:
            arguments = {"request": "log", "uart_device": "board-s", "uart_seconds": 2, "analyze": False}
            job = (await codex.call_tool("collect_logs", arguments)).structured_content
            async with asyncio.timeout(10):
                while "locked by local LLM for codex" not in (await call(claude, "lock_device", purpose="x")).content[0].text:
                    await asyncio.sleep(0.05)
            os.write(board, b"boot ok")
            arguments = {"job_id": job["job_id"], "wait_seconds": 20}
            done = (await codex.call_tool("get_local_llm_result", arguments)).structured_content
            assert done["record"]["results"][-1]["text"] == "boot ok"
            assert not (await call(claude, "lock_device", purpose="x")).is_error

    asyncio.run(scenario())


def test_missing_port_does_not_keep_the_lock(connect, board, tmp_path):
    (tmp_path / "ttyBOARD").unlink()

    async def scenario():
        async with connect("codex") as codex:
            result = await call(codex, "lock_device", purpose="test")
            assert "Cannot open serial port" in result.content[0].text
            devices = (await codex.call_tool("get_devices", {})).structured_content["result"]
            [device] = [device for device in devices if device["name"] == "board-s"]
            assert device["uart"] and not device["gdb"] and not device["locked"]

    asyncio.run(scenario())
