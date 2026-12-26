"""Virtual target boards emulated by QEMU: a Cortex-M3 (mps2-an385), and an ESP32."""

import json
import re
import resource
import shutil
import select
import socket
import subprocess
import tempfile
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from sub_mcp.boards.uart import Uart
from sub_mcp.debug.cortex_m import CrashDump, decode, to_hex
from sub_mcp.debug.elf import Functions, read_arm_firmware, read_elf
from sub_mcp.debug.esp32 import find_tool, flash_image

ARM, ESP32 = "qemu-mps2-an385", "qemu-esp32"  # target in devices.toml
REGISTER_NAMES = {"R13": "sp", "R14": "lr", "R15": "pc"}

# QEMU is killed when the thread that started it ends (setpriv --pdeathsig), so it
# cannot outlive this server. Tool threads are short-lived; this one is not.
_spawner = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qemu-spawner")


def find_qemu(target: str) -> str:
    if target == ESP32:
        return find_tool("qemu-system-xtensa")
    if program := shutil.which("qemu-system-arm"):
        return program
    raise ToolError("qemu-system-arm is not installed. On Ubuntu: sudo apt install qemu-system-arm")


def _parse_registers(text: str) -> dict[str, int]:
    """Parse the CPU state that QEMU prints for `info registers` and when it aborts."""
    if xtensa := re.findall(r"\b(PC|A\d\d)=([0-9a-f]{8})", text):
        return {name.lower() if name == "PC" else f"a{int(name[1:])}": int(value, 16) for name, value in xtensa}
    pairs = re.findall(r"\b(R\d\d|XPSR)=([0-9a-f]{8})", text)
    return {
        REGISTER_NAMES.get(name) or (name.lower() if name == "XPSR" else f"r{int(name[1:])}"): int(value, 16)
        for name, value in pairs
    }


