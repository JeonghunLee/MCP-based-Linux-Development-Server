"""MCP server entry point.

The STDIO transport uses stdout for protocol messages, so never print to stdout.
"""

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from linux_dev_mcp.system import SystemInfo, read_system_info

mcp = MCPServer("linux-dev-mcp", version="0.1.0")


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_system_info() -> SystemInfo:
    """Get the OS, kernel, CPU, memory, root disk, and uptime of the Linux development server."""
    return read_system_info()


def main() -> None:
    mcp.run("stdio")
