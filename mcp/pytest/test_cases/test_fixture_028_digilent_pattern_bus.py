import pytest

from conftest import CTResultRecorder
from fixtures.fixture_028_digilent_pattern_logic import Fixture028, fixture_028
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-012",
    category="timing",
    fixture_id="FIXTURE-028",
    fixture_mode="mock",
    description="Drive an 8-pin pattern on DIO 8 to 15 and check every pin",
    picture="Eight pins. Each one changes half as often as the pin before, from 100 kHz on DIO 8 down to 0.8 kHz on DIO 15. Two lines that are equal: two pins touch each other.",
    outputs="DIO 8 to 15",
)
def test_digilent_pattern_bus(fixture_028: Fixture028, ct_result: CTResultRecorder) -> None:
    expected = {pin: 100_000 / 2 ** (pin - 8) for pin in range(8, 16)}
    fixture_028.digilent.start_patterns(expected)
    capture = fixture_028.digilent.capture_logic(samples=4_096)
    measured = {pin: capture.frequency(pin) for pin in expected}
    ct_result.metrics.update({f"dio{pin}_hz": frequency for pin, frequency in measured.items()})
    with ct_result.sub_test("DIO 8 to 15", logic_waves(capture, "Pattern on DIO 8 to 15", list(expected), samples=1_300)):
        for pin, frequency in expected.items():
            assert measured[pin] == pytest.approx(frequency, rel=0.02), f"DIO {pin}"
