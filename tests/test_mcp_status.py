"""What agents see of each Sub MCP while boards, instruments, and tools are in use."""

import asyncio
import subprocess
import sys

import pytest

from linux_dev_mcp.config import load_pipelines
from linux_dev_mcp.devices import used_mcps

EXTRA = """
[devices.meter]
description = "Script-controlled meter"

[pipelines.measure]
directory = "DIR"
device = "sim-1"
build = { wait = { command = ["sh", "-c", "until [ -e go ]; do sleep 0.05; done"], timeout_seconds = 20 } }
test = { voltage = { command = ["true"], uses = ["meter"] } }

[pipelines.debug]
directory = "DIR"
device = "sim-1"
firmware = "x.elf"
test = { stack = { gdb = ["bt"], expect = "main" }, time = { profile_seconds = 1 } }

[pipelines.unit]
directory = "DIR"
test = { all = { command = ["true"] } }
"""


@pytest.fixture
def config(tmp_path, connect, monkeypatch):
    path = tmp_path / "devices.toml"
    with path.open("a") as file:
        file.write(EXTRA.replace("DIR", str(tmp_path)))
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(path))


async def read(client):
    result = await client.call_tool("get_mcp_status", {})
    assert not result.is_error, result.content
    return {entry["name"]: (entry["status"], entry["used_by"]) for entry in result.structured_content["result"]}


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


def test_which_sub_mcps_belong_to_a_pipeline(config):
    pipelines, _ = load_pipelines()
    assert used_mcps(pipelines["measure"]) == ["Build MCP", "Target Board MCP sim-1", "Equipment MCP meter"]
    assert used_mcps(pipelines["debug"]) == ["Profiling MCP", "Debug MCP", "Target Board MCP sim-1"]
    assert used_mcps(pipelines["unit"]) == ["Build MCP"]


def test_status_during_a_lock_and_a_pipeline(config, connect, tmp_path):
    async def scenario():
        async with connect("claude") as claude, connect("codex") as codex:
            before = await read(codex)
            assert {status for status, _ in before.values()} == {"idle"}
            assert {"Build MCP", "Debug MCP", "Target Board MCP sim-1", "Equipment MCP meter"} <= set(before)

            await call(claude, "lock_device", device="sim-1", purpose="find a crash")
            locked = await read(codex)
            assert locked["Target Board MCP sim-1"] == ("busy", ["claude: find a crash"])
            assert locked["Build MCP"] == ("idle", [])

            await call(claude, "run_pipeline", pipeline="measure")
            async with asyncio.timeout(10):
                while "build.wait" not in str((running := await read(codex))["Build MCP"]):
                    await asyncio.sleep(0.05)
            for name in ("Build MCP", "Target Board MCP sim-1", "Equipment MCP meter"):
                status, [user] = running[name]
                assert status == "pipeline"
                assert user.startswith("pipeline/measure in ") and user.endswith("run-001, build.wait")
            assert running["Debug MCP"] == ("idle", [])

            command = [sys.executable, "-m", "linux_dev_mcp.main_mcp", "status"]
            text = (await asyncio.to_thread(subprocess.run, command, capture_output=True, text=True, timeout=20)).stdout
            assert "  pipeline  Equipment MCP meter\n" in text and "  idle      Debug MCP\n" in text

            (tmp_path / "go").touch()
            assert (await call(claude, "get_pipeline_result", run_id=1, wait_seconds=20))["passed"]
            async with asyncio.timeout(10):  # the run is released right after its result
                while (after := await read(codex))["Build MCP"][0] != "idle":
                    await asyncio.sleep(0.05)
            assert after["Equipment MCP meter"] == ("idle", [])
            assert after["Target Board MCP sim-1"][0] == "busy"  # the lock of the agent stays

    asyncio.run(scenario())
