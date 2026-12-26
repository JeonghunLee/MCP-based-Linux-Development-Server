"""The processor of a real board, through OpenOCD. The board always runs again afterwards. Its flash is never touched."""

from __future__ import annotations

import re

from test_equipments.settings import instrument


def openocd_of_board() -> str:
    """Return the OpenOCD configuration of the one board that is connected through the FT2232H."""
    from main_mcp.config import load_config

    name, _ = instrument("ftdi")
    found = {device: entry.openocd for device, entry in load_config().devices.items() if entry.openocd and name in entry.equipments}
    if len(found) != 1:
        raise PermissionError(f'These tests need one board with openocd and equipments = ["{name}"] in devices.toml. Found: {", ".join(found) or "none"}.')
    return next(iter(found.values()))


class HILProcessor:
    reset_address = 0x40000400  # of the ESP32, in its ROM
    free_ram = 0x50000000  # RTC slow memory: the test firmware does not use it

    def __init__(self) -> None:
        self._board = None

    def connect(self) -> None:
        from sub_mcp.debug.openocd import OpenOcd

        config = openocd_of_board()
        with open(config, encoding="utf-8") as file:
            if not re.search(r"^\s*source \[find target/esp32\.cfg\]", file.read(), re.MULTILINE):
                raise PermissionError("The addresses in these tests are those of an ESP32, and the board is another one.")
        self._board = OpenOcd(config)
        self._board.__enter__()

    def disconnect(self) -> None:
        if self._board:
            try:
                if self.state() != "running":
                    self.resume()
            finally:
                self._board.__exit__(None, None, None)
                self._board = None

    def state(self) -> str:
        self._board.run("poll")
        return self._board.run("[target current] curstate").strip()

    def halt(self) -> None:
        self._board.run("halt")

    def resume(self) -> None:
        self._board.run("resume")

    def reset_and_halt(self) -> None:
        self._board.run("reset halt", 20)

    def program_counter(self) -> int:
        answer = self._board.run("reg pc")
        if not (found := re.search(r"pc \(/32\): (0x[0-9a-f]+)", answer, re.IGNORECASE)):
            raise RuntimeError(f"OpenOCD did not tell the program counter: {answer!r}")
        return int(found[1], 16)

    def write_words(self, address: int, words: list[int]) -> None:
        self._board.run(f"write_memory {address:#x} 32 {{{' '.join(map(hex, words))}}}")

    def read_words(self, address: int, count: int) -> list[int]:
        return [int(word, 0) for word in self._board.run(f"read_memory {address:#x} 32 {count}").split()]
