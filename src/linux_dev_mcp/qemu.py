"""Virtual target board: a Cortex-M3 (mps2-an385) emulated by QEMU."""

import json
import resource
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

QEMU = "qemu-system-arm"
LOG_LIMIT = 32 * 1024
EM_ARM = 40
PT_LOAD = 1

# QEMU is killed when the thread that started it ends (setpriv --pdeathsig), so it
# cannot outlive this server. Tool threads are short-lived; this one is not.
_spawner = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qemu-spawner")


def _check_firmware(path: Path) -> None:
    if not path.is_absolute():
        raise ToolError("The firmware path must be an absolute path on the Linux development server.")
    if not path.is_file():
        raise ToolError(f"No firmware file at {path}.")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ToolError(f"Cannot read {path}: {exc.strerror}") from exc
    if data[:6] != b"\x7fELF\x01\x01" or int.from_bytes(data[18:20], "little") != EM_ARM:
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


class QemuTarget:
    """A running virtual board."""

    def __init__(self, firmware: Path) -> None:
        _check_firmware(firmware)
        if not shutil.which(QEMU):
            raise ToolError(f"{QEMU} is not installed. On Ubuntu: sudo apt install qemu-system-arm")

        self._log = bytearray()
        self._truncated = False
        self._closed = False
        self._changed = threading.Condition()
        self._stderr = tempfile.TemporaryFile()
        self._uart, uart = socket.socketpair()
        self._qmp, qmp = socket.socketpair()
        # QEMU aborts when the firmware locks up. Writing its core dump can take 10 seconds, and a
        # limit of 1 is the only one that also stops dumps piped to a crash handler (see core(5)).
        no_core_dump = [] if resource.getrlimit(resource.RLIMIT_CORE)[1] == 0 else ["prlimit", "--core=1"]
        with uart, qmp:
            command = [
                *no_core_dump,
                "setpriv", "--pdeathsig", "KILL", QEMU,
                "-machine", "mps2-an385", "-nodefaults", "-display", "none", "-nic", "none",
                "-chardev", f"socket,id=uart,fd={uart.fileno()}", "-serial", "chardev:uart",
                "-chardev", f"socket,id=qmp,fd={qmp.fileno()}", "-mon", "chardev=qmp,mode=control",
                "-kernel", str(firmware),
            ]  # fmt: skip
            self._process = _spawner.submit(
                subprocess.Popen,
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,  # stdout carries the MCP protocol
                stderr=self._stderr,
                pass_fds=(uart.fileno(), qmp.fileno()),
            ).result()

        self._uart.settimeout(0)
        self._qmp.settimeout(10)
        self._qmp_reader = self._qmp.makefile("rb")
        threading.Thread(target=self._read_uart, daemon=True).start()
        try:
            self._receive()  # greeting
            self._execute("qmp_capabilities")
        except ToolError:
            self.stop()
            raise

    @property
    def running(self) -> bool:
        # The UART closes just before the process can be reaped.
        return not self._closed and self._process.poll() is None

    def reset(self) -> None:
        """Reset the board and start a new UART log."""
        self._execute("stop")
        with self._changed:
            # The board is paused, so everything still in the socket is from before the reset.
            self._drain()
            self._log.clear()
            self._truncated = False
        self._execute("system_reset", until_event="RESET")
        self._execute("cont")

    def read_log(self, wait_for: str | None, timeout_seconds: float) -> tuple[str, bool]:
        """Return the UART log since the last flash or reset, and whether its start was dropped."""
        with self._changed:
            if wait_for:
                needle = wait_for.encode()
                self._changed.wait_for(lambda: needle in self._log or self._closed, timeout_seconds)
            return self._log.decode(errors="replace"), self._truncated

    def stop(self) -> None:
        self._process.kill()
        self._process.wait()
        self._qmp_reader.close()
        self._qmp.close()

    def _read_uart(self) -> None:
        while not self._closed:
            with self._changed:
                self._drain()
            time.sleep(0.02)
        self._uart.close()

    def _drain(self) -> None:
        """Move pending UART output to the log. The caller holds self._changed."""
        for _ in range(64):  # let other threads in while the board floods the UART
            try:
                data = self._uart.recv(65536)
            except BlockingIOError:
                return
            except OSError:
                data = b""
            if not data:
                self._closed = True
                self._changed.notify_all()
                return
            self._log += data
            if len(self._log) > LOG_LIMIT:
                del self._log[:-LOG_LIMIT]
                self._truncated = True
            self._changed.notify_all()

    def _execute(self, command: str, until_event: str | None = None) -> None:
        try:
            self._qmp.sendall(json.dumps({"execute": command}).encode() + b"\n")
        except OSError:
            raise self._failure() from None
        returned, event_seen = False, until_event is None
        while not (returned and event_seen):
            message = self._receive()
            if "error" in message:
                raise ToolError(f"QEMU rejected {command}: {message['error'].get('desc')}")
            returned = returned or "return" in message
            event_seen = event_seen or message.get("event") == until_event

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
        self._stderr.seek(0)
        detail = self._stderr.read(2000).decode(errors="replace").strip()
        return ToolError(f"The virtual board is not running. Flash it again. {detail}".strip())
