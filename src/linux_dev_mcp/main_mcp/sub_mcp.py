"""Both ends of the queues of a Sub MCP that is a process of its own.

serve() is the loop of the Sub MCP: take a request from the Main MCP, work on it, and respond.
ask() is the side of the client: submit a request and wait for its response.
"""

import os
import sys
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from linux_dev_mcp.config import config_path
from linux_dev_mcp.main_mcp.locks import MainClient, main_client

PARALLEL_JOBS = 8


def ask(sub_mcp: dict[str, str], body: dict) -> dict | None:
    """Send one job to a Sub MCP and return its response, or None if the job was lost. It is never repeated."""
    client, request_id = main_client(), uuid.uuid4().hex
    address = {**sub_mcp, "config": str(config_path().absolute())}
    request = {
        "id": request_id, "priority": "normal", "requested": time.time_ns(), "limit": None,
        "by_priority": False, "parallel": PARALLEL_JOBS, "body": body,
    }  # fmt: skip
    client.request("submit", **address, request=request)
    pause = 0.01
    try:
        while (answer := client.request("response", **address, id=request_id))["state"] != "answered":
            if answer["state"] == "unknown":
                return None
            time.sleep(pause)
            pause = min(0.1, pause * 1.5)
    finally:
        with suppress(ToolError):
            client.request("forget", **address, id=request_id)
    return answer["response"]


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
