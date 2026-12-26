import pytest

from conftest import CTResultRecorder
from fixtures.fixture_027_digilent_wave_scope import Fixture027, fixture_027
from sub_mcp.equipment.capture_svg import line_chart


@pytest.mark.ct(
    test_id="CT-DIGILENT-015",
    category="functional",
    fixture_id="FIXTURE-027",
    fixture_mode="mock",
    description="Sweep W1 from 100 Hz to 100 kHz and check a flat response with the network analyzer",
    picture="The level at each frequency from 100 Hz to 100 kHz. Both lines should be flat and equal. A line that falls to the right means that something weakens high frequencies.",
    outputs="W1",
    wiring="W1 to 1+ and 2+, GND to 1- and 2-",
)
def test_digilent_network(fixture_027: Fixture027, ct_result: CTResultRecorder) -> None:
    frequencies = (100, 1_000, 10_000, 100_000)
    ct_result.statistics.update({"wiring": "W1 to 1+ and 2+, GND to 1- and 2-"})
    levels = []
    for frequency in frequencies:
        fixture_027.digilent.start_wave(frequency=frequency, amplitude=1.0)
        capture = fixture_027.digilent.capture_scope(samples=8_000, sample_rate=frequency * 500)
        levels.append([capture.level(channel, frequency) for channel in (0, 1)])
        ct_result.metrics[f"level_{frequency}hz_v"] = levels[-1][0]
    series = [(f"Channel {channel + 1}", frequencies, [level[channel] for level in levels]) for channel in (0, 1)]
    svg = line_chart("Frequency response", "Frequency (Hz)", "Level (V)", series, log_x=True)
    with ct_result.sub_test("Input level", svg):
        assert [level[0] for level in levels] == pytest.approx([1.0] * len(levels), rel=0.1)
    with ct_result.sub_test("Flat gain"):
        for frequency, (first, second) in zip(frequencies, levels, strict=True):
            ct_result.metrics[f"gain_{frequency}hz"] = second / first
            assert second / first == pytest.approx(1.0, abs=0.05), f"{frequency} Hz"
