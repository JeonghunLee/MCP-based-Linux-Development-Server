"""The name of our processes in ps, top, and htop: linux-dev-main serve instead of the path of a Python program."""

import sys
from pathlib import Path

from setproctitle import setproctitle


def show_command() -> None:
    """Show a command as it was typed, without the paths of Python and of the command."""
    setproctitle(" ".join([Path(sys.argv[0]).name, *sys.argv[1:]]))


def show_sub_mcp() -> None:
    """Show a Sub MCP with its area, and with its device if it has one: linux-dev-board-mcp sim-1."""
    area = Path(sys.argv[0]).stem.replace("_", "-")
    setproctitle(" ".join([f"linux-dev-{area}", *sys.argv[2:]]))  # the first argument is the socket