class QemuTarget:
    """A running virtual board."""

    def __init__(self, firmware: Path, target: str = ARM) -> None:
        self._target, program = target, find_qemu(target)
        self._functions = Functions(read_elf(firmware) if target == ESP32 else read_arm_firmware(firmware))
        image = flash_image(firmware) if target == ESP32 else b""

        self._stderr = tempfile.TemporaryFile()
        self._directory = tempfile.TemporaryDirectory(prefix="lnxdev-mcp-")  # only this user can enter it
        self.gdb_address = f"{self._directory.name}/gdb"
        if target == ESP32:
            flash = Path(self._directory.name, "flash.bin")
            flash.write_bytes(image)
            machine = [
                "-machine", "esp32", "-drive", f"file={flash},if=mtd,format=raw",
                "-global", "driver=timer.esp32.timg,property=wdt_disable,value=true",  # as idf.py does
            ]  # fmt: skip
        else:
            machine = ["-machine", "mps2-an385", "-kernel", str(firmware)]
        self._uart_socket, uart = socket.socketpair()
        self._qmp, qmp = socket.socketpair()
        # QEMU aborts when the firmware locks up. Writing its core dump can take 10 seconds, and a
        # limit of 1 is the only one that also stops dumps piped to a crash handler (see core(5)).
        no_core_dump = [] if resource.getrlimit(resource.RLIMIT_CORE)[1] == 0 else ["prlimit", "--core=1"]
        with uart, qmp:
            command = [
                *no_core_dump,
                "setpriv", "--pdeathsig", "KILL", program, *machine,
                "-nodefaults", "-display", "none", "-nic", "none",
                "-chardev", f"socket,id=uart,fd={uart.fileno()}", "-serial", "chardev:uart",
                "-chardev", f"socket,id=qmp,fd={qmp.fileno()}", "-mon", "chardev=qmp,mode=control",
                "-chardev", f"socket,id=gdb,path={self.gdb_address},server=on,wait=off", "-gdb", "chardev:gdb",
                "-S",  # wait for "cont", because firmware that locks up at once ends QEMU
            ]  # fmt: skip
            self._process = _spawner.submit(
                subprocess.Popen,
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,  # stdout carries the MCP protocol
                stderr=self._stderr,
                pass_fds=(uart.fileno(), qmp.fileno()),
            ).result()

        self._uart_socket.setblocking(False)
        self.uart = Uart(lambda: self._uart_socket.recv(65536), self._send_uart, self._uart_socket.close)
        self._qmp.settimeout(10)
        self._qmp_reader = self._qmp.makefile("rb")
        try:
            self._receive()  # greeting
            self._execute("qmp_capabilities")
        except ToolError:
            self.stop()
            raise
        try:
            self._execute("cont")
        except ToolError:
            # Firmware that locks up at once can end QEMU before it answers. crash_dump() explains that.
            if self._process.poll() is None:
                self.stop()
                raise

    @property
    def running(self) -> bool:
        # The UART closes just before the process can be reaped.
        return not self.uart.closed and self._process.poll() is None

    def reset(self) -> None:
        """Reset the board and start a new UART log."""
        self._execute("stop")
        # The board is paused, so everything still in the socket is from before the reset.
        self.uart.clear()
        self._execute("system_reset", until_event="RESET")
        self._execute("cont")

    def resume(self) -> None:
        """Run again, in case a debugger left the board paused."""
        self._execute("cont")

    def profile(self, seconds: float) -> Counter[str]:
        """Count how often each function is running when the board is sampled."""
        samples: Counter[str] = Counter()
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            samples[self._functions.name_at(self.read_registers()["pc"])] += 1
            time.sleep(0.005)
        return samples

    def read_registers(self) -> dict[str, int]:
        with self._paused():
            return self._read_registers()

    def read_word(self, address: int) -> int:
        with self._paused():
            words = self._read_words(address, 1)
        if not words:
            raise ToolError(f"Nothing is mapped at {to_hex(address)}.")
        return words[0]

    def crash_dump(self) -> CrashDump:
        if self._target == ESP32 and self.running:
            raise ToolError("Only faults of a Cortex-M processor can be explained. The ESP32 prints its own report on the UART.")
        try:
            with self._paused():
                return decode(self._read_registers(), self._read_words)
        except ToolError:
            if self._process.poll() is None:
                raise
        # A lockup aborts QEMU, which leaves only the registers in its error output.
        output = self._error_output()
        lockup = re.search(r"Lockup: .*", output)
        return CrashDump(
            crashed=lockup is not None,
            running=False,
            summary=f"{lockup[0]}. The virtual board has stopped." if lockup else f"QEMU has stopped. {output}",
            fault_flags=[],
            fault_address=None,
            fault_frame=None,
            registers={name: to_hex(value) for name, value in _parse_registers(output).items()},
            stack=[],
        )

    @contextmanager
    def _paused(self) -> Iterator[None]:
        self._execute("stop")
        try:
            yield
        finally:
            self._execute("cont")

    def _read_registers(self) -> dict[str, int]:
        return _parse_registers(self._monitor("info registers"))

    def _read_words(self, address: int, count: int) -> list[int]:
        """Read 32-bit words, up to the first one that is not mapped."""
        lines = self._monitor(f"xp /{count}wx {address:#x}").splitlines()
        return [int(word, 16) for line in lines for word in re.findall(r" 0x([0-9a-f]{8})", line)]

    def _monitor(self, line: str) -> str:
        return self._execute("human-monitor-command", arguments={"command-line": line})

    def stop(self) -> None:
        self._process.kill()
        self._process.wait()
        self._qmp_reader.close()
        self._qmp.close()
        self.uart.close()
        self._directory.cleanup()

    def _send_uart(self, data: bytes) -> None:
        while data:
            if not select.select([], [self._uart_socket], [], 5)[1]:
                raise TimeoutError("the firmware is not reading its input")
            data = data[self._uart_socket.send(data) :]
        # An idle QEMU does not notice that the firmware has enabled its receiver. Any command wakes it.
        self._execute("query-status")

    def _execute(self, command: str, arguments: dict | None = None, until_event: str | None = None) -> Any:
        request = {"execute": command, "arguments": arguments or {}}
        try:
            self._qmp.sendall(json.dumps(request).encode() + b"\n")
        except OSError:
            raise self._failure() from None
        result, returned, event_seen = None, False, until_event is None
        while not (returned and event_seen):
            message = self._receive()
            if "error" in message:
                raise ToolError(f"QEMU rejected {command}: {message['error'].get('desc')}")
            if "return" in message:
                result, returned = message["return"], True
            event_seen = event_seen or message.get("event") == until_event
        return result

    def _receive(self) -> dict:
        try:
            line = self._qmp_reader.readline()
        except TimeoutError:
            raise ToolError("QEMU did not respond.") from None
        except OSError:
            line = b""
        if not line:
            raise self._failure()
        return json.loads(line)

    def _failure(self) -> ToolError:
        try:
            self._process.wait(5)
        except subprocess.TimeoutExpired:
            pass
        return ToolError(f"The virtual board is not running. Flash it again. {self._error_output()}".strip())

    def _error_output(self) -> str:
        self._stderr.seek(0)
        return self._stderr.read(4000).decode(errors="replace").strip()
