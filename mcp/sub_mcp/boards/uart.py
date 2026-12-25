"""UART output collected in the background, from a virtual board or a serial port."""

import re
import threading
import time
from collections.abc import Callable

import serial
from mcp.server.mcpserver.exceptions import ToolError

LOG_LIMIT = 32 * 1024
ANSWER_LIMIT = 1024 * 1024


class Uart:
    """Keep the latest output of a UART.

    receive() returns the available bytes, returns b"" when the UART is gone, and raises
    BlockingIOError when there is nothing to read.
    """

    def __init__(
        self, receive: Callable[[], bytes], send: Callable[[bytes], None], close: Callable[[], None]
    ) -> None:
        self._receive, self._send, self._close = receive, send, close
        self._log = bytearray()
        self._truncated = False
        self._total = 0  # bytes received so far
        self._closed = False
        self._answers: list[bytearray] = []  # being received by exchange()
        self._changed = threading.Condition()
        self._thread = threading.Thread(target=self._collect, daemon=True)
        self._thread.start()

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def position(self) -> int:
        """The current end of the output, for read_log(since=...)."""
        return self._total

    def write(self, data: bytes) -> None:
        if self._closed:
            raise ToolError("The UART is closed.")
        try:
            self._send(data)
        except OSError as exc:  # includes serial.SerialException
            raise ToolError(f"Cannot write to the UART: {exc}") from exc

    def clear(self) -> None:
        """Drop everything received so far, including bytes that are still waiting."""
        with self._changed:
            self._drain()
            self._log.clear()
            self._truncated = False

    def read_log(self, wait_for: str | None, timeout_seconds: float, since: int = 0) -> tuple[str, bool]:
        """Return the log and whether its start was dropped. Wait for text that arrives after since."""
        with self._changed:
            if wait_for:
                needle = wait_for.encode()
                self._changed.wait_for(lambda: self._find(needle, since) or self._closed, timeout_seconds)
            return self._log.decode(errors="replace"), self._truncated

    def text(self, since: int = 0) -> str:
        """Return the kept output that arrived after since."""
        with self._changed:
            return self._log[max(0, len(self._log) - (self._total - since)) :].decode(errors="replace")

    def contains(self, text: str, since: int = 0) -> bool:
        with self._changed:
            return self._find(text.encode(), since)

    def exchange(self, data: bytes, hint: bytes, done: re.Pattern[bytes], timeout_seconds: float) -> bytes:
        """Send data and return all output after it, until done matches or the time runs out.

        done is only tried when hint is near the end, so that long output stays cheap. Unlike the log,
        the answer may be longer than LOG_LIMIT.
        """
        answer = bytearray()

        def finished() -> bool:
            if self._closed or len(answer) > ANSWER_LIMIT:
                return True
            return answer.rfind(hint, max(0, len(answer) - 8192)) >= 0 and done.search(answer) is not None

        with self._changed:
            self._answers.append(answer)
        try:
            self.write(data)
            with self._changed:
                self._changed.wait_for(finished, timeout_seconds)
                return bytes(answer)
        finally:
            with self._changed:
                self._answers = [other for other in self._answers if other is not answer]

    def _find(self, needle: bytes, since: int) -> bool:
        start = max(0, len(self._log) - (self._total - since))
        return self._log.find(needle, start) >= 0

    def close(self) -> None:
        with self._changed:
            self._closed = True
            self._changed.notify_all()
        self._thread.join()
        self._close()

    def _collect(self) -> None:
        while not self._closed:
            with self._changed:
                self._drain()
            time.sleep(0.02)

    def _drain(self) -> None:
        for _ in range(64):  # let other threads in while the board floods the UART
            if self._closed:
                return
            try:
                data = self._receive()
            except BlockingIOError:
                return
            except OSError:
                data = b""
            if data:
                self._log += data
                self._total += len(data)
                for answer in self._answers:
                    answer += data
                if len(self._log) > LOG_LIMIT:
                    del self._log[:-LOG_LIMIT]
                    self._truncated = True
            else:
                self._closed = True
            self._changed.notify_all()


def open_serial(path: str, baudrate: int) -> Uart:
    try:
        # exclusive keeps out other programs that open the port the same way
        port = serial.Serial(path, baudrate, timeout=0, write_timeout=5, exclusive=True)
    except (OSError, ValueError) as exc:
        raise ToolError(f"Cannot open serial port {path}: {exc}") from exc

    def receive() -> bytes:
        data = port.read(4096)  # raises SerialException when the port is unplugged
        if not data:
            raise BlockingIOError
        return data

    return Uart(receive, port.write, port.close)
