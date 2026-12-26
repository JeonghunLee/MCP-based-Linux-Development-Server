"""Flash, reset, and read a real board through OpenOCD, with the debug probe that its configuration names.

OpenOCD is started for one job and ends with it. It gets its commands through stdin and opens no network port, so no
other account of the server can reach the board.
"""

import random
import re
import select
import shlex
import subprocess
import tempfile
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import which
from types import TracebackType

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import load_tools_dir
from sub_mcp.debug.cortex_m import CrashDump, decode, to_hex
from sub_mcp.debug.elf import Functions, read_elf
from sub_mcp.debug.esp32 import FLASHER_ARGS, RUNNING, build_folder, find_tool, is_esp32, needs_own_openocd, same_firmware

START_SECONDS = 20
FLASH_SECONDS = 300
END = b"\x1a"  # after each command and each answer
REGISTER = re.compile(r"^\(\d+\) (\w+) \(/32\): 0x([0-9a-f]{8})", re.MULTILINE | re.IGNORECASE)
PROGRAM_COUNTER = re.compile(r"^pc \(/32\): 0x([0-9a-f]+)", re.MULTILINE | re.IGNORECASE)
WORDS = re.compile(r"^0x[0-9a-f]{8}: ((?:[0-9a-f]{8} ?)+)", re.MULTILINE | re.IGNORECASE)
CORE = {*(f"r{number}" for number in range(13)), "sp", "lr", "pc", "xpsr"}


def find_openocd() -> str:
    """Return the program: mcp/tools/openocd, or else the one of the system."""
    try:
        own = load_tools_dir() / "openocd"
        if own.is_file():
            return str(own)
    except ToolError:
        pass
    if program := which("openocd"):
        return program
    raise ToolError("OpenOCD is not installed. On Ubuntu: sudo apt install openocd")


def openocd_command(config: str, *settings: str) -> list[str]:
    if not Path(config).is_file():
        raise ToolError(f"The OpenOCD configuration {config} does not exist. See openocd in devices.toml.")
    program = find_tool("openocd-esp32") if needs_own_openocd(config) else find_openocd()
    command = [program, "--search", str(Path(config).parent)]
    for setting in ("telnet_port disabled", *settings):
        command += ["--command", setting]
    return [*command, "--file", config]


def gdb_address(config: str, log: str) -> str:
    """Return what GDB connects to: it starts OpenOCD itself and talks to it through a pipe."""
    command = openocd_command(config, "tcl_port disabled", "gdb_port pipe", f"log_output {{{log}}}")
    # Without this, the firmware would stay stopped when GDB has left.
    command += ["--command", "[target current] configure -event gdb-detach {resume}"]
    return f"| {shlex.join(command)}"


class OpenOcd:
    """One session with a board."""

    def __init__(self, config: str) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="openocd-")
        self._log = Path(self._folder.name) / "log"
        self._seen = 0  # length of the log before the current command
        command = openocd_command(config, "gdb_port disabled", "tcl_port pipe", f"log_output {{{self._log}}}")
        try:
            self._process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0
            )
        except OSError as exc:
            self._folder.cleanup()
            raise ToolError(f"Cannot start OpenOCD: {exc}") from exc
        try:
            self.run("version", START_SECONDS)
        except BaseException:
            self._close()
            raise

    def __enter__(self) -> "OpenOcd":
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        self._close()

    def _close(self) -> None:
        try:
            self._process.stdin.write(b"shutdown" + END)
            self._process.wait(3)
        except (OSError, subprocess.TimeoutExpired):
            self._process.kill()
            self._process.wait()
        self._process.stdin.close()
        self._process.stdout.close()
        self._folder.cleanup()

    def run(self, command: str, timeout_seconds: float = 10) -> str:
        """Run one command and return its output. An error of OpenOCD becomes a ToolError with the reason."""
        # OpenOCD can print other text in between, so the answer has a mark of its own.
        mark = f"ldm-{uuid.uuid4().hex[:12]}"
        request = f'set ldm_code [catch {{capture {{{command}}}}} ldm_text]; return "{mark}$ldm_code$ldm_text"'
        self._seen = len(self._read_log())
        try:
            self._process.stdin.write(request.encode() + END)
            answer = self._receive(mark.encode(), timeout_seconds)
        except BrokenPipeError:
            raise self._failure("OpenOCD has ended") from None
        if answer[:1] != "0":
            raise self._failure(f"OpenOCD could not do {command.split()[0]!r}", answer[1:])
        return answer[1:]

    def _receive(self, mark: bytes, timeout_seconds: float) -> str:
        received, deadline = b"", time.monotonic() + timeout_seconds
        while True:
            start = received.find(mark)
            if start >= 0 and (end := received.find(END, start)) >= 0:
                return received[start + len(mark) : end].decode(errors="replace")
            if (left := deadline - time.monotonic()) <= 0:
                raise self._failure(f"OpenOCD did not answer within {timeout_seconds:g} seconds")
            if select.select([self._process.stdout], [], [], left)[0]:
                data = self._process.stdout.read(65536)
                if not data:
                    raise self._failure("OpenOCD has ended")
                received += data

    def _read_log(self) -> str:
        try:
            return self._log.read_text(errors="replace")
        except OSError:
            return ""

    def _failure(self, what: str, answer: str = "") -> ToolError:
        """Give the reason of this command. Only if it left none, show the errors before it, such as a missing board."""
        log = self._read_log()
        for text in (log[self._seen :], log):
            errors = [line for line in text.splitlines() if line.startswith("Error")][-4:]
            if reason := " ".join([*errors, *answer.split()]):
                return ToolError(f"{what}. {reason[-1000:]}")
        return ToolError(f"{what}. {log[-300:]}".strip())

    def is_cortex_m(self) -> bool:
        return self.run("[target current] cget -type").strip() == "cortex_m"

    @contextmanager
    def paused(self) -> Iterator[None]:
        """Stop the processor for a moment. One that was stopped before stays stopped."""
        self.run("poll")
        halted = self.run("[target current] curstate").strip() == "halted"
        if not halted:
            self.run("halt")
        try:
            yield
        finally:
            if not halted:
                self.run("resume")

    def registers(self) -> dict[str, int]:
        found = {name.lower(): int(value, 16) for name, value in REGISTER.findall(self.run("reg"))}
        found = {{"r13": "sp", "r14": "lr", "r15": "pc"}.get(name, name): value for name, value in found.items()}
        return {name: value for name, value in found.items() if name in CORE}

    def words(self, address: int, count: int) -> list[int]:
        """Read 32-bit words, or return none if they are not mapped."""
        try:
            text = self.run(f"mdw {address:#x} {count}")
        except ToolError:
            return []
        return [int(word, 16) for line in WORDS.findall(text) for word in line.split()]


