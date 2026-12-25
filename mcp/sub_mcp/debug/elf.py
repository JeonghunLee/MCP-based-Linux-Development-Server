"""Check firmware files and look up their functions."""

import struct
from bisect import bisect_right
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

EM_ARM = 40
PT_LOAD = 1
SHT_SYMTAB = 2
STT_FUNC = 2


def read_elf(path: Path) -> bytes:
    if not path.is_absolute():
        raise ToolError("The firmware path must be an absolute path on the Linux development server.")
    if not path.is_file():
        raise ToolError(f"No firmware file at {path}.")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ToolError(f"Cannot read {path}: {exc.strerror}") from exc
    if data[:4] != b"\x7fELF":
        raise ToolError(f"{path} is not an ELF file.")
    return data


def read_arm_firmware(path: Path) -> bytes:
    """Read a firmware file and check that it is complete and can run on a 32-bit ARM board."""
    data = read_elf(path)
    if data[4:6] != b"\x01\x01" or int.from_bytes(data[18:20], "little") != EM_ARM:
        raise ToolError(f"{path} is not a 32-bit little-endian ARM ELF file.")

    # QEMU silently runs an ELF file it cannot load as a raw image, so check that it is complete.
    try:
        (table,) = struct.unpack_from("<I", data, 28)
        entry_size, count = struct.unpack_from("<HH", data, 42)
        segments = [struct.unpack_from("<IIIII", data, table + i * entry_size) for i in range(count)]
    except struct.error:
        raise ToolError(f"{path} is truncated.") from None
    loads = [(offset, size) for kind, offset, _, _, size in segments if kind == PT_LOAD]
    if not any(size for _, size in loads):
        raise ToolError(f"{path} has nothing to load. Link the firmware before flashing it.")
    if any(offset + size > len(data) for offset, size in loads):
        raise ToolError(f"{path} is truncated.")
    return data


class Functions:
    """The functions of a 32-bit ARM ELF file, by address."""

    def __init__(self, data: bytes) -> None:
        try:
            symbols = self._read(data)
        except (struct.error, IndexError):
            symbols = {}  # stripped or damaged symbol table
        self._addresses = sorted(symbols)
        self._names = [symbols[address] for address in self._addresses]

    def name_at(self, address: int) -> str:
        index = bisect_right(self._addresses, address) - 1
        return self._names[index] if index >= 0 else f"0x{address:08x}"

    @staticmethod
    def _read(data: bytes) -> dict[int, str]:
        (table,) = struct.unpack_from("<I", data, 32)
        entry_size, count = struct.unpack_from("<HH", data, 46)
        sections = [struct.unpack_from("<10I", data, table + i * entry_size) for i in range(count)]
        symbols = {}
        for _, kind, _, _, offset, size, link, *_ in sections:
            if kind != SHT_SYMTAB:
                continue
            strings = sections[link][4]
            for position in range(offset, offset + size, 16):
                name, address, _, info, _, section = struct.unpack_from("<IIIBBH", data, position)
                if info & 0xF == STT_FUNC and section:
                    start = strings + name
                    symbols[address & ~1] = data[start : data.index(b"\0", start)].decode(errors="replace")
        return symbols
