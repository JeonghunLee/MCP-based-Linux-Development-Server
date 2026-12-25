"""Example for the pipeline "hello": checks the firmware file. Pytest starts in the directory of the project."""

from pathlib import Path


def test_firmware_is_for_arm():
    header = Path("hello.elf").read_bytes()[:20]
    assert header[:5] == b"\x7fELF\x01", "not a 32-bit ELF file"
    assert int.from_bytes(header[18:20], "little") == 40, "not for ARM"
