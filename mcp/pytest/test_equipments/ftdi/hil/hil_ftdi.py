"""FT2232H, FT4232H, and FT232H through libusb. Only the bus functions of FTDIBuses drive pins."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import serial
import usb.core
import usb.util

from sub_mcp.equipment.usb import CHIPS, FTDI_CHIPS, digilent_addresses, read_adapters

from ...settings import instrument, require_outputs
from ..buses import FTDIBuses
from ..mpsse import MPSSESession

_VENDOR_OUT = 0x40
_RESET, _SET_LATENCY, _SET_BIT_MODE = 0x00, 0x09, 0x0B
_PACKET = 512
_STATUS_BYTES = 2


class USBChannel:
    """One MPSSE channel. All these chips number their endpoints in the same way."""

    def __init__(self, device: Any, interface: int) -> None:
        self._device = device
        self._interface = interface
        self._out = 0x02 + 2 * interface
        self._in = 0x81 + 2 * interface

    def _control(self, request: int, value: int) -> None:
        self._device.ctrl_transfer(_VENDOR_OUT, request, value, self._interface + 1, None, 1000)

    def set_bit_mode(self, mode: int) -> None:
        self._control(_SET_BIT_MODE, mode << 8)  # the low byte is the output mask: all pins stay inputs

    def prepare(self) -> None:
        self._control(_RESET, 0)
        self.purge()
        self._control(_SET_LATENCY, 2)

    def purge(self) -> None:
        """Forget the bytes that wait in the chip, in both directions."""
        for buffer in (1, 2):
            self._control(_RESET, buffer)

    def write(self, data: bytes) -> None:
        if self._device.write(self._out, data, 1000) != len(data):
            raise RuntimeError("FTDI did not accept all bytes")

    def read(self, size: int) -> bytes:
        received = bytearray()
        deadline = time.monotonic() + 1
        while len(received) < size and time.monotonic() < deadline:
            # Every USB packet starts with two modem status bytes.
            packet = bytes(self._device.read(self._in, _PACKET, 1000))
            received += packet[_STATUS_BYTES:]
        return bytes(received)


class HILFTDIController(FTDIBuses):
    def __init__(self) -> None:
        self.connected = False
        self.channels = ()
        self._device: Any = None
        self._usb_id, self._serial_number, self._input_only = "", None, {}

    def connect(self) -> None:
        name, entry = instrument("ftdi")
        self._usb_id, self._serial_number = entry.usb_id, entry.serial_number
        self._input_only = entry.input_only_pins
        vendor, product = (int(number, 16) for number in entry.usb_id.split(":"))
        others = digilent_addresses()  # the Analog Discovery 2 has the USB ID of an FT232H
        found = [device for device in usb.core.find(find_all=True, idVendor=vendor, idProduct=product) if (device.bus, device.address) not in others]
        if self._serial_number:
            found = [device for device in found if device.serial_number == self._serial_number]
        if len(found) != 1:
            raise RuntimeError(f"{len(found)} devices match {name} in pytest.test_equipments.ftdi.toml, not one")
        if found[0].bcdDevice == 0x0500:
            raise RuntimeError(f"{name} is an FT2232D. These tests need the faster MPSSE of an FT2232H, FT4232H, or FT232H.")
        self._device = found[0]
        self._use_chip(CHIPS[entry.usb_id.split(":")[1]][0])
        self.connected = True

    def disconnect(self) -> None:
        if self._device is not None:
            usb.util.dispose_resources(self._device)
        self._device, self.channels, self.connected = None, (), False

    def input_only(self) -> dict[str, str]:
        return self._input_only

    def _permit(self, function: str) -> None:
        require_outputs("ftdi", function)

    def uart_loopback(self, channel: str, data: bytes, baudrate: int) -> bytes:
        """Send data on TXD and return the bytes that arrive on RXD of the same channel, through its serial port."""
        self._check("FTDI UART", channel, 0x01)
        adapters = [adapter for adapter in read_adapters() if adapter.kind == "ftdi" and adapter.id == self._usb_id]
        if self._serial_number:
            adapters = [adapter for adapter in adapters if adapter.serial_number == self._serial_number]
        if len(adapters) != 1 or len(adapters[0].ports) != len(FTDI_CHIPS[self.chip].channels):
            raise RuntimeError(f"Linux has no serial port for each channel of the {self.chip}: load ftdi_sio")
        with serial.Serial(adapters[0].ports[self.channels.index(channel)], baudrate, timeout=1 + 20 * len(data) / baudrate) as port:
            port.reset_input_buffer()
            port.write(data)
            return port.read(len(data))

    @contextmanager
    def _open(self, interface: int) -> Iterator[USBChannel]:
        """Take the channel from the serial port driver, and give it back at the end."""
        detached = self._device.is_kernel_driver_active(interface)
        if detached:
            self._device.detach_kernel_driver(interface)
        try:
            usb.util.claim_interface(self._device, interface)
            try:
                channel = USBChannel(self._device, interface)
                channel.prepare()
                try:
                    yield channel
                finally:
                    channel.set_bit_mode(0)
            finally:
                usb.util.release_interface(self._device, interface)
        finally:
            if detached:
                self._device.attach_kernel_driver(interface)

    @contextmanager
    def session(self, channel: str) -> Iterator[MPSSESession]:
        if channel not in self.channels:
            raise RuntimeError(f"FTDI channel is not connected: {channel}")
        with self._open(self.channels.index(channel)) as opened:
            session = MPSSESession(opened)
            try:
                yield session
            finally:
                session.close()  # all pins are inputs again, also after a failed check

    def loopback(self, channel: str, data: bytes) -> bytes:
        with self.session(channel) as session:
            return session.loopback(data)
