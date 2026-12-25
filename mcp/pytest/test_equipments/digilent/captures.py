"""Pictures of the Digilent measurements, with all samples for GTKWave."""

from __future__ import annotations

from collections.abc import Sequence

from sub_mcp.equipment.capture_svg import line_chart, logic_chart
from sub_mcp.equipment.capture_vcd import Waves, vcd

from .waveform_math import LogicCapture, ScopeCapture


def scope_waves(capture: ScopeCapture, title: str, channels: Sequence[int] = (0, 1), center: bool = False) -> Waves:
    count = len(capture.channels[0])
    start = count // 2 if center else 0
    times = [(index - start) / capture.sample_rate * 1e3 for index in range(count)]
    series = [(f"Channel {channel + 1}", times, capture.channels[channel]) for channel in channels]
    signals = [(name, values) for name, _, values in series]
    return Waves(line_chart(title, "Time (ms)", "Voltage (V)", series), vcd(signals, capture.sample_rate))


def spectrum_svg(capture: ScopeCapture, title: str, channel: int = 0, stop: int = 6_000) -> str:
    frequencies = list(range(200, stop + 1, 100))
    levels = [capture.level(channel, frequency) for frequency in frequencies]
    return line_chart(title, "Frequency (Hz)", "Level (V)", [(f"Channel {channel + 1}", frequencies, levels)])


def logic_waves(capture: LogicCapture, title: str, pins: Sequence[int], samples: int = 1024) -> Waves:
    signals = [(f"DIO {pin}", [word >> pin & 1 for word in capture.words]) for pin in pins]
    picture = logic_chart(title, [(name, levels[:samples]) for name, levels in signals], capture.sample_rate)
    return Waves(picture, vcd(signals, capture.sample_rate, digital=True))
