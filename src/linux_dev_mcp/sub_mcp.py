"""The loop of a Sub MCP that is a process of its own: take a request from the Main MCP, work on it, and respond."""

import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.locks import MainClient


def serve(
    path: Path,
    work: Callable[[dict], dict],
    stop: Callable[[int], None] = lambda thread: None,
    end: Callable[[], None] = lambda: None,
) -> int:
    """Work on requests until the Main MCP closes the standard input.

    stop() ends the work of a thread whose client is gone. end() is called before this process exits.
    """

    def wait_for_the_end() -> None:
        sys.stdin.buffer.read()
        try:
            end()
        finally:
            os._exit(0)

    def answer(request_id: str, body: dict) -> None:
        try:
            response = work(body)
        except Exception as exc:
            response = {"error": str(exc) or type(exc).__name__}
        responses.request("respond", id=request_id, response=response)
        running.pop(request_id, None)

    threading.Thread(target=wait_for_the_end, daemon=True).start()
    requests, responses = MainClient(path), MainClient(path)  # a response does not wait for the next request
    running: dict[str, threading.Thread] = {}
    try:
        while True:
            message = requests.request("take", seconds=0.5)
            for request_id in message["cancelled"]:
                if thread := running.get(request_id):
                    stop(thread.ident)
            if request := message["request"]:
                thread = threading.Thread(target=answer, args=(request["id"], request["body"]), daemon=True)
                running[request["id"]] = thread
                thread.start()
            elif message["cancelled"]:
                time.sleep(0.1)  # until it has stopped
    except ToolError as exc:
        print(exc, file=sys.stderr)
        end()
        return 1
