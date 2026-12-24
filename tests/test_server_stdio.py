"""Start the real server process and talk to it over STDIO."""

import asyncio
import os
import platform
import sys

from mcp import Client, StdioServerParameters

SERVER = StdioServerParameters(command=sys.executable, args=["-m", "linux_dev_mcp"])


def test_get_system_info_over_stdio():
    async def scenario():
        async with Client(SERVER, read_timeout_seconds=20) as client:
            tools = await client.list_tools()
            result = await client.call_tool("get_system_info", {})
            return tools.tools, result

    tools, result = asyncio.run(scenario())

    assert [tool.name for tool in tools] == ["get_system_info"]
    assert tools[0].annotations.read_only_hint is True
    assert not result.is_error

    info = result.structured_content
    assert info["kernel"] == platform.release()
    assert info["cpu_count"] == os.cpu_count()
    assert 0 < info["memory_available_bytes"] <= info["memory_total_bytes"]
    assert 0 <= info["root_disk_free_bytes"] <= info["root_disk_total_bytes"]
    assert info["uptime_seconds"] > 0
