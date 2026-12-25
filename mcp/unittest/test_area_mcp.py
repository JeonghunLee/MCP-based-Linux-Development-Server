"""The Build MCP and the Profiling MCP: processes of their own that need no board."""

import asyncio
import json
import os
import signal
import sys
from pathlib import Path

import pytest

from main_mcp.config import ToolError
from main_mcp.locks import main_client

PIPELINES = """
[pipelines.good]
directory = "DIR"
device = "board-a"
build = { compile = { command = ["my-compiler"] } }
test = { never = { command = ["touch", "tested"] } }

[pipelines.bad]
directory = "DIR"
build = { compile = { command = ["sh", "-c", "echo 'main.c:3: error: no such thing'; exit 2"] }, link = { command = ["true"] } }

[pipelines.slow]
directory = "DIR"
build = { compile = { command = ["sh", "-c", "echo $$ > pid; exec sleep 60"] }, link = { command = ["true"] } }

[pipelines.tests-only]
directory = "DIR"
test = { all = { command = ["true"] } }
"""


@pytest.fixture
def project(tmp_path, connect, monkeypatch):
    path = tmp_path / "devices.toml"
    text = path.read_text()
    path.write_text(f'result_dir = "{tmp_path}/result"\n{text}{PIPELINES.replace("DIR", str(tmp_path))}')
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(path))
    return tmp_path


async def ok(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


async def until(condition):
    async with asyncio.timeout(15):
        while not (value := condition()):
            await asyncio.sleep(0.05)
    return value


def area_process(main_mcp, name):
    [sub_mcp] = [sub_mcp for (area, _), sub_mcp in main_mcp.sub_mcps.areas.items() if area == name]
    return sub_mcp.process._process


def running(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except OSError:
        return False


def started(project):
    """Return the PID of the slow compiler."""
    path = project / "pid"
    return path.exists() and path.read_text().strip()


async def mcp_status(client, name):
    [entry] = [entry for entry in (await ok(client, "get_mcp_status"))["result"] if entry["name"] == name]
    return entry


def test_build_only(connect, project, main_mcp, monkeypatch):
    """The compiler is only in the search path of the agent, not in that of the Main MCP."""
    tools = project / "tools"
    tools.mkdir()
    (tools / "my-compiler").write_text("#!/bin/sh\necho 'main.c:1: warning: unused'\n")
    (tools / "my-compiler").chmod(0o755)
    from mcp import Client, StdioServerParameters

    environment = {"LINUX_DEV_MCP_CONFIG": str(project / "devices.toml"), "PATH": f"{tools}:{os.environ['PATH']}"}
    server = StdioServerParameters(command=sys.executable, args=["-m", "main_mcp"], env=environment)

    async def scenario():
        async with Client(server, read_timeout_seconds=30) as client:
            build = await ok(client, "build_project", pipeline="good", wait_seconds=20)
            assert build["finished"] and build["report"]["passed"], build
            [step] = build["report"]["steps"]
            assert step["issues"][0]["level"] == "warning"
            assert Path(step["log"]).read_text().startswith("main.c:1")
            assert not (project / "tested").exists()
            again = await ok(client, "get_build_status", build_id=build["build_id"])
            assert again == build

    asyncio.run(scenario())
    [job] = (project / "result").iterdir()
    assert job.name.endswith("-good-build")  # does not count as a run of the pipeline
    assert json.loads((job / "report.json").read_text())["device"] is None
    assert area_process(main_mcp, "build").poll() is None


def test_failed_build_and_wrong_names(connect, project):
    async def scenario():
        async with connect("claude") as client:
            report = (await ok(client, "build_project", pipeline="bad", wait_seconds=20))["report"]
            assert not report["passed"] and report["run_id"] == 1
            assert [step["status"] for step in report["steps"]] == ["failed", "skipped"]
            assert "no such thing" in report["steps"][0]["issues"][0]["text"]
            for name, reason in (("tests-only", "no build steps"), ("nope", "Unknown pipeline")):
                result = await client.call_tool("build_project", {"pipeline": name})
                assert result.is_error and reason in result.content[0].text
            assert (await client.call_tool("get_build_status", {"build_id": 9})).is_error

    asyncio.run(scenario())


def test_one_build_at_a_time_and_it_ends_with_the_agent(connect, project, main_mcp):
    async def scenario():
        async with connect("codex") as codex:
            async with connect("claude") as claude:
                assert not (await ok(claude, "build_project", pipeline="slow"))["finished"]
                pid = await until(lambda: started(project))
                status = await mcp_status(codex, "Build MCP")
                assert status["status"] == "busy" and "build.compile" in status["used_by"][0]
                [job] = (await ok(codex, "get_job_status"))["result"]
                assert (job["agent"], job["purpose"]) == ("claude", "build")
                for tool in ("build_project", "run_pipeline"):
                    result = await codex.call_tool(tool, {"pipeline": "slow", "wait_seconds": 10})
                    assert result.is_error and "locked by claude" in result.content[0].text
            await until(lambda: not running(pid))
            await until(lambda: not main_mcp.registry.status()["claims"])
            assert (await mcp_status(codex, "Build MCP"))["status"] == "idle"

    asyncio.run(scenario())


def test_a_build_that_was_cut_off_is_not_repeated(connect, project, main_mcp):
    async def scenario():
        async with connect("claude") as client:
            await ok(client, "build_project", pipeline="slow")
            pid = await until(lambda: started(project))
            first = area_process(main_mcp, "build")
            assert Path(f"/proc/{first.pid}/cmdline").read_bytes().rstrip(b"\0") == b"lnxdev-sub_mcp_build"
            os.kill(first.pid, signal.SIGKILL)
            result = await client.call_tool("get_build_status", {"build_id": 1, "wait_seconds": 15})
            assert result.is_error and "attempt 1" in result.content[0].text
            await until(lambda: not running(pid))
            assert area_process(main_mcp, "build").pid != first.pid
            # The next one works, and the pipeline is not blocked.
            report = (await ok(client, "build_project", pipeline="bad", wait_seconds=20))["report"]
            assert report["steps"][0]["status"] == "failed"

    asyncio.run(scenario())


def test_profiling(connect, project, main_mcp):
    async def scenario():
        async with connect("claude") as client:
            processes = (await ok(client, "get_memory_usage", limit=3))["result"]
            assert len(processes) == 3 and processes[0]["resident_bytes"] >= processes[1]["resident_bytes"]
            assert area_process(main_mcp, "profiling").poll() is None
            assert (await mcp_status(client, "Profiling MCP"))["status"] != "busy"
            result = await client.call_tool("get_cpu_profile", {"pid": 2**22 + 1})
            assert result.is_error and "No process" in result.content[0].text

    asyncio.run(scenario())


def test_unknown_area_is_refused(project):
    with pytest.raises(ToolError, match="unknown area"):
        main_client().request("submit", area="shell", config="x", request={})
    assert main_client().request("jobs")["areas"] == {"build": 0, "profiling": 0}


def test_processes_end_with_the_main_mcp(connect, project, main_mcp):
    async def scenario():
        async with connect("claude") as client:
            await ok(client, "build_project", pipeline="slow")
            pid = await until(lambda: started(project))
            process = area_process(main_mcp, "build")
            await asyncio.to_thread(main_mcp.sub_mcps.close)
            assert process.poll() == 0
            await until(lambda: not running(pid))

    asyncio.run(scenario())
