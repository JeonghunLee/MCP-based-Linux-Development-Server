"""GPIO, SPI, I2C, and JTAG on the MPSSE pins of an FT2232H, FT4232H, or FT232H.

| Pin | SPI | I2C | JTAG |
|---|---|---|---|
| ADBUS0 | SCK | SCL | TCK |
| ADBUS1 | MOSI | SDA | TDI |
| ADBUS2 | MISO | - | TDO |
| ADBUS3 | CS | - | TMS |
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager

from sub_mcp.equipment.usb import FTDI_CHIPS

from .mpsse import MAX_BYTES, MPSSESession

_SERIAL_OUTPUTS = 0x0B  # ADBUS0, 1, and 3; ADBUS2 stays an input.
_SELECT = 0x08
_HOLD = 30  # Repeated pin commands that let the weak pull-up resistors raise the line.


class GPIO:
    """The pins of one channel: bits 0 to 7 are ADBUS, bits 8 to 15 are ACBUS, which the FT4232H does not have."""

    def __init__(self, session: MPSSESession, forbidden: int = 0, pins: int = 16) -> None:
        self._session = session
        self._pins = pins
        self._forbidden = forbidden  # pins that something else drives
        session.use_pins()

    def write(self, value: int, outputs: int) -> None:
        if outputs & self._forbidden:
            raise PermissionError("GPIO would drive a pin that is in input_only_pins")
        self._session.command(
            bytes([0x80, value & 0xFF, outputs & 0xFF, 0x82, value >> 8 & 0xFF, outputs >> 8 & 0xFF])
        )

    def read(self) -> int:
        commands = b"\x81\x83" if self._pins > 8 else b"\x81"
        return int.from_bytes(self._session.command(commands, len(commands)), "little")


class SPI:
    """SPI mode 0, most significant bit first."""

    def __init__(self, session: MPSSESession, frequency: float, loopback: bool = False) -> None:
        self._session = session
        self.frequency = session.set_clock(frequency)
        session.command(bytes([0x80, _SELECT, _SERIAL_OUTPUTS]))
        session.use_pins(loopback)

    def transfer(self, data: bytes) -> bytes:
        if not 1 <= len(data) <= MAX_BYTES:
            raise ValueError(f"The SPI size must be between 1 and {MAX_BYTES} bytes")
        shift = b"\x31" + (len(data) - 1).to_bytes(2, "little") + data
        return self._session.command(
            bytes([0x80, 0, _SERIAL_OUTPUTS]) + shift + bytes([0x80, _SELECT, _SERIAL_OUTPUTS]), len(data)
        )


class I2C:
    """I2C controller with open-drain lines: a line is driven low or released, never driven high."""

    def __init__(self, session: MPSSESession) -> None:
        self._session = session
        session.use_pins()
        self._lines(1, 1)

    @staticmethod
    def _set(scl: int, sda: int) -> bytes:
        return bytes([0x80, 0x00, (1 - scl) | (1 - sda) << 1]) * _HOLD

    def _lines(self, scl: int, sda: int) -> None:
        self._session.command(self._set(scl, sda))

    def is_idle(self) -> bool:
        """Return whether both lines are high. This needs pull-up resistors and no stuck device."""
        return self._session.command(self._set(1, 1) + b"\x81", 1)[0] & 0x03 == 0x03

    def _start(self) -> None:
        self._session.command(self._set(1, 1) + self._set(1, 0) + self._set(0, 0))

    def _stop(self) -> None:
        self._session.command(self._set(0, 0) + self._set(1, 0) + self._set(1, 1))

    def _bits(self, bits: list[int]) -> list[int]:
        """Clock the bits and return the SDA level while SCL is high."""
        commands = b"".join(self._set(0, bit) + self._set(1, bit) + b"\x81" + self._set(0, bit) for bit in bits)
        return [level >> 1 & 1 for level in self._session.command(commands, len(bits))]

    def _write_byte(self, value: int) -> bool:
        """Return whether the device acknowledged the byte."""
        return self._bits([value >> bit & 1 for bit in range(7, -1, -1)] + [1])[8] == 0

    def write(self, address: int, data: bytes = b"") -> bool:
        self._start()
        try:
            return all(self._write_byte(value) for value in bytes([address << 1]) + data)
        finally:
            self._stop()

    def read(self, address: int, count: int) -> bytes:
        self._start()
        try:
            if not self._write_byte(address << 1 | 1):
                raise RuntimeError(f"No I2C device answered at 0x{address:02X}")
            received = bytearray()
            for index in range(count):
                bits = self._bits([1] * 8 + [int(index == count - 1)])
                received.append(int("".join(map(str, bits[:8])), 2))
            return bytes(received)
        finally:
            self._stop()

    def scan(self) -> list[int]:
        """Return the 7-bit addresses that answer."""
        if not self.is_idle():
            raise RuntimeError("The I2C bus is not idle: check the pull-up resistors on SCL and SDA")
        return [address for address in range(0x08, 0x78) if self.write(address)]


class JTAG:
    """JTAG TAP control. Between operations the TAP stays in Run-Test/Idle."""

    def __init__(self, session: MPSSESession, frequency: float = 1_000_000, loopback: bool = False) -> None:
        self._session = session
        self.frequency = session.set_clock(frequency)
        session.command(bytes([0x80, _SELECT, _SERIAL_OUTPUTS]))
        session.use_pins(loopback)
        self.reset()

    def _tms(self, *bits: int) -> None:
        self._session.command(bytes([0x4B, len(bits) - 1, sum(bit << index for index, bit in enumerate(bits))]))

    def reset(self) -> None:
        self._tms(1, 1, 1, 1, 1, 0)

    def _shift(self, data: bytes) -> bytes:
        """Shift whole bytes, least significant bit first; the last bit leaves the shift state."""
        *head, last = data
        commands = b""
        if head:
            commands = b"\x39" + (len(head) - 1).to_bytes(2, "little") + bytes(head)
        commands += bytes([0x3B, 6, last & 0x7F, 0x6B, 0, 0x01 | (last & 0x80)])
        received = self._session.command(commands, len(head) + 2)
        self._tms(1, 0)
        return received[:-2] + bytes([received[-2] >> 1 | (received[-1] & 0x80)])

    def scan_dr(self, data: bytes) -> bytes:
        self._tms(1, 0, 0)
        return self._shift(data)

    def read_idcode(self) -> int:
        """Read the IDCODE of the first device. All ones or all zeros means that no device answered."""
        self.reset()
        return int.from_bytes(self.scan_dr(bytes(4)), "little")


class FTDIBuses:
    """Bus functions that the mock and the hardware controller share."""

    chip = "FT2232H"
    channels: tuple[str, ...] = ()  # those with MPSSE, such as "FT2232H A"

    def _use_chip(self, chip: str) -> None:
        self.chip = chip
        self.channels = tuple(f"{chip} {letter}" for letter, functions in FTDI_CHIPS[chip].channels.items() if len(functions) > 1)

    def session(self, channel: str) -> AbstractContextManager[MPSSESession]:
        raise NotImplementedError

    def input_only(self) -> dict[str, str]:
        """Return the pins, such as ADBUS2, that must never be outputs, and why. The mock has none."""
        return {}

    def pin_names(self, channel: str) -> list[str]:
        letter = channel[-1]
        return [f"{letter}{'C' if pin > 7 else 'D'}BUS{pin % 8}" for pin in range(8 if self.chip == "FT4232H" else 16)]

    def _permit(self, function: str) -> None:
        """Check the permission to drive pins. The mock drives none."""

    def _forbidden(self, channel: str) -> int:
        """Return the input-only pins of the channel as bits."""
        return sum(1 << pin for pin, name in enumerate(self.pin_names(channel)) if name in self.input_only())

    def _check(self, function: str, channel: str, outputs: int) -> None:
        self._permit(function)
        if outputs & self._forbidden(channel):
            raise PermissionError(f"{function} would drive a pin that is in input_only_pins")

    @contextmanager
    def gpio(self, channel: str) -> Iterator[GPIO]:
        self._permit("FTDI GPIO")
        with self.session(channel) as session:
            yield GPIO(session, self._forbidden(channel), len(self.pin_names(channel)))

    @contextmanager
    def spi(self, channel: str, frequency: float, loopback: bool = False) -> Iterator[SPI]:
        self._check("FTDI SPI", channel, _SERIAL_OUTPUTS)
        with self.session(channel) as session:
            yield SPI(session, frequency, loopback)

    @contextmanager
    def i2c(self, channel: str) -> Iterator[I2C]:
        self._check("FTDI I2C", channel, 0x03)
        with self.session(channel) as session:
            yield I2C(session)

    @contextmanager
    def jtag(self, channel: str, loopback: bool = False) -> Iterator[JTAG]:
        self._check("FTDI JTAG", channel, _SERIAL_OUTPUTS)
        with self.session(channel) as session:
            yield JTAG(session, loopback=loopback)
