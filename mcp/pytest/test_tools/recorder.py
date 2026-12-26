"""Linux tools that watch this test, or the whole server, from connect() to stop()."""

from __future__ import annotations

import ctypes
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from sub_mcp.profiling.profiler import find_perf, profiler_result

PACKAGES = {"strace": "strace", "vmstat": "procps", "tcpdump": "tcpdump"}
READY = {"strace": "attached", "tcpdump": "listening on"}  # what the tool says when it has begun
START_SECONDS = 5
PR_SET_PTRACER, ANY = 0x59616D61, ctypes.c_ulong(-1)


class Recorder:
    """perf, strace, vmstat, or tcpdump. The lines of stop() are those that a step of a pipeline shows with --with."""

    def __init__(self, tool: str, packets: str = "") -> None:
        self.tool, self._packets = tool, packets
        self._process: subprocess.Popen | None = None
        self.lines: list[str] = []

    def _command(self, output: Path) -> list[str]:
        me = str(os.getpid())
        if self.tool == "perf":
            return [find_perf(), "record", "-q", "-g", "-e", "cpu-clock", "-F", "199", "-p", me, "-o", str(output)]
        if not (program := shutil.which(self.tool)):
            raise RuntimeError(f"{self.tool} is not installed. On Ubuntu: sudo apt install {PACKAGES[self.tool]}")
        match self.tool:
            case "strace":
                return [program, "-f", "-c", "-w", "-S", "time", "-p", me, "-o", str(output)]
            case "vmstat":
                return [program, "-n", "-w", "1"]
        return [program, "-i", "any", "-n", "--immediate-mode", "-U", "-w", str(output), *self._packets.split()]

    def connect(self) -> None:
        self._folder = tempfile.TemporaryDirectory(prefix="recorder-")
        self._output, self._messages = Path(self._folder.name) / "output.pcap", Path(self._folder.name) / "messages"
        try:
            command = self._command(self._output)
            if self.tool == "strace":  # Ubuntu lets a program be watched only by its parents, unless it agrees
                ctypes.CDLL(None).prctl(PR_SET_PTRACER, ANY, 0, 0, 0)
            with self._messages.open("wb") as messages:
                out = self._output.open("wb") if self.tool == "vmstat" else subprocess.DEVNULL
                self._process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=messages)
            self._wait_until_ready()
        except BaseException:
            self.disconnect()
            raise

    def _wait_until_ready(self) -> None:
        end, word = time.monotonic() + START_SECONDS, READY.get(self.tool)
        time.sleep(0 if word else 0.3)
        while self._process.poll() is None and word and word not in self._messages.read_text(errors="replace"):
            if time.monotonic() > end:
                raise RuntimeError(f"{self.tool} did not begin within {START_SECONDS} seconds")
            time.sleep(0.02)
        if self._process.poll() is not None:
            raise RuntimeError(f"{self.tool} could not record: {self._messages.read_text(errors='replace').strip()[-500:]}")

    def stop(self) -> list[str]:
        """End the recording, and return its most important lines."""
        if self._process:
            if self.tool == "tcpdump":
                time.sleep(0.3)  # the last packets are still on their way
            self._process.send_signal(signal.SIGINT)
            try:
                self._process.wait(START_SECONDS)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            self._process = None
            self.lines = profiler_result(self.tool, self._output)
        return self.lines

    def disconnect(self) -> None:
        self.stop()
        if self.tool == "strace":
            ctypes.CDLL(None).prctl(PR_SET_PTRACER, 0, 0, 0, 0)
        self._folder.cleanup()
