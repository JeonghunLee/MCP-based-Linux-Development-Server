"""GDB must not become a way to run programs on the server."""

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.sub_mcp.debug.gdb import check_commands


def test_allows_debugging_commands():
    check_commands(["bt", "x/16wx $sp", "p/x value", "break main.c:12 if count > 3", "info registers", "c"])


@pytest.mark.parametrize(
    "command",
    [
        "shell id",
        "!id",
        "| bt | sh",
        "pipe bt | sh",
        "python print(1)",
        "source /tmp/x",
        "target exec /bin/sh",
        "kill",
        "set logging on",
        "dump memory /tmp/x 0 4",
        "with print pretty -- shell id",
        'print $_shell("id")',
        'break main if $_shell("id")',
        "bt\nshell id",
        " shell id",
        "i\tsh",
        "",
    ],
)
def test_rejects_commands_that_reach_the_server(command):
    with pytest.raises(ToolError, match="not allowed"):
        check_commands([command])
