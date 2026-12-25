"""The Equipment MCP: the measurements of one instrument, for the agent that has reserved it.

The Main MCP starts one process for each reserved instrument and ends it with the reservation. An instrument is reserved
like a board, so both use the same loop.
"""

import sys

from sub_mcp.boards.board_mcp import main

if __name__ == "__main__":
    sys.exit(main())
