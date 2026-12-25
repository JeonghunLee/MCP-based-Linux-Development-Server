"""The name of our processes in ps, top, and htop: lnxdev-main_mcp instead of the path of a Python program."""

import sys
from pathlib import Path

from setproctitle import setproctitle


def show_command() -> None:
    """Show a command without the paths: lnxdev-pipeline run hello. A link with an old name shows the new one."""
    setproctitle(" ".join([Path(sys.argv[0]).resolve().name, *sys.argv[1:]]))


def run_pytest() -> int:
    """The command lnxdev-pytest: the Pytest of the installed server."""
    import pytest

    show_command()
    return pytest.console_main()


def show_mcp(name: str) -> None:
    """Show main_mcp, or agent_mcp for the connection of one AI agent."""
    setproctitle(f"lnxdev-{name}")


def show_sub_mcp() -> None:
    """Show a Sub MCP with the name of its folder, and with its device if it has one: lnxdev-sub_mcp_boards sim-1."""
    folder = Path(sys.argv[0]).parent.name
    setproctitle(" ".join([f"lnxdev-sub_mcp_{folder}", *sys.argv[2:]]))  # the first argument is the socket
