"""What is special about an ESP32: programs of Espressif, and firmware of several files built with ESP-IDF."""

import hashlib
import json
import re
from pathlib import Path
from shutil import which

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import load_tools_dir
from sub_mcp.debug.elf import read_elf

EM_XTENSA = 94
FLASHER_ARGS = "flasher_args.json"  # written by idf.py build: every file of the firmware with its address
SIZES = {f"{size}MB": size * 2**20 for size in (2, 4, 8, 16)}  # the flash chips that QEMU knows
RUNNING = 0x3F400020 + 144  # SHA-256 of the ELF file, in the description of the firmware that runs
INSTALL = "Run scripts/setup_esp_idf.sh on the server."


def is_esp32(firmware: Path) -> bool:
    return int.from_bytes(read_elf(firmware)[18:20], "little") == EM_XTENSA


def find_tool(name: str) -> str:
    """Return a program of ESP-IDF: in mcp/tools, or else in PATH."""
    try:
        own = load_tools_dir() / name
        if own.is_file():
            return str(own)
    except ToolError:
        pass
    if program := which(name):
        return program
    raise ToolError(f"{name} is not installed. {INSTALL}")


def build_folder(firmware: Path) -> Path:
    """Return the folder with all files of the firmware. The ELF file alone has no bootloader and no partition table."""
    if not is_esp32(firmware):
        raise ToolError(f"{firmware} is not a firmware for the ESP32.")
    if not (firmware.parent / FLASHER_ARGS).is_file():
        raise ToolError(f"{firmware.parent} has no {FLASHER_ARGS}. Build the firmware with idf.py build.")
    return firmware.parent


def flash_image(firmware: Path) -> bytes:
    """Return the content of the whole flash, for QEMU."""
    folder = build_folder(firmware)
    try:
        settings = json.loads((folder / FLASHER_ARGS).read_text(encoding="utf-8"))
        image = bytearray(b"\xff" * SIZES[settings["flash_settings"]["flash_size"]])
        for address, name in settings["flash_files"].items():
            data, start = (folder / name).read_bytes(), int(address, 16)
            if start + len(data) > len(image):
                raise ToolError(f"{name} does not fit into the flash.")
            image[start : start + len(data)] = data
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ToolError(f"Cannot read the firmware in {folder}: {exc!r}") from exc
    return bytes(image)


def same_firmware(firmware: Path, words: list[int]) -> bool:
    """Compare a firmware file with the 8 words at RUNNING. The names of another build would be wrong."""
    return b"".join(word.to_bytes(4, "little") for word in words) == hashlib.sha256(read_elf(firmware)).digest()


def needs_own_openocd(config: str) -> bool:
    """The OpenOCD of Ubuntu can stop an ESP32, but cannot write its flash."""
    try:
        return re.search(r"^\s*source \[find (?:target|board)/esp", Path(config).read_text(encoding="utf-8"), re.MULTILINE) is not None
    except OSError:
        return False
