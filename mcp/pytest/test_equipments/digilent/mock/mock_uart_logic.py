from __future__ import annotations

from test_interfaces.uart.mock import MockUARTInterface

from ..waveform_math import LogicCapture
from .mock_waveforms import MockWaveFormsController

IDLE_BITS = 3


class MockUARTLogic(MockWaveFormsController):
    """Simulated Analog Discovery 2 whose pin DIO 0 is connected to the TX pin of a simulated UART."""

    def __init__(self, uart: MockUARTInterface) -> None:
        super().__init__()
        self.uart = uart

    def capture_logic(self, samples: int = 4096, sample_rate: float = 1e6, trigger_pin: int | None = None) -> LogicCapture:
        """Return the last transmission: start bit, 8 data bits with the lowest first, and stop bit."""
        self._require_connection()
        if not self.uart.transmissions:
            raise TimeoutError("The UART has sent nothing")
        sent = self.uart.transmissions[-1]
        bits = [1] * IDLE_BITS
        for byte in sent.data:
            bits += [0, *(byte >> bit & 1 for bit in range(8)), 1]
        places = (int(index * sent.baudrate / sample_rate) for index in range(samples))
        return LogicCapture(sample_rate, tuple(bits[place] if place < len(bits) else 1 for place in places))
