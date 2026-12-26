"""A small C program that talks to the board, started through a test tool or a profiler."""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from sub_mcp.profiling.profiler import profiler_command, profiler_output, profiler_result

SOURCE = Path(__file__).with_name("program") / "board_client.c"
# ltrace sees only calls that are looked up when they happen.
BUILD = ["gcc", "-g", "-O1", "-Wall", "-Werror", "-no-pie", "-fcf-protection=none", "-Wl,-z,lazy", "-pthread"]
MESSAGES = 20
TIMEOUT = 60


@dataclass(frozen=True)
class ToolRun:
    code: int  # of the program, or of the tool if it has found an error
    lines: list[str]  # the most important lines of the tool
    output: str  # of the program


class BoardClient:
    def __init__(self, port: str = "") -> None:
        self._port = port

    def connect(self) -> None:
        if not self._port:
            from test_equipments.settings import board_with

            self._port = board_with("serial")[1].serial
        self._folder = tempfile.TemporaryDirectory(prefix="client-")
        self._program = Path(self._folder.name) / "board_client"
        try:
            built = subprocess.run([*BUILD, "-o", str(self._program), str(SOURCE)], capture_output=True, text=True, timeout=TIMEOUT)
            if built.returncode:
                raise RuntimeError(f"The client cannot be built: {built.stderr[-1000:]}")
        except BaseException:
            self.disconnect()
            raise

    def disconnect(self) -> None:
        self._folder.cleanup()

    def run(self, tool: str, mistake: str = "") -> ToolRun:
        """Send and receive some messages, and let the program make a mistake on purpose if one is named."""
        output = profiler_output(tool, Path(self._folder.name) / f"{mistake or 'good'}.log")
        command = [str(self._program), self._port, str(MESSAGES), *([mistake] if mistake else [])]
        done = subprocess.run(
            profiler_command(tool, command, output), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=TIMEOUT
        )
        return ToolRun(done.returncode, profiler_result(tool, output), done.stdout + done.stderr)


class MockBoardClient:
    """The lines that the real tools write about this program."""

    LINES = {
        ("memcheck", ""): (0, ["ERROR SUMMARY: 0 errors from 0 contexts (suppressed: 0 from 0)"]),
        ("memcheck", "leak"): (99, ["1,000 bytes in 1 blocks are definitely lost in loss record 1 of 1", "ERROR SUMMARY: 1 errors from 1 contexts"]),
        ("helgrind", ""): (0, ["ERROR SUMMARY: 0 errors from 0 contexts (suppressed: 0 from 0)"]),
        ("helgrind", "race"): (99, ["Possible data race during read of size 8 by thread #1", "ERROR SUMMARY: 2 errors from 2 contexts"]),
        ("gdb", "crash"): (1, ['Thread 1 "board_client" received signal SIGSEGV, Segmentation fault.', "#0  crash_client () at board_client.c:88", "#1  main ()"]),
        ("ltrace", ""): (0, ["% time     seconds  usecs/call     calls      function", " 50.00    0.100000        5000        20 write"]),
        ("massif", ""): (0, ["Highest use of the heap: 5400 bytes"]),
        ("massif", "heap"): (0, ["Highest use of the heap: 1005400 bytes", "1000000 bytes  use_memory (board_client.c:78)"]),
        ("time", ""): (0, ["Elapsed (wall clock) time (h:mm:ss or m:ss): 0:00.40", "Maximum resident set size (kbytes): 1800", "Voluntary context switches: 60"]),
    }  # fmt: skip

    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def run(self, tool: str, mistake: str = "") -> ToolRun:
        code, lines = self.LINES[tool, mistake]
        return ToolRun(code, lines, f"0 of {MESSAGES} messages were wrong\n")
