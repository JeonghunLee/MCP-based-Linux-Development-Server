"""Reads what the firmware wifisniffer of an ESP32-S3 sends over USB, and keeps nothing about the devices of other people.

The firmware wifisniffer: Copyright (c) JeonghunLee, https://github.com/JeonghunLee/wifisniffer

    <0xDEADBEEF> <length of the rest> <0xA5A5A5A5, seconds, microseconds, channel, signal, length of the frame> <frame>
"""

import struct
from dataclasses import dataclass, replace

SYNC = struct.pack("<I", 0xDEADBEEF)
START = struct.Struct("<4sI")
PREFIX = struct.Struct("<IIIBbH")
MAGIC = 0xA5A5A5A5
LONGEST = 4096
HEADER = 24  # bytes of an 802.11 header with three addresses
PCAP_802_11 = 105
# The test "radio" of the firmware in mcp/pipeline_runner/Board-ESP32 sends with this made-up address, on this channel.
BOARD = bytes.fromhex("020000000001")
CHANNEL = 1
KINDS = ("management", "control", "data", "extension")


@dataclass(frozen=True)
class Frame:
    seconds: float
    channel: int
    signal: int  # dBm
    content: bytes
    length: int  # in the air; the content can be cut

    @property
    def kind(self) -> str:
        return KINDS[self.content[0] >> 2 & 3] if self.content else "empty"

    @property
    def repeated(self) -> bool:
        """The sender got no answer to this frame before, and sends it again."""
        return len(self.content) > 1 and bool(self.content[1] & 0x08)

    @property
    def to_everyone(self) -> bool:
        """Nobody answers such a frame, so it is never repeated."""
        return len(self.content) > 4 and bool(self.content[4] & 1)

    @property
    def sender(self) -> bytes:
        """Return the address of the sender, or b"" if the frame has none, such as an ACK."""
        return self.content[10:16] if self.kind in ("management", "data") and len(self.content) >= HEADER else b""


class FrameReader:
    """Finds the frames in the bytes of the USB port, also when the first bytes belong to a frame that began earlier."""

    def __init__(self) -> None:
        self._rest = b""
        self.skipped = 0  # bytes that belong to no complete frame

    def feed(self, data: bytes) -> list[Frame]:
        self._rest += data
        frames = []
        while True:
            start = self._rest.find(SYNC)
            if start < 0:  # the last bytes can be the beginning of SYNC
                self._skip(max(len(self._rest) - len(SYNC) + 1, 0))
                return frames
            self._skip(start)
            if len(self._rest) < START.size + PREFIX.size:
                return frames
            _, record = START.unpack_from(self._rest)
            magic, seconds, microseconds, channel, signal, length = PREFIX.unpack_from(self._rest, START.size)
            if magic != MAGIC or record != PREFIX.size + length or length > LONGEST:
                self._skip(1)
                continue
            end = START.size + record
            if len(self._rest) < end:
                return frames
            content = self._rest[START.size + PREFIX.size : end]
            frames.append(Frame(seconds + microseconds / 1e6, channel, signal, content, length))
            self._rest = self._rest[end:]

    def _skip(self, count: int) -> None:
        self.skipped += count
        self._rest = self._rest[count:]


def frames_of(frames: list[Frame], address: bytes) -> list[Frame]:
    """Return only what this device has sent, without content and without the address of another device."""
    return [replace(frame, content=_header(frame.content)) for frame in frames if frame.sender == address]


def _header(content: bytes) -> bytes:
    """Keep the header. Its first and third address stay only if they mean a group, such as "to everyone"."""
    receiver, network = (part if part[0] & 1 else bytes(6) for part in (content[4:10], content[16:22]))
    return content[:4] + receiver + content[10:16] + network + content[22:HEADER]


def pcap(frames: list[Frame]) -> bytes:
    """Return a recording for Wireshark or tcpdump."""
    parts = [struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, PCAP_802_11)]
    for frame in frames:
        seconds, microseconds = divmod(round(frame.seconds * 1e6), 1_000_000)
        parts.append(struct.pack("<IIII", seconds, microseconds, len(frame.content), frame.length) + frame.content)
    return b"".join(parts)