def flash(config: str, firmware: Path, before_start: Callable[[], None] = lambda: None) -> None:
    """Write and check the firmware, then start it. before_start is called while the processor is stopped."""
    read_elf(firmware)
    if re.search(r"[{}\\\n]", str(firmware)):
        raise ToolError("The path of the firmware must not contain braces, backslashes, or line breaks.")
    with OpenOcd(config) as board:
        if is_esp32(firmware):
            board.run(f"program_esp_bins {{{build_folder(firmware)}}} {FLASHER_ARGS} verify", FLASH_SECONDS)
        else:
            board.run(f"program {{{firmware}}} verify", FLASH_SECONDS)
        before_start()
        board.run("reset run")


def reset(config: str, before_start: Callable[[], None] = lambda: None) -> None:
    with OpenOcd(config) as board:
        board.run("reset halt")
        before_start()
        board.run("reset run")


def read_register(config: str, name: str, address: int | None) -> str:
    with OpenOcd(config) as board, board.paused():
        if address is None:
            registers = board.registers()
            if name not in registers:
                raise ToolError(f"This board has no register {name}.")
            return to_hex(registers[name])
        if not (words := board.words(address, 1)):
            raise ToolError(f"Nothing can be read at {to_hex(address)}.")
        return to_hex(words[0])


def profile(config: str, firmware: Path, seconds: float) -> dict[str, Counter[str]]:
    """Stop the board again and again for a moment, and count the running function of each processor.

    The board runs slower meanwhile, so the shares are right, but times on the board are not.
    """
    functions = Functions(read_elf(firmware))
    with OpenOcd(config) as board:
        with board.paused():
            if is_esp32(firmware) and not (running := board.words(RUNNING, 8)):
                raise ToolError("The board does not tell which firmware it runs. It may be starting.")
            if is_esp32(firmware) and not same_firmware(firmware, running):
                raise ToolError(f"The board runs another firmware than {firmware}. Flash it first.")
        processors = board.run("target names").split()
        samples = {name: Counter() for name in processors}
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            with board.paused():
                for name in processors:
                    found = PROGRAM_COUNTER.search(board.run(f"targets {name}; reg pc"))
                    if found:
                        samples[name][functions.name_at(int(found[1], 16))] += 1
                board.run(f"targets {processors[0]}")
            time.sleep(random.uniform(0.005, 0.03))  # not in step with a task that runs regularly
    if not any(samples.values()):
        raise ToolError("OpenOCD did not tell which function runs.")
    return samples


def crash_dump(config: str) -> CrashDump:
    with OpenOcd(config) as board:
        if not board.is_cortex_m():
            raise ToolError("Only faults of a Cortex-M processor can be explained. Use run_gdb for this board.")
        with board.paused():
            return decode(board.registers(), board.words)
