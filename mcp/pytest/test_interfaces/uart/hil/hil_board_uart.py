"""The UART of a real board with the test firmware of mcp/pipeline_runner/Board-ESP32: it ticks, and sends back what it gets."""

from __future__ import annotations

import re
import time

from test_equipments.settings import board_with

from ...base import TestInterface

TICK = re.compile(rb"tick (\d+)\r?\n")
BEGUN = re.compile(rb"t(i(c(k( (\d+\r?)?)?)?)?)?$")  # a tick of which only the beginning has arrived


def hardware_seconds() -> float:
    """Return the time of the clock that nobody corrects. While WSL adjusts its time, time.monotonic() can be 3 % too slow."""
    return time.clock_gettime(time.CLOCK_MONOTONIC_RAW)


class HILBoardUART(TestInterface):
    def __init__(self) -> None:
        self._port = None
        self._received = bytearray()

    def connect(self) -> None:
        import serial

        name, entry = board_with("serial")
        try:  # leave DTR and RTS alone: switching them one after another restarts an ESP32
            port = serial.Serial(entry.serial, entry.baudrate, timeout=0.01, write_timeout=5, exclusive=True)
        except OSError as error:
            raise RuntimeError(f"The UART of {name} cannot be opened: {error}") from error
        port.reset_input_buffer()
        self._port = port

    def disconnect(self) -> None:
        if self._port:
            self._port.close()
        self._port = None
        self._received.clear()

    def write(self, data: bytes) -> int:
        return self._port.write(data)

    def read(self, size: int = -1, timeout_seconds: float = 3) -> bytes:
        """Return the answer without the ticks. With a size, wait until so many bytes are there, or the time is over."""
        end = time.monotonic() + timeout_seconds
        while True:
            self._received += self._port.read(4096)
            answer = TICK.sub(b"", bytes(self._received))
            if len(answer) >= size > 0 and BEGUN.search(answer) and (more := self._late()):
                self._received += more
                continue
            if size < 0 or len(answer) >= size or time.monotonic() > end:
                self._received.clear()
                return answer if size < 0 else answer[:size]

    def _late(self) -> bytes:
        """Wait for the rest of a tick. An FT2232H can keep it for 16 ms."""
        end = time.monotonic() + 0.1
        while not (more := self._port.read(1)) and time.monotonic() < end:
            pass
        return more

    def ticks(self, count: int) -> list[tuple[int, float]]:
        """Return the number and the time in seconds of the next ticks."""
        found: list[tuple[int, float]] = []
        self._received.clear()
        self._port.reset_input_buffer()
        end = time.monotonic() + 2 * count + 3
        while len(found) < count and time.monotonic() < end:
            self._received += self._port.read(1)
            if tick := TICK.search(self._received):
                found.append((int(tick[1]), hardware_seconds()))
                self._received.clear()
        return found

    def restart(self) -> None:
        """Restart an ESP32 with the reset line of its adapter: DTR off while RTS is on.

        Unlike a reset by OpenOCD, this also switches the watchdogs on again, which OpenOCD switches off.
        """
        self._port.dtr = False
        time.sleep(0.1)
        self._port.reset_input_buffer()
        self._received.clear()
        self._port.dtr = True
        self.wait_for(b"tick 1\r\n", 5)

    def test(self, name: str, until: bytes, timeout_seconds: float, pause: float = 0) -> bytes:
        """Start one of the tests inside the firmware, and return what it prints up to the line with a text.

        With a pause, the command arrives letter by letter, as from a computer that is very busy.
        """
        self._received.clear()
        command = f"!test {name}\n".encode()
        for piece in [bytes([letter]) for letter in command] if pause else [command]:
            self.write(piece)
            time.sleep(pause)
        if not pause:  # a tick can come between two letters
            self.wait_for(command, 3)
        return b"\n" + self.wait_for(until, timeout_seconds) + self.wait_for(b"\n", 1)

    def wait_for(self, text: bytes, timeout_seconds: float) -> bytes:
        """Return everything up to the text, or raise TimeoutError with what came instead."""
        end = time.monotonic() + timeout_seconds
        while (place := self._received.find(text)) < 0:
            if time.monotonic() > end:
                raise TimeoutError(f"{text!r} did not appear within {timeout_seconds:g} seconds. Received: {bytes(self._received[-200:])!r}")
            self._received += self._port.read(1)
        before = bytes(self._received[: place + len(text)])
        del self._received[: place + len(text)]
        return before
