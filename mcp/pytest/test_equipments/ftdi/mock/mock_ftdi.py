from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

from ..buses import FTDIBuses
from ..mpsse import MAX_CLOCK_HZ, MPSSESession

_MPSSE = 2
_ARGUMENT_BYTES = {0x4B: 2, 0x6B: 2, 0x80: 2, 0x81: 0, 0x82: 2, 0x83: 0, 0x84: 0, 0x85: 0, 0x86: 2, 0x87: 0, 0x8A: 0, 0x3B: 2}


class MockMPSSEChannel:
    """Simulated MPSSE engine that interprets the same commands as the chip."""

    def __init__(self) -> None:
        self._mode = 0
        self._loopback = False
        self._clock = float(MAX_CLOCK_HZ)
        self._answer = bytearray()
        self._pins = [0xFF, 0xFF]

    def set_bit_mode(self, mode: int) -> None:
        self._mode = mode
        if mode == _MPSSE:
            self._answer += b"\xff"  # like the chip after another program has used it

    def purge(self) -> None:
        self._answer.clear()

    def write(self, data: bytes) -> None:
        if self._mode != _MPSSE:
            raise RuntimeError("The channel is not in MPSSE mode")
        position = 0
        while position < len(data):
            command = data[position]
            position += 1
            if command in {0x31, 0x39}:
                size = int.from_bytes(data[position : position + 2], "little") + 1
                payload = data[position + 2 : position + 2 + size]
                position += 2 + size
                self._shift(payload, 8 * size)
                continue
            if command not in _ARGUMENT_BYTES:
                self._answer += bytes([0xFA, command])
                continue
            arguments = data[position : position + _ARGUMENT_BYTES[command]]
            position += len(arguments)
            if command in {0x80, 0x82}:
                value, outputs = arguments
                # A pull-up resistor holds every input high.
                self._pins[(command - 0x80) // 2] = value | (~outputs & 0xFF)
            elif command in {0x81, 0x83}:
                self._answer.append(self._pins[(command - 0x81) // 2])
            elif command == 0x6B:
                self._shift(bytes([arguments[1] & 0x80]), 1)
            elif command == 0x86:
                self._clock = MAX_CLOCK_HZ / (int.from_bytes(arguments, "little") + 1)
            elif command in {0x84, 0x85}:
                self._loopback = command == 0x84
            elif command == 0x3B:
                count = arguments[0] + 1
                self._shift(bytes([(arguments[1] << (8 - count)) & 0xFF]), count)

    def _shift(self, payload: bytes, bits: int) -> None:
        time.sleep(bits / self._clock)
        self._answer += payload if self._loopback else b"\xff" * len(payload)

    def read(self, size: int) -> bytes:
        answer = bytes(self._answer[:size])
        del self._answer[:size]
        return answer


class MockFTDIController(FTDIBuses):
    def __init__(self) -> None:
        self.connected = False
        self.channels: tuple[str, ...] = ()

    def connect(self) -> None:
        self.channels = ("Mock A", "Mock B")
        self.connected = True

    def disconnect(self) -> None:
        self.channels = ()
        self.connected = False

    @contextmanager
    def session(self, channel: str) -> Iterator[MPSSESession]:
        if channel not in self.channels:
            raise RuntimeError(f"FTDI channel is not connected: {channel}")
        session = MPSSESession(MockMPSSEChannel())
        yield session
        session.close()

    def uart_loopback(self, channel: str, data: bytes, baudrate: int) -> bytes:
        if channel not in self.channels:
            raise RuntimeError(f"FTDI channel is not connected: {channel}")
        return bytes(data)

    def loopback(self, channel: str, data: bytes) -> bytes:
        with self.session(channel) as session:
            return session.loopback(data)
