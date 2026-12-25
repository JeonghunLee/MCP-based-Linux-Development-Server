"""SVG captures of the Digilent measurements."""

from __future__ import annotations

from collections.abc import Sequence

from sub_mcp.equipment.capture_svg import line_chart, logic_chart

from .waveform_math import LogicCapture, ScopeCapture


def scope_svg(capture: ScopeCapture, title: str, channels: Sequence[int] = (0, 1), center: bool = False) -> str:
    count = len(capture.channels[0])
    start = count // 2 if center else 0
    times = [(index - start) / capture.sample_rate * 1e3 for index in range(count)]
    series = [(f"Channel {channel + 1}", times, capture.channels[channel]) for channel in channels]
    return line_chart(title, "Time (ms)", "Voltage (V)", series)


def spectrum_svg(capture: ScopeCapture, title: str, channel: int = 0, stop: int = 6_000) -> str:
    frequencies = list(range(200, stop + 1, 100))
    levels = [capture.level(channel, frequency) for frequency in frequencies]
    return line_chart(title, "Frequency (Hz)", "Level (V)", [(f"Channel {channel + 1}", frequencies, levels)])


def logic_svg(capture: LogicCapture, title: str, pins: Sequence[int], samples: int = 1024) -> str:
    words = capture.words[:samples]
    return logic_chart(title, [(f"DIO {pin}", [word >> pin & 1 for word in words]) for pin in pins], capture.sample_rate)
