"""MPSSE commands of the FT2232H, FT4232H, and FT232H. The loopback stays inside the chip and every pin stays an input."""

from __future__ import annotations

import time
from typing import Protocol

_BIT_MODE_RESET = 0
_BIT_MODE_MPSSE = 2
_BASE_CLOCK_HZ = 60_000_000
MAX_CLOCK_HZ = _BASE_CLOCK_HZ // 2
MAX_BYTES = 1024
MAX_DIVISOR = 0xFFFF


class Channel(Protocol):
    def set_bit_mode(self, mode: int) -> None: ...

    def purge(self) -> None: ...

    def write(self, data: bytes) -> None: ...

    def read(self, size: int) -> bytes: ...


class MPSSESession:
    """One open channel with the internal loopback enabled."""

    def __init__(self, channel: Channel) -> None:
        self._channel = channel
        channel.set_bit_mode(_BIT_MODE_RESET)
        channel.set_bit_mode(_BIT_MODE_MPSSE)
        time.sleep(0.05)
        channel.purge()  # a byte that OpenOCD has left in the engine comes out only now
        self.check_engine()
        # All pins input and internal loopback on.
        channel.write(b"\x80\x00\x00\x82\x00\x00\x84")
        self.set_clock(1_000_000)

    def check_engine(self, invalid_command: int = 0xAA) -> None:
        """Send an invalid command: a working MPSSE answers FA and the command."""
        self._channel.write(bytes([invalid_command]))
        answer = self._channel.read(2)
        if answer != bytes([0xFA, invalid_command]):
            raise RuntimeError(f"The MPSSE engine did not answer: {answer.hex() or 'no data'}")

    def command(self, data: bytes, answer: int = 0) -> bytes:
        """Send MPSSE commands and return exactly the expected answer bytes."""
        if not answer:
            self._channel.write(data)
            return b""
        self._channel.write(data + b"\x87")
        received = self._channel.read(answer)
        if len(received) != answer:
            raise RuntimeError(f"The FTDI channel returned {len(received)} of {answer} bytes")
        return received

    def use_pins(self, loopback: bool = False) -> None:
        """Connect the shift engine to the pins, or keep the data inside the chip."""
        self._channel.write(b"\x84" if loopback else b"\x85")

    def set_clock(self, frequency: float) -> float:
        """Set the nearest shift clock and return it."""
        divisor = round(MAX_CLOCK_HZ / frequency) - 1
        if not 0 <= divisor <= MAX_DIVISOR:
            raise ValueError(f"The clock is out of range: {frequency} Hz")
        self._channel.write(b"\x8a\x86" + divisor.to_bytes(2, "little"))
        return MAX_CLOCK_HZ / (divisor + 1)

    def loopback(self, data: bytes) -> bytes:
        if not 1 <= len(data) <= MAX_BYTES:
            raise ValueError(f"The loopback size must be between 1 and {MAX_BYTES} bytes")
        self._channel.write(b"\x39" + (len(data) - 1).to_bytes(2, "little") + data + b"\x87")
        return self._channel.read(len(data))

    def loopback_bits(self, value: int, count: int) -> int:
        """Shift 1 to 8 bits, least significant bit first."""
        if not 1 <= count <= 8:
            raise ValueError("The bit count must be between 1 and 8")
        self._channel.write(bytes([0x3B, count - 1, value, 0x87]))
        received = self._channel.read(1)
        if len(received) != 1:
            raise RuntimeError("The FTDI channel returned no bits")
        # The received bits enter at the top of the byte.
        return received[0] >> (8 - count)

    def close(self) -> None:
        # Loopback off and all pins input.
        self._channel.write(b"\x85\x80\x00\x00\x82\x00\x00")
