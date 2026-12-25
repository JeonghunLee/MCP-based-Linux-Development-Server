"""The Local LLM MCP: takes requests from the Main MCP, asks Ollama, and returns the responses.

The Main MCP starts it with the first request and starts it again if it ends. It has no tools and no devices.
"""

import os
import sys
import threading
import time
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.local_llm import answer_request, stop_request
from linux_dev_mcp.locks import MainClient


def _end_with_the_main_mcp() -> None:
    sys.stdin.buffer.read()
    os._exit(0)


def main() -> int:
    threading.Thread(target=_end_with_the_main_mcp, daemon=True).start()
    path = Path(sys.argv[1])
    requests, responses = MainClient(path), MainClient(path)  # a response does not wait for the next request
    running: dict[str, threading.Thread] = {}

    def answer(request_id: str, body: dict) -> None:
        try:
            response = answer_request(body)
        except Exception as exc:
            response = {"error": str(exc) or type(exc).__name__}
        responses.request("respond", id=request_id, response=response)
        running.pop(request_id, None)

    while True:
        message = requests.request("take", seconds=0.5)
        for request_id in message["cancelled"]:
            if thread := running.get(request_id):
                stop_request(thread.ident)
        if request := message["request"]:
            thread = threading.Thread(target=answer, args=(request["id"], request["body"]), daemon=True)
            running[request["id"]] = thread
            thread.start()
        elif message["cancelled"]:
            time.sleep(0.1)  # until it has stopped


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ToolError as exc:
        sys.exit(str(exc))
