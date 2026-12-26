"""Turns the backtrace that an ESP32 prints after a crash into names of functions."""

from __future__ import annotations

import re

from sub_mcp.debug.elf import Functions, read_elf


class Backtrace:
    def connect(self) -> None:
        from profilers.firmware_profiler import firmware_of
        from test_equipments.settings import board_with

        self._functions = Functions(read_elf(firmware_of(board_with("serial")[0])))

    def disconnect(self) -> None:
        pass

    def functions(self, output: bytes) -> list[str]:
        """Return the functions of the first backtrace, the innermost one first. The other processor comes second."""
        lines = re.findall(rb"Backtrace:((?: ?0x[0-9a-f]+:0x[0-9a-f]+)+)", output)
        return [self.name_at(int(address, 16)) for address in re.findall(rb"(0x[0-9a-f]+):", lines[0])] if lines else []

    def name_at(self, address: int) -> str:
        return self._functions.name_at(address)


class MockBacktrace(Backtrace):
    def connect(self) -> None:
        pass

    def name_at(self, address: int) -> str:
        return {0x400D1000: "crash_here", 0x400D1100: "hang_here"}.get(address, "run_test")
