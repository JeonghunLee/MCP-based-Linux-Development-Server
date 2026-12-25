"""Power supplies and other instruments that understand SCPI, over the network or a serial port."""

import socket
import time
from types import TracebackType

import serial
from mcp.server.mcpserver.exceptions import ToolError

TIMEOUT_SECONDS = 5


class Scpi:
    """One connection to an instrument at "host:port" or a serial port such as /dev/ttyUSB1."""

    def __init__(self, address: str, baudrate: int) -> None:
        self._address = address
        try:
            if address.startswith("/"):
                port = serial.Serial(address, baudrate, timeout=0.1, write_timeout=TIMEOUT_SECONDS, exclusive=True)
                self._send, self._receive, self._close = port.write, lambda: port.read(4096), port.close
            else:
                host, _, number = address.rpartition(":")
                connection = socket.create_connection((host, int(number)), TIMEOUT_SECONDS)
                self._send, self._close = connection.sendall, connection.close
                self._receive = lambda: self._receive_from(connection)
        except (OSError, ValueError, OverflowError) as exc:
            raise ToolError(f"Cannot connect to the instrument at {address}: {exc}") from exc

    def __enter__(self) -> "Scpi":
        return self

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        self._close()

    @staticmethod
    def _receive_from(connection: socket.socket) -> bytes:
        data = connection.recv(4096)
        if not data:
            raise ConnectionError("the instrument closed the connection")
        return data

    def write(self, command: str) -> None:
        try:
            self._send(command.encode("ascii") + b"\n")
        except OSError as exc:
            raise ToolError(f"Cannot send to the instrument at {self._address}: {exc}") from exc

    def query(self, command: str) -> str:
        self.write(command)
        answer, deadline = b"", time.monotonic() + TIMEOUT_SECONDS
        while not answer.endswith(b"\n"):
            if time.monotonic() > deadline:
                raise ToolError(f"The instrument at {self._address} did not answer {command}.")
            try:
                answer += self._receive()
            except TimeoutError:
                continue  # the deadline ends the loop
            except OSError as exc:
                raise ToolError(f"Cannot read from the instrument at {self._address}: {exc}") from exc
        return answer.decode("ascii", errors="replace").strip()


class PowerSupply:
    """One output of a power supply, controlled with standard SCPI commands."""

    def __init__(self, connection: Scpi, channel: int | None) -> None:
        self._connection = connection
        connection.write("*CLS")  # forget errors of earlier users
        if channel is not None:
            connection.write(f"INST:NSEL {channel}")
            self._check()

    def switch(self, on: bool) -> None:
        self._connection.write(f"OUTP {'ON' if on else 'OFF'}")
        self._check()

    def measure(self) -> tuple[float, float]:
        """Return the voltage and the current at the output."""
        answers = [self._connection.query(command) for command in ("MEAS:VOLT?", "MEAS:CURR?")]
        try:
            return float(answers[0]), float(answers[1])
        except ValueError:
            raise ToolError(f"The power supply answered {answers} instead of numbers.") from None

    def _check(self) -> None:
        error = self._connection.query("SYST:ERR?")
        if error.split(",")[0].strip() not in ("0", "+0"):
            raise ToolError(f"The power supply reports: {error}")
