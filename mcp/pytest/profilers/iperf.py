"""Speed of a network connection with iperf3. The test starts both ends itself, and only this computer can reach them."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass

LOCAL = "127.0.0.1"
START_SECONDS = 5


@dataclass(frozen=True)
class Speed:
    bits_per_second: float
    repeated: int  # TCP: packets that had to be sent again
    lost_percent: float  # UDP
    jitter_ms: float  # UDP: how irregular the packets arrive
    times: list[float]  # seconds, end of each part of the measurement
    parts: list[float]  # bits per second in each part


def missing_program() -> str:
    """Return what has to be installed, or ""."""
    return "" if shutil.which("iperf3") else "sudo apt install iperf3"


class Iperf:
    def __init__(self) -> None:
        self._server: subprocess.Popen | None = None

    def connect(self) -> None:
        with socket.socket() as free:
            free.bind((LOCAL, 0))
            self._port = str(free.getsockname()[1])
        self._messages = tempfile.TemporaryFile()
        command = ["iperf3", "-s", "-B", LOCAL, "-p", self._port, "--forceflush"]
        self._server = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=self._messages, stderr=subprocess.STDOUT)
        end = time.monotonic() + START_SECONDS
        while b"listening" not in (text := self._read_messages()):
            if self._server.poll() is not None or time.monotonic() > end:
                self.disconnect()
                raise RuntimeError(f"The server of iperf3 did not start: {text.decode(errors='replace').strip()[-300:]}")
            time.sleep(0.02)

    def _read_messages(self) -> bytes:
        self._messages.seek(0)
        return self._messages.read()

    def disconnect(self) -> None:
        if self._server:
            self._server.terminate()
            self._server.wait(START_SECONDS)
            self._messages.close()
        self._server = None

    def tcp(self, seconds: int) -> Speed:
        """Send as fast as possible."""
        return self._measure(seconds)

    def udp(self, megabits: int, seconds: int) -> Speed:
        """Send with a fixed speed, and count what is lost."""
        return self._measure(seconds, "-u", "-b", f"{megabits}M")

    def _measure(self, seconds: int, *options: str) -> Speed:
        command = ["iperf3", "-c", LOCAL, "-p", self._port, "-t", str(seconds), "-i", "0.2", "-J", *options]
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=seconds + 15)
        return read_speed(done.stdout)


def read_speed(text: str) -> Speed:
    """Read the answer of iperf3 --json."""
    answer = json.loads(text)
    if error := answer.get("error"):
        raise RuntimeError(f"iperf3: {error}")
    end, parts = answer["end"], [part["sum"] for part in answer["intervals"]]
    total = end.get("sum_received") or end["sum"]
    return Speed(
        total["bits_per_second"], end.get("sum_sent", {}).get("retransmits", 0), end.get("sum", {}).get("lost_percent", 0.0),
        end.get("sum", {}).get("jitter_ms", 0.0), [part["end"] for part in parts], [part["bits_per_second"] for part in parts],
    )  # fmt: skip
