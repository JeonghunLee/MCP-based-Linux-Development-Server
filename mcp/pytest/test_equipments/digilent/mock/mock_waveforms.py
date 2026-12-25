from __future__ import annotations

import math

from ..waveform_math import Impedance, LogicCapture, ScopeCapture


def _shape(name: str, angle: float) -> float:
    if name == "square":
        return 1.0 if angle % (2 * math.pi) < math.pi else -1.0
    if name == "triangle":
        return 2 / math.pi * math.asin(math.sin(angle))
    return math.sin(angle)


class MockWaveFormsController:
    """Simulated Analog Discovery 2 with the wiring that the output tests need."""

    def __init__(self) -> None:
        self.connected = False
        self.device_name = "Analog Discovery 2 (Mock)"
        self._wave: tuple[float, float, float] | None = None
        self._wave_shape = "sine"
        self._pair_phase: float | None = None
        self._patterns: dict[int, tuple[float, float, float]] = {}
        self._supply = 0.0

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.stop_outputs()
        self.connected = False

    def _require_connection(self) -> None:
        if not self.connected:
            raise RuntimeError("Analog Discovery 2 is not connected")

    def monitor(self) -> dict[str, float]:
        self._require_connection()
        return {"usb_voltage": 5.0, "usb_current": 0.3, "temperature": 35.0}

    def capture_scope(
        self,
        samples: int = 8192,
        sample_rate: float = 1e6,
        trigger_level: float | None = None,
        voltage_range: float = 10,
    ) -> ScopeCapture:
        self._require_connection()
        step = 0.0002 if voltage_range <= 5 else 0.002
        noise = [step if index % 2 else -step for index in range(samples)]
        frequency, amplitude, offset = self._wave or (0.0, 0.0, 0.0)
        start = 0.0
        if trigger_level is not None:
            if abs(trigger_level - offset) >= amplitude:
                raise TimeoutError("The signal never crosses the trigger level")
            # The trigger point is the middle sample.
            start = math.asin((trigger_level - offset) / amplitude) - math.pi * frequency * samples / sample_rate
        first = tuple(
            offset + amplitude * _shape(self._wave_shape, 2 * math.pi * frequency * index / sample_rate + start) + value
            for index, value in enumerate(noise)
        )
        if self._pair_phase is not None:
            shift = math.radians(self._pair_phase)
            second = tuple(
                amplitude * math.sin(2 * math.pi * frequency * index / sample_rate + shift) + value
                for index, value in enumerate(noise)
            )
        elif self._supply:
            second = tuple(self._supply + value for value in noise)
        else:
            second = first
        return ScopeCapture(sample_rate, (first, second))

    def capture_logic(
        self, samples: int = 4096, sample_rate: float = 1e6, trigger_pin: int | None = None
    ) -> LogicCapture:
        self._require_connection()
        shift = 0.0
        if trigger_pin is not None:
            frequency, _, phase = self._patterns[trigger_pin]
            shift = (1 - phase) / frequency - samples // 2 / sample_rate
        words = tuple(
            sum(
                int(((index / sample_rate + shift) * frequency + phase + 1e-9) % 1 < duty) << pin
                for pin, (frequency, duty, phase) in self._patterns.items()
            )
            for index in range(samples)
        )
        return LogicCapture(sample_rate, words)

    def start_wave(self, frequency: float, amplitude: float, offset: float = 0.0, shape: str = "sine") -> None:
        self._require_connection()
        self._wave = (frequency, amplitude, offset)
        self._wave_shape = shape

    def start_wave_pair(self, frequency: float, amplitude: float, phase_degrees: float) -> None:
        self.start_wave(frequency, amplitude)
        self._pair_phase = phase_degrees

    def start_patterns(self, frequencies: dict[int, float]) -> None:
        self._require_connection()
        self._patterns = {pin: (frequency, 0.5, 0.5) for pin, frequency in frequencies.items()}

    def start_pulses(self, frequency: float, pulses: dict[int, tuple[float, float]]) -> None:
        self._require_connection()
        self._patterns = {pin: (frequency, duty, phase) for pin, (duty, phase) in pulses.items()}

    def device_info(self) -> dict[str, int | str]:
        self._require_connection()
        return {
            "sdk_version": "Mock",
            "scope_channels": 2,
            "wave_channels": 2,
            "digital_inputs": 16,
            "digital_outputs": 16,
            "scope_buffer": 8192,
            "logic_buffer": 4096,
        }

    def drive_pins(self, mask: int, value: int) -> int:
        self._require_connection()
        return mask & value

    def uart_loopback(self, data: bytes, baudrate: int, tx: int, rx: int) -> bytes:
        self._require_connection()
        return bytes(data)

    def spi_loopback(self, data: bytes, frequency: float, select: int, clock: int, mosi: int, miso: int) -> bytes:
        self._require_connection()
        return bytes(data)

    def i2c_scan(self, frequency: float, scl: int, sda: int) -> list[int]:
        self._require_connection()
        return []

    def measure_impedance(self, frequency: float, reference: float) -> Impedance:
        self._require_connection()
        return Impedance(1_000.0, 0.0)

    def start_supply(self, voltage: float) -> None:
        self._require_connection()
        self._supply = voltage

    def stop_outputs(self) -> None:
        self._wave = None
        self._wave_shape = "sine"
        self._pair_phase = None
        self._patterns = {}
        self._supply = 0.0
