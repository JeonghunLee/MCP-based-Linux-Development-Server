import random
import time

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_017_board_uart import Fixture017, fixture_017

CHUNK = 64  # the test firmware has a small buffer
PATTERNS = {
    "all values": bytes(range(256)),
    "text": b"The quick brown fox jumps over the lazy dog. 0123456789\r\n" * 4,
    "same bits": b"\x00" * 64 + b"\xff" * 64 + b"\x55" * 64 + b"\xaa" * 64,
    "random": random.Random(1).randbytes(512),
}
TICKS = 6


@pytest.mark.ct(
    test_id="CT-UART-002",
    category="communication",
    fixture_id="FIXTURE-017",
    fixture_mode="mock",
    description="Send patterns to the target board through its UART and get the same back",
)
def test_echo(fixture_017: Fixture017, ct_result: CTResultRecorder) -> None:
    uart, wrong, begin = fixture_017.uart, 0, time.monotonic()
    for name, data in PATTERNS.items():
        answer = b""
        for start in range(0, len(data), CHUNK):
            part = data[start : start + CHUNK]
            uart.write(part)
            answer += uart.read(len(part))
        different = [place for place, (sent, got) in enumerate(zip(data, answer)) if sent != got]
        wrong += len(different) + len(data) - len(answer)
        ct_result.metrics.update({"bytes": sum(map(len, PATTERNS.values())), "wrong_bytes": wrong})
        with ct_result.sub_test(f"Pattern {name}"):
            assert len(answer) == len(data), f"{len(answer)} of {len(data)} bytes came back"
            assert not different, f"{len(different)} bytes differ, the first is number {different[0]}"
    if fixture_017.mode == "hil":
        ct_result.metrics["seconds"] = round(time.monotonic() - begin, 2)


@pytest.mark.ct(
    test_id="CT-UART-003",
    category="timing",
    fixture_id="FIXTURE-017",
    fixture_mode="mock",
    description="The target board sends its tick once a second, and none is missing",
)
def test_ticks(fixture_017: Fixture017, ct_result: CTResultRecorder) -> None:
    ticks = fixture_017.uart.ticks(TICKS)
    with ct_result.sub_test("Every tick arrives"):
        assert len(ticks) == TICKS, f"{len(ticks)} of {TICKS} ticks arrived. Is the test firmware of Board-ESP32 on the board?"
    numbers = [number for number, _ in ticks]
    periods = [1000 * (after - before) for (_, before), (_, after) in zip(ticks, ticks[1:])]
    ct_result.metrics.update({"period_ms": round(sum(periods) / len(periods), 1), "jitter_ms": round(max(periods) - min(periods), 1)})
    with ct_result.sub_test("No tick is missing"):
        assert numbers == list(range(numbers[0], numbers[0] + TICKS)), numbers
    with ct_result.sub_test("One second between two ticks"):
        assert abs(sum(periods) / len(periods) - 1000) < 10 and max(periods) - min(periods) < 50, periods
