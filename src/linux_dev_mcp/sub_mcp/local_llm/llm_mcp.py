"""The Local LLM MCP: takes requests from the Main MCP, asks Ollama, and returns the responses.

The Main MCP starts it with the first request and starts it again if it ends. It has no tools and no devices.
"""

import sys
from pathlib import Path

from linux_dev_mcp.main_mcp.sub_mcp import serve
from linux_dev_mcp.sub_mcp.local_llm.local_llm import answer_request, stop_request

if __name__ == "__main__":
    sys.exit(serve(Path(sys.argv[1]), answer_request, stop_request))
