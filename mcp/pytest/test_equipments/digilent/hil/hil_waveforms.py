from __future__ import annotations

import ctypes
import math
import time

from ...settings import instrument, require_outputs
from ..waveform_math import Impedance, LogicCapture, ScopeCapture

_DONE = 2
_SHAPES = {"sine": 1, "square": 2, "triangle": 3}
_IDLE_HIGH_IMPEDANCE = 3
_TRIGGER_ANALOG_IN = 2
_TRIGGER_DIGITAL_IN = 3
_PULSE_COUNTS = 100
_IMPEDANCE_W1_DUT_REFERENCE = 0


def _load_library() -> ctypes.CDLL:
    try:
        return ctypes.CDLL("libdwf.so")
    except OSError as error:
        raise RuntimeError("Install Digilent WaveForms: the WaveForms SDK library was not found") from error


class HILWaveFormsController:
    """Analog Discovery 2 through the WaveForms SDK."""

    def __init__(self) -> None:
        self.device_name = ""
        self.connected = False
        self._handle = ctypes.c_int(0)

    def _call(self, name: str, *arguments: object) -> None:
        if not getattr(self._library, name)(*arguments):
            message = ctypes.create_string_buffer(512)
            self._library.FDwfGetLastErrorMsg(message)
            raise RuntimeError(f"{name}: {message.value.decode(errors='replace').strip() or 'failed'}")

    def connect(self) -> None:
        number = instrument("digilent")[1].digilent
        self._library = _load_library()
        count = ctypes.c_int()
        self._call("FDwfEnum", 0, ctypes.byref(count))
        found = []
        for index in range(count.value):
            serial = ctypes.create_string_buffer(32)
            self._call("FDwfEnumSN", index, serial)
            if number in ("auto", serial.value.decode().removeprefix("SN:")):
                found.append(index)
        if len(found) != 1:
            raise RuntimeError(f"{len(found)} Digilent devices match pytest.test_equipments.digilent.toml, not one")
        name = ctypes.create_string_buffer(32)
        self._call("FDwfEnumDeviceName", found[0], name)
        self.device_name = name.value.decode()
        self._call("FDwfDeviceOpen", found[0], ctypes.byref(self._handle))
        self.connected = True

    def disconnect(self) -> None:
        if not self.connected:
            return
        try:
            self.stop_outputs()
        finally:
            self._library.FDwfDeviceClose(self._handle)
            self.connected = False

    def monitor(self) -> dict[str, float]:
        self._call("FDwfAnalogIOStatus", self._handle)
        count = ctypes.c_int()
        self._call("FDwfAnalogIOChannelCount", self._handle, ctypes.byref(count))
        for channel in range(count.value):
            name, label = ctypes.create_string_buffer(32), ctypes.create_string_buffer(16)
            self._call("FDwfAnalogIOChannelName", self._handle, channel, name, label)
            if name.value != b"USB Monitor":
                continue
            values = []
            for node in range(3):
                value = ctypes.c_double()
                self._call("FDwfAnalogIOChannelNodeStatus", self._handle, channel, node, ctypes.byref(value))
                values.append(value.value)
            return dict(zip(("usb_voltage", "usb_current", "temperature"), values, strict=True))
        raise RuntimeError("The device has no USB monitor")

    def _integer(self, name: str, *arguments: object) -> int:
        value = ctypes.c_int()
        self._call(name, self._handle, *arguments, ctypes.byref(value))
        return value.value

    def device_info(self) -> dict[str, int | str]:
        version = ctypes.create_string_buffer(32)
        self._call("FDwfGetVersion", version)
        smallest = ctypes.c_int()
        return {
            "sdk_version": version.value.decode(),
            "scope_channels": self._integer("FDwfAnalogInChannelCount"),
            "wave_channels": self._integer("FDwfAnalogOutCount"),
            "digital_inputs": self._integer("FDwfDigitalInBitsInfo"),
            "digital_outputs": self._integer("FDwfDigitalOutCount"),
            "scope_buffer": self._integer("FDwfAnalogInBufferSizeInfo", ctypes.byref(smallest)),
            "logic_buffer": self._integer("FDwfDigitalInBufferSizeInfo"),
        }

    def drive_pins(self, mask: int, value: int) -> int:
        """Drive the pins in the mask and return the level of all 16 pins."""
        if mask:
            require_outputs("digilent", f"Static I/O mask 0x{mask:04X}")
        self._call("FDwfDigitalIOOutputEnableSet", self._handle, ctypes.c_uint(mask))
        self._call("FDwfDigitalIOOutputSet", self._handle, ctypes.c_uint(value))
        self._call("FDwfDigitalIOConfigure", self._handle)
        time.sleep(0.005)
        self._call("FDwfDigitalIOStatus", self._handle)
        levels = ctypes.c_uint()
        self._call("FDwfDigitalIOInputStatus", self._handle, ctypes.byref(levels))
        return levels.value

    def _wait(self, status_function: str) -> None:
        state = ctypes.c_ubyte()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self._call(status_function, self._handle, 1, ctypes.byref(state))
            if state.value == _DONE:
                return
            time.sleep(0.005)
        raise TimeoutError(f"{status_function}: the acquisition did not finish")

    def capture_scope(
        self,
        samples: int = 8192,
        sample_rate: float = 1e6,
        trigger_level: float | None = None,
        voltage_range: float = 10,
    ) -> ScopeCapture:
        """Capture both channels. A trigger level puts a rising channel 1 edge on the middle sample."""
        self._call("FDwfAnalogInReset", self._handle)
        self._call("FDwfAnalogInFrequencySet", self._handle, ctypes.c_double(sample_rate))
        self._call("FDwfAnalogInBufferSizeSet", self._handle, samples)
        for channel in (0, 1):
            self._call("FDwfAnalogInChannelEnableSet", self._handle, channel, 1)
            self._call("FDwfAnalogInChannelRangeSet", self._handle, channel, ctypes.c_double(voltage_range))
        if trigger_level is not None:
            self._call("FDwfAnalogInTriggerAutoTimeoutSet", self._handle, ctypes.c_double(0))
            self._call("FDwfAnalogInTriggerSourceSet", self._handle, ctypes.c_ubyte(_TRIGGER_ANALOG_IN))
            self._call("FDwfAnalogInTriggerTypeSet", self._handle, 0)
            self._call("FDwfAnalogInTriggerChannelSet", self._handle, 0)
            self._call("FDwfAnalogInTriggerLevelSet", self._handle, ctypes.c_double(trigger_level))
            self._call("FDwfAnalogInTriggerConditionSet", self._handle, 0)
            self._call("FDwfAnalogInTriggerPositionSet", self._handle, ctypes.c_double(0))
        time.sleep(0.5)  # The input offset needs time to settle after a range change.
        self._call("FDwfAnalogInConfigure", self._handle, 1, 1)
        self._wait("FDwfAnalogInStatus")
        channels = []
        for channel in (0, 1):
            buffer = (ctypes.c_double * samples)()
            self._call("FDwfAnalogInStatusData", self._handle, channel, buffer, samples)
            channels.append(tuple(buffer))
        actual_rate = ctypes.c_double()
        self._call("FDwfAnalogInFrequencyGet", self._handle, ctypes.byref(actual_rate))
        return ScopeCapture(actual_rate.value, tuple(channels))

    def capture_logic(
        self, samples: int = 4096, sample_rate: float = 1e6, trigger_pin: int | None = None
    ) -> LogicCapture:
        """Capture all pins. A trigger pin puts its rising edge on the middle sample."""
        clock = ctypes.c_double()
        self._call("FDwfDigitalInReset", self._handle)
        self._call("FDwfDigitalInInternalClockInfo", self._handle, ctypes.byref(clock))
        divider = max(1, round(clock.value / sample_rate))
        self._call("FDwfDigitalInDividerSet", self._handle, divider)
        self._call("FDwfDigitalInSampleFormatSet", self._handle, 16)
        self._call("FDwfDigitalInBufferSizeSet", self._handle, samples)
        if trigger_pin is None:
            self._call("FDwfDigitalInTriggerPositionSet", self._handle, samples)
        else:
            self._call("FDwfDigitalInTriggerSourceSet", self._handle, ctypes.c_ubyte(_TRIGGER_DIGITAL_IN))
            self._call("FDwfDigitalInTriggerSet", self._handle, 0, 0, 1 << trigger_pin, 0)
            self._call("FDwfDigitalInTriggerPositionSet", self._handle, samples // 2)
            self._call("FDwfDigitalInTriggerPrefillSet", self._handle, samples // 2)
        self._call("FDwfDigitalInConfigure", self._handle, 1, 1)
        self._wait("FDwfDigitalInStatus")
        buffer = (ctypes.c_uint16 * samples)()
        self._call("FDwfDigitalInStatusData", self._handle, buffer, ctypes.sizeof(buffer))
        return LogicCapture(clock.value / divider, tuple(buffer))

    def _prepare_wave(self, channel: int, frequency: float, amplitude: float, offset: float, shape: str) -> None:
        self._call("FDwfAnalogOutNodeEnableSet", self._handle, channel, 0, 1)
        self._call("FDwfAnalogOutNodeFunctionSet", self._handle, channel, 0, ctypes.c_ubyte(_SHAPES[shape]))
        for name, value in (("Frequency", frequency), ("Amplitude", amplitude), ("Offset", offset)):
            self._call(f"FDwfAnalogOutNode{name}Set", self._handle, channel, 0, ctypes.c_double(value))

    def start_wave(self, frequency: float, amplitude: float, offset: float = 0.0, shape: str = "sine") -> None:
        require_outputs("digilent", "Waveform generator W1")
        self._prepare_wave(0, frequency, amplitude, offset, shape)
        self._call("FDwfAnalogOutConfigure", self._handle, 0, 1)

    def start_wave_pair(self, frequency: float, amplitude: float, phase_degrees: float) -> None:
        """Start W1 and W2 together. W2 leads W1 by the given phase."""
        require_outputs("digilent", "Waveform generators W1 and W2")
        for channel in (0, 1):
            self._prepare_wave(channel, frequency, amplitude, 0.0, "sine")
        self._call("FDwfAnalogOutMasterSet", self._handle, 1, 0)
        self._call("FDwfAnalogOutNodePhaseSet", self._handle, 1, 0, ctypes.c_double(phase_degrees))
        self._call("FDwfAnalogOutConfigure", self._handle, 0, 1)

    def start_patterns(self, frequencies: dict[int, float]) -> None:
        require_outputs("digilent", f"Pattern generator DIO {', '.join(map(str, frequencies))}")
        clock = ctypes.c_double()
        self._call("FDwfDigitalOutInternalClockInfo", self._handle, ctypes.byref(clock))
        half = 50
        for pin, frequency in frequencies.items():
            self._call("FDwfDigitalOutEnableSet", self._handle, pin, 1)
            self._call("FDwfDigitalOutDividerSet", self._handle, pin, round(clock.value / frequency / half / 2))
            self._call("FDwfDigitalOutCounterSet", self._handle, pin, half, half)
        self._call("FDwfDigitalOutConfigure", self._handle, 1)

    def start_pulses(self, frequency: float, pulses: dict[int, tuple[float, float]]) -> None:
        """Start pins with a duty and a phase, both as a part of one period."""
        require_outputs("digilent", f"Pattern generator DIO {', '.join(map(str, pulses))}")
        clock = ctypes.c_double()
        self._call("FDwfDigitalOutInternalClockInfo", self._handle, ctypes.byref(clock))
        for pin, (duty, phase) in pulses.items():
            high = round(duty * _PULSE_COUNTS)
            position = round(phase * _PULSE_COUNTS) % _PULSE_COUNTS
            starts_high = position < high
            remaining = (high if starts_high else _PULSE_COUNTS) - position
            self._call("FDwfDigitalOutEnableSet", self._handle, pin, 1)
            self._call("FDwfDigitalOutDividerSet", self._handle, pin, round(clock.value / frequency / _PULSE_COUNTS))
            self._call("FDwfDigitalOutCounterSet", self._handle, pin, _PULSE_COUNTS - high, high)
            self._call("FDwfDigitalOutCounterInitSet", self._handle, pin, int(starts_high), remaining)
        self._call("FDwfDigitalOutConfigure", self._handle, 1)

    def uart_loopback(self, data: bytes, baudrate: int, tx: int, rx: int) -> bytes:
        require_outputs("digilent", f"UART TX on DIO {tx}")
        count, parity = ctypes.c_int(), ctypes.c_int()
        buffer = ctypes.create_string_buffer(256)
        self._call("FDwfDigitalUartReset", self._handle)
        self._call("FDwfDigitalUartRateSet", self._handle, ctypes.c_double(baudrate))
        self._call("FDwfDigitalUartBitsSet", self._handle, 8)
        self._call("FDwfDigitalUartParitySet", self._handle, 0)
        self._call("FDwfDigitalUartStopSet", self._handle, ctypes.c_double(1))
        self._call("FDwfDigitalUartTxSet", self._handle, tx)
        self._call("FDwfDigitalUartRxSet", self._handle, rx)
        # Empty transfers set the idle level and start the receiver.
        self._call("FDwfDigitalUartTx", self._handle, None, 0)
        self._call("FDwfDigitalUartRx", self._handle, None, 0, ctypes.byref(count), ctypes.byref(parity))
        time.sleep(0.05)
        self._call("FDwfDigitalUartTx", self._handle, data, len(data))
        received = bytearray()
        deadline = time.monotonic() + 1 + 20 * len(data) / baudrate
        while len(received) < len(data) and time.monotonic() < deadline:
            self._call(
                "FDwfDigitalUartRx", self._handle, buffer, len(buffer) - 1, ctypes.byref(count), ctypes.byref(parity)
            )
            if parity.value:
                raise RuntimeError(f"UART receive error {parity.value}")
            received += buffer.raw[: count.value]
        return bytes(received)

    def spi_loopback(self, data: bytes, frequency: float, select: int, clock: int, mosi: int, miso: int) -> bytes:
        require_outputs("digilent", f"SPI on DIO {select}, {clock}, {mosi}")
        self._call("FDwfDigitalSpiReset", self._handle)
        self._call("FDwfDigitalSpiFrequencySet", self._handle, ctypes.c_double(frequency))
        self._call("FDwfDigitalSpiClockSet", self._handle, clock)
        for line, pin in ((0, mosi), (1, miso)):
            self._call("FDwfDigitalSpiDataSet", self._handle, line, pin)
            self._call("FDwfDigitalSpiIdleSet", self._handle, line, _IDLE_HIGH_IMPEDANCE)
        self._call("FDwfDigitalSpiModeSet", self._handle, 0)
        self._call("FDwfDigitalSpiOrderSet", self._handle, 1)
        self._call("FDwfDigitalSpiSelectSet", self._handle, select, 1)
        sent = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        received = (ctypes.c_ubyte * len(data))()
        self._call("FDwfDigitalSpiWriteRead", self._handle, 1, 8, sent, len(data), received, len(data))
        return bytes(received)

    def i2c_scan(self, frequency: float, scl: int, sda: int) -> list[int]:
        """Return the 7-bit addresses that answer. The bus needs pull-up resistors."""
        require_outputs("digilent", f"I2C on DIO {scl}, {sda}")
        self._call("FDwfDigitalI2cReset", self._handle)
        self._call("FDwfDigitalI2cRateSet", self._handle, ctypes.c_double(frequency))
        self._call("FDwfDigitalI2cSclSet", self._handle, scl)
        self._call("FDwfDigitalI2cSdaSet", self._handle, sda)
        free = ctypes.c_int()
        self._call("FDwfDigitalI2cClear", self._handle, ctypes.byref(free))
        if not free.value:
            raise RuntimeError("The I2C bus is not idle: check the pull-up resistors on SCL and SDA")
        found = []
        for address in range(0x08, 0x78):
            refused = ctypes.c_int()
            self._call("FDwfDigitalI2cWrite", self._handle, address << 1, None, 0, ctypes.byref(refused))
            if refused.value == 0:
                found.append(address)
        return found

    def measure_impedance(self, frequency: float, reference: float) -> Impedance:
        require_outputs("digilent", "Impedance analyzer W1")
        self._call("FDwfAnalogImpedanceReset", self._handle)
        self._call("FDwfAnalogImpedanceModeSet", self._handle, _IMPEDANCE_W1_DUT_REFERENCE)
        self._call("FDwfAnalogImpedanceReferenceSet", self._handle, ctypes.c_double(reference))
        self._call("FDwfAnalogImpedanceFrequencySet", self._handle, ctypes.c_double(frequency))
        self._call("FDwfAnalogImpedanceAmplitudeSet", self._handle, ctypes.c_double(1))
        self._call("FDwfAnalogImpedanceConfigure", self._handle, 1)
        try:
            time.sleep(1)
            state = ctypes.c_ubyte()
            deadline = time.monotonic() + 5
            while state.value != _DONE:
                if time.monotonic() > deadline:
                    raise TimeoutError("The impedance measurement did not finish")
                self._call("FDwfAnalogImpedanceStatus", self._handle, ctypes.byref(state))
            values = []
            for measure in (0, 1):  # Magnitude in ohms, phase in radians.
                value = ctypes.c_double()
                self._call("FDwfAnalogImpedanceStatusMeasure", self._handle, measure, ctypes.byref(value))
                values.append(value.value)
        finally:
            self._call("FDwfAnalogImpedanceConfigure", self._handle, 0)
        return Impedance(values[0], math.degrees(values[1]))

    def start_supply(self, voltage: float) -> None:
        channel, name = (0, "V+") if voltage > 0 else (1, "V-")
        require_outputs("digilent", f"Power supply {name}")
        if not 0.5 <= abs(voltage) <= 5.0:
            raise ValueError(f"{name} must be between 0.5 V and 5 V in magnitude")
        self._call("FDwfAnalogIOChannelNodeSet", self._handle, channel, 1, ctypes.c_double(voltage))
        self._call("FDwfAnalogIOChannelNodeSet", self._handle, channel, 0, ctypes.c_double(1))
        self._call("FDwfAnalogIOEnableSet", self._handle, 1)

    def stop_outputs(self) -> None:
        for name in ("FDwfAnalogIOReset", "FDwfDigitalOutReset", "FDwfDigitalIOReset"):
            self._call(name, self._handle)
        self._call("FDwfAnalogOutReset", self._handle, -1)
