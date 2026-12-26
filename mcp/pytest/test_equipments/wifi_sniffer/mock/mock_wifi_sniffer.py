"""An imitated Wi-Fi sniffer that hears the target board and one other device. All addresses and names are made up."""

import random
import struct

from test_equipments.wifi_sniffer.frames import BOARD, CHANNEL, MAGIC, PREFIX, START, SYNC, Frame, FrameReader

NOBODY = bytes.fromhex("020000000002")  # the bit 0x02 marks an address that no manufacturer gives
STRANGER = bytes.fromhex("020000000003")
EVERYONE = b"\xff" * 6
REPEATS = 3


class MockWiFiSniffer:
    def __init__(self) -> None:
        self.board = BOARD
        self.channel = CHANNEL
        self.reader = FrameReader()
        self.connected = False
        self._seconds = 1000.0
        self._number = 0
        self._random = random.Random(26)

    def connect(self) -> None:
        self.connected = True
        self.reader.feed(b"\x11" * 37)  # the end of a frame that began before the port was opened

    def disconnect(self) -> None:
        self.connected = False

    def listen(self, seconds: float) -> list[Frame]:
        """Return the frames of this time. The mock does not really wait."""
        if not self.connected:
            raise RuntimeError("The Wi-Fi sniffer is not connected")
        end, data = self._seconds + seconds, b""
        while self._seconds < end:
            self._number += 1
            data += self._record(0xD0, BOARD, EVERYONE, EVERYONE, b"made-up content", -48)
            for attempt in range(1 + REPEATS):  # nobody answers
                data += self._record(0xD0, BOARD, NOBODY, EVERYONE, b"made-up content", -48, attempt > 0)
            data += self._record(0x80, STRANGER, EVERYONE, STRANGER, b"\x00\x07made-up", -75)  # tells the name of its network
            data += self._record(0xD4, b"", BOARD, b"", b"", -50)  # ACK: has no sender
        # USB hands the bytes over in pieces that do not end where a frame ends
        return [frame for start in range(0, len(data), 64) for frame in self.reader.feed(data[start : start + 64])]

    def _record(self, kind: int, sender: bytes, receiver: bytes, network: bytes, content: bytes, signal: int, repeated: bool = False) -> bytes:
        self._seconds += 0.025
        frame = bytes([kind, 0x08 if repeated else 0, 0, 0]) + receiver
        if sender:
            frame += sender + network + struct.pack("<H", self._number % 4096 << 4) + content
        seconds, microseconds = divmod(round(self._seconds * 1e6), 1_000_000)
        signal += round(self._random.gauss(0, 1.5))
        prefix = PREFIX.pack(MAGIC, seconds, microseconds, CHANNEL, signal, len(frame))
        return START.pack(SYNC, PREFIX.size + len(frame)) + prefix + frame
