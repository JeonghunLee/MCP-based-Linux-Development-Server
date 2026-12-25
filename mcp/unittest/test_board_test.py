"""Single tests of mcp/pytest: the command linux-dev-board-test and the tools run_test, get_test_result, and stop_test."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).parents[1] / "pytest"
CASE = """
import os, time
def test_a():
    time.sleep(float(os.environ.get("WAIT", 0)))
    open("{count}", "a").write("x")
    assert len(open("{count}").read()) % 3
"""


@pytest.fixture
def settings(tmp_path, connect, monkeypatch):
    config = tmp_path / "devices.toml"
    config.write_text(f'result_dir = "{tmp_path}/result"\n{config.read_text()}\n[folders]\nmcp = "{tmp_path}/mcp"\n')
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    (tmp_path / "mcp").mkdir()
    return tmp_path / "mcp" / "pytest"


@pytest.fixture
def flaky(settings, tmp_path):
    """A test without the options of the real ones, of which every third run fails."""
    (settings / "test_cases").mkdir(parents=True)
    (settings / "conftest.py").write_text(
        'def pytest_addoption(parser):\n    parser.addoption("--test-id")\n    parser.addoption("--fixture-mode")\n'
    )
    (settings / "test_cases" / "test_a.py").write_text(CASE.format(count=tmp_path / "count"))


def command(*arguments):
    return subprocess.run([sys.executable, "-m", "sub_mcp.boards.board_test", *arguments], capture_output=True, text=True, timeout=90)


async def ok(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    return result.structured_content


def test_command(settings, tmp_path):
    settings.symlink_to(TESTS)
    shown = command("list")
    assert "CT-UART-001      mock " in shown.stdout and "smoke            group" in shown.stdout, shown.stderr
    done = command("run", "CT-UART-001", "--repeat", "2", "--json")
    result = json.loads(done.stdout)
    assert done.returncode == 0 and result["statistics"]["runs"] == 2 and result["board"] == "MOCK"
    assert result["folder"].endswith("-board-test")
    refused = command("run", "CT-UART-001", "--fixture-mode", "hil")
    assert refused.returncode == 2 and "for hil: CT-FTDI-*" in refused.stderr
    assert "is not a Test ID" in command("run", "nothing").stderr


def test_tools_count_failures(settings, flaky, connect):
    async def scenario():
        async with connect("claude") as claude:
            started = await ok(claude, "run_test", test_id="CT-A-001", repeat=6)
            assert not started["finished"] and started["planned_runs"] == 6
            [job] = (await ok(claude, "get_job_status"))["result"]
            assert job["resource"].startswith("test/board-test in ")
            result = await ok(claude, "get_test_result", job_id=1, wait_seconds=50)
            assert (result["finished"], result["runs"], result["failed_runs"]) == (True, 6, 2), result
            assert "2 of 6 runs failed" in result["statistics"] and "test.tests" in result["failures"]
            assert (await claude.call_tool("get_test_result", {"job_id": 2})).is_error

    asyncio.run(scenario())


def test_stop(settings, flaky, connect, monkeypatch):
    monkeypatch.setenv("WAIT", "60")

    async def scenario():
        async with connect("claude") as claude:
            await ok(claude, "run_test", test_id="CT-A-001", repeat=6)
            assert (await claude.call_tool("run_test", {"test_id": "CT-A-001"})).is_error  # one at a time
            result = await ok(claude, "stop_test", job_id=1)
            assert result["finished"] and result["runs"] == 0 and result["stopped"]
            assert (await ok(claude, "get_job_status"))["result"] == []

    asyncio.run(scenario())
