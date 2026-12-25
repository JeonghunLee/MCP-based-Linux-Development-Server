"""Start the real server process and talk to it over STDIO."""

import asyncio
import os
import platform
import subprocess
import sys

from mcp import Client, StdioServerParameters

SERVER = StdioServerParameters(command=sys.executable, args=["-m", "main_mcp"])


def test_get_system_info_over_stdio():
    async def scenario():
        async with Client(SERVER, read_timeout_seconds=20) as client:
            tools = await client.list_tools()
            result = await client.call_tool("get_system_info", {})
            assert "ask_local_llm" in client.instructions
            children = subprocess.run(["pgrep", "-a", "-P", str(os.getpid())], capture_output=True, text=True).stdout
            assert "lnxdev-agent_mcp" in children
            return tools.tools, result

    tools, result = asyncio.run(scenario())

    read_only = {tool.name: bool(tool.annotations and tool.annotations.read_only_hint) for tool in tools}
    assert read_only == {
        "get_system_info": True,
        "get_job_status": True,
        "get_job_results": True,
        "get_mcp_status": True,
        "get_devices": True,
        "get_usb_adapters": True,
        "lock_device": False,
        "unlock_device": False,
        "flash_firmware": False,
        "reset_target": False,
        "read_uart_log": True,
        "read_register": False,
        "get_crash_dump": True,
        "write_uart": False,
        "run_gdb": False,
        "profile_firmware": True,
        "get_cpu_profile": True,
        "get_memory_usage": True,
        "measure_voltage": False,
        "measure_current": False,
        "capture_waveform": False,
        "build_project": False,
        "get_build_status": True,
        "get_local_llm": True,
        "ask_local_llm": False,
        "get_local_llm_result": True,
        "get_pipelines": True,
        "run_pipeline": False,
        "get_pipeline_result": True,
        "stop_pipeline": False,
        "get_test_list": True,
        "run_test": False,
        "get_test_result": True,
        "stop_test": False,
        "delegate_work": False,
        "get_delegated_work": True,
        "get_local_llm_jobs": True,
        "get_local_llm_report": True,
        "collect_logs": True,
    }
    assert not result.is_error

    info = result.structured_content
    assert info["kernel"] == platform.release()
    assert info["cpu_count"] == os.cpu_count()
    assert 0 < info["memory_available_bytes"] <= info["memory_total_bytes"]
    assert 0 <= info["root_disk_free_bytes"] <= info["root_disk_total_bytes"]
    assert info["uptime_seconds"] > 0
