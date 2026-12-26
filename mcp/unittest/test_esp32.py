"""ESP32: the image for QEMU, and which programs are used. The board itself is tested by the pipelines Sim-ESP32 and Board-ESP32."""

import json
from pathlib import Path

import pytest

from main_mcp.config import ToolError
from sub_mcp.boards import qemu
from sub_mcp.debug import esp32, openocd


@pytest.fixture
def firmware(tmp_path):
    elf = tmp_path / "app.elf"
    elf.write_bytes(b"\x7fELF\x01\x01" + bytes(12) + (94).to_bytes(2, "little") + bytes(40))
    (tmp_path / "boot.bin").write_bytes(b"BOOT")
    (tmp_path / "app.bin").write_bytes(b"APP")
    files = {"flash_settings": {"flash_size": "2MB"}, "flash_files": {"0x1000": "boot.bin", "0x10000": "app.bin"}}
    (tmp_path / "flasher_args.json").write_text(json.dumps(files))
    return elf


def test_flash_image(firmware):
    image = esp32.flash_image(firmware)
    assert len(image) == 2 * 2**20 and image[:4] == b"\xff" * 4
    assert image[0x1000:0x1005] == b"BOOT\xff" and image[0x10000:0x10004] == b"APP\xff"


def test_firmware_that_is_not_complete(firmware):
    (firmware.parent / "app.bin").unlink()
    with pytest.raises(ToolError, match="Cannot read the firmware"):
        esp32.flash_image(firmware)
    (firmware.parent / "flasher_args.json").unlink()
    with pytest.raises(ToolError, match="idf.py build"):
        esp32.flash_image(firmware)
    firmware.write_bytes(firmware.read_bytes()[:18] + (40).to_bytes(2, "little") + bytes(40))
    with pytest.raises(ToolError, match="not a firmware for the ESP32"):
        esp32.flash_image(firmware)


def test_openocd_of_espressif_only_for_its_boards(tmp_path, monkeypatch):
    monkeypatch.setattr(openocd, "find_openocd", lambda: "openocd")
    monkeypatch.setattr(openocd, "find_tool", lambda name: name)
    other = tmp_path / "board-a.cfg"
    other.write_text("source [find target/stm32f4x.cfg]\n")
    board = Path(__file__).parents[1] / "configs" / "Board-ESP32.cfg"
    assert openocd.openocd_command(str(other))[0] == "openocd" and openocd.openocd_command(str(board))[0] == "openocd-esp32"


def test_registers_of_both_processors():
    assert qemu._parse_registers("PC=400d1234 PS=00060030\nA00=800d5678 A01=3ffb0000") == {"pc": 0x400D1234, "a0": 0x800D5678, "a1": 0x3FFB0000}
    assert qemu._parse_registers("R00=00000001 R15=00000200 XPSR=41000000") == {"r0": 1, "pc": 0x200, "xpsr": 0x41000000}
