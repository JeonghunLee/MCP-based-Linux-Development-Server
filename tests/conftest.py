import sys
import threading

import pytest
from mcp import Client, StdioServerParameters
from mcp.types import Implementation

from linux_dev_mcp.main_mcp.main_mcp import MainMcp

DEVICES = """
[devices.board-a]
description = "Board"

[devices.board-b]

[devices.sim-1]
target = "qemu-mps2-an385"
"""


@pytest.fixture(autouse=True)
def main_mcp(tmp_path):
    """Run the Main MCP for the lock_dir of the test."""
    server = MainMcp(tmp_path)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def connect(tmp_path):
    """Connect an agent to its own server process. All of them share one device configuration."""
    config = tmp_path / "devices.toml"
    config.write_text(f'lock_dir = "{tmp_path}"\n{DEVICES}')

    def _connect(agent):
        server = StdioServerParameters(
            command=sys.executable, args=["-m", "linux_dev_mcp"], env={"LINUX_DEV_MCP_CONFIG": str(config)}
        )
        return Client(server, client_info=Implementation(name=agent, version="1"), read_timeout_seconds=20)

    return _connect
