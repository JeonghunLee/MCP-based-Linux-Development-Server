"""A real ESP32-S3 with the firmware wifisniffer. It listens on channel 1 as soon as it has power."""

from __future__ import annotations

import threading
import time

from test_equipments.settings import instrument
from test_equipments.wifi_sniffer.frames import BOARD, CHANNEL, Frame, FrameReader

OLD_FRAMES = 2.0  # seconds; the sniffer keeps frames while nobody reads them, and loses some of these


class HILWiFiSniffer:
    def __init__(self) -> None:
        self.board = BOARD
        self.channel = CHANNEL
        self.reader = FrameReader()
        self._port = None
        self._received = bytearray()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._error: OSError | None = None

    def connect(self) -> None:
        import serial
        from serial.tools import list_ports

        name, entry = instrument("wifi_sniffer")
        found = [
            port.device for port in list_ports.comports()
            if port.vid is not None and f"{port.vid:04x}:{port.pid:04x}" == entry.usb_id and entry.serial_number in (None, port.serial_number)
        ]  # fmt: skip
        if len(found) != 1:
            raise RuntimeError(f"{name} needs exactly one serial port with the USB ID {entry.usb_id}, not {len(found)}. Is its port USB connected, not only UART?")
        try:
            self._port = serial.Serial(found[0], timeout=0.05, exclusive=True)
        except OSError as error:
            raise RuntimeError(f"{name} cannot be opened: {error}") from error
        self._received.clear()
        self._error = None
        self._stop.clear()
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()
        self.listen(OLD_FRAMES)
        self.reader.skipped = 0

    def _read(self) -> None:
        """Read all the time: the sniffer loses frames as soon as nobody does, also between two calls of listen."""
        while not self._stop.is_set():
            try:
                data = self._port.read(4096)
            except OSError as error:
                self._error = error
                return
            with self._lock:
                self._received += data
            if not data:
                time.sleep(0.001)

    def disconnect(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join()
        self._thread = None
        if self._port:
            self._port.close()
        self._port = None

    def listen(self, seconds: float) -> list[Frame]:
        """Return the frames of this time, and those since the last call."""
        end, frames = time.monotonic() + seconds, []
        while time.monotonic() < end:
            if self._error:
                raise RuntimeError(f"The Wi-Fi sniffer is gone: {self._error}") from self._error
            time.sleep(0.01)
            with self._lock:
                data = bytes(self._received)
                self._received.clear()
            frames += self.reader.feed(data)
        return frames
