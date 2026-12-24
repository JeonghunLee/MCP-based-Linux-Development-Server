"""Device locks between real server processes, one per agent connection."""

import asyncio
import subprocess
import sys

import pytest
from mcp import Client, StdioServerParameters
from mcp.types import Implementation


@pytest.fixture
def connect(tmp_path):
    config = tmp_path / "devices.toml"
    config.write_text(f'lock_dir = "{tmp_path}"\n[devices.board-a]\ndescription = "Board"\n[devices.board-b]\n')

    def _connect(agent):
        server = StdioServerParameters(
            command=sys.executable, args=["-m", "linux_dev_mcp"], env={"LINUX_DEV_MCP_CONFIG": str(config)}
        )
        return Client(server, client_info=Implementation(name=agent, version="1"), read_timeout_seconds=20)

    return _connect


def lock(client, device="board-a", **kwargs):
    return client.call_tool("lock_device", {"device": device, "purpose": "test", **kwargs})


def unlock(client, device="board-a"):
    return client.call_tool("unlock_device", {"device": device})


async def devices(client):
    result = await client.call_tool("get_devices", {})
    assert not result.is_error, result.content
    return {device["name"]: device for device in result.structured_content["result"]}


async def wait_until_free(client, device="board-a"):
    async with asyncio.timeout(10):
        while (await devices(client))[device]["locked"]:
            await asyncio.sleep(0.05)


def test_only_the_owner_can_unlock(connect):
    async def scenario():
        async with connect("codex") as codex, connect("claude") as claude:
            assert not (await devices(claude))["board-a"]["locked"]
            assert not (await lock(codex)).is_error

            denied = await lock(claude)
            assert denied.is_error
            assert "locked by codex for 'test'" in denied.content[0].text
            assert (await devices(claude))["board-a"]["holder"]["agent"] == "codex"
            assert not (await lock(claude, "board-b")).is_error

            assert (await unlock(claude)).is_error
            assert (await lock(claude)).is_error

            assert not (await unlock(codex)).is_error
            assert not (await lock(claude)).is_error

    asyncio.run(scenario())


def test_concurrent_requests_have_one_winner(connect):
    async def scenario():
        async with connect("a") as a, connect("b") as b, connect("c") as c, connect("d") as d:
            for _ in range(5):
                clients = [a, b, c, d]
                results = await asyncio.gather(*(lock(client) for client in clients))
                winners = [client for client, result in zip(clients, results) if not result.is_error]
                assert len(winners) == 1
                assert not (await unlock(winners[0])).is_error

    asyncio.run(scenario())


def test_lock_is_released_when_the_connection_closes(connect):
    async def scenario():
        async with connect("claude") as claude:
            async with connect("codex") as codex:
                assert not (await lock(codex)).is_error
                assert (await devices(claude))["board-a"]["locked"]
            await wait_until_free(claude)
            assert not (await lock(claude)).is_error

    asyncio.run(scenario())


def test_lock_expires_unless_extended(connect):
    async def scenario():
        async with connect("codex") as codex, connect("claude") as claude:
            await lock(codex, "board-a", timeout_seconds=1)
            await lock(codex, "board-b", timeout_seconds=1)
            assert not (await lock(codex, "board-b", timeout_seconds=60)).is_error

            await wait_until_free(claude, "board-a")
            await asyncio.sleep(0.5)
            assert (await devices(claude))["board-b"]["locked"]
            assert "may have expired" in (await unlock(codex, "board-a")).content[0].text

    asyncio.run(scenario())


def test_lock_excludes_flock_in_a_terminal(connect, tmp_path):
    lock_file = str(tmp_path / "board-a.lock")

    async def scenario():
        async with connect("codex") as codex:
            assert not (await lock(codex)).is_error
            assert subprocess.run(["flock", "-n", lock_file, "true"]).returncode == 1
            assert not (await unlock(codex)).is_error

            # cat holds the lock until its stdin closes; the echo shows that it is held.
            terminal = subprocess.Popen(
                ["flock", lock_file, "sh", "-c", "echo held; cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
            )
            with terminal:
                assert terminal.stdout.readline() == b"held\n"
                assert "outside the MCP server" in (await lock(codex)).content[0].text
                device = (await devices(codex))["board-a"]
                assert device["locked"] and device["holder"] is None
            assert not (await lock(codex)).is_error

    asyncio.run(scenario())


def test_rejects_unknown_devices_and_bad_timeouts(connect, tmp_path):
    async def scenario():
        async with connect("codex") as codex:
            assert "Unknown device" in (await lock(codex, "../board-a")).content[0].text
            assert (await lock(codex, timeout_seconds=0)).is_error
            (tmp_path / "devices.toml").unlink()
            result = await codex.call_tool("get_devices", {})
            assert "No device configuration" in result.content[0].text

    asyncio.run(scenario())
