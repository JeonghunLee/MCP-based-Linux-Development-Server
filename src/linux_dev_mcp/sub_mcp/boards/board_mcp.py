"""The Target Board MCP and the Equipment MCP: the single jobs of one device, for the agent that has reserved it.

The Main MCP starts one process for each reserved board or instrument and ends it with the reservation. The process
keeps the connection, so GDB and firmware profiling of a board run here as well.
"""

import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from linux_dev_mcp.main_mcp.sub_mcp import serve
from linux_dev_mcp.pipeline.pipeline import NotAvailable
from linux_dev_mcp.sub_mcp.boards import devices


class ReservedBoard:
    """In place of the locks: the Main MCP has already checked that the client has reserved this board."""

    def __init__(self, device: str) -> None:
        self._device = device
        self._mutex = threading.Lock()

    @contextmanager
    def holding(self, name: str) -> Iterator[None]:
        if name != self._device:
            raise RuntimeError(f"This process works only on {self._device}.")
        with self._mutex:
            yield


def main() -> int:
    path, device = Path(sys.argv[1]), sys.argv[2]
    devices.locks = ReservedBoard(device)

    def work(body: dict) -> dict:
        if devices.find_device(device).serial and device not in devices.ports:  # also after this process was started again
            devices.BOARD_ACTIONS["connect"](device)
        try:
            return {"result": devices.BOARD_ACTIONS[body["action"]](device, **body["arguments"])}
        except NotAvailable as exc:
            return {"error": str(exc), "not_available": True}

    return serve(path, work, end=lambda: devices.disconnect(device))


if __name__ == "__main__":
    sys.exit(main())
