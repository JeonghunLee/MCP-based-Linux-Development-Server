import random
import time

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_016_jtag_processor import Fixture016, fixture_016

TIMES = 5
WORDS = 256


@pytest.mark.ct(
    test_id="CT-JTAG-002",
    category="debug",
    fixture_id="FIXTURE-016",
    fixture_mode="mock",
    description="Stop the processor of the target board and let it continue, 5 times",
    outputs="the JTAG channel, and stops the processor",
)
def test_halt_and_resume(fixture_016: Fixture016, ct_result: CTResultRecorder) -> None:
    processor, places, seconds = fixture_016.processor, [], []
    for number in range(1, TIMES + 1):
        begin = time.monotonic()
        processor.halt()
        seconds.append(time.monotonic() - begin)
        with ct_result.sub_test(f"Stop {number}"):
            assert processor.state() == "halted"
        places.append(processor.program_counter())
        processor.resume()
        with ct_result.sub_test(f"Continue {number}"):
            assert processor.state() == "running"
    ct_result.metrics.update({"stops": len(places), "slowest_stop_ms": round(1000 * max(seconds), 1)})
    with ct_result.sub_test("The processor stops in its code"):
        assert all(0x40000000 <= place < 0x40400000 for place in places), [hex(place) for place in places]


@pytest.mark.ct(
    test_id="CT-JTAG-003",
    category="debug",
    fixture_id="FIXTURE-016",
    fixture_mode="mock",
    description="Restart the target board and stop it at its first instruction, 5 times",
    outputs="the JTAG channel, and restarts the board",
)
def test_reset(fixture_016: Fixture016, ct_result: CTResultRecorder) -> None:
    processor, places = fixture_016.processor, []
    for _ in range(TIMES):
        processor.reset_and_halt()
        places.append(processor.program_counter())
        processor.resume()
    ct_result.metrics.update({"resets": len(places), "wrong_start": sum(place != processor.reset_address for place in places)})
    with ct_result.sub_test("Every start is at the first instruction"):
        assert set(places) == {processor.reset_address}, [hex(place) for place in places]
    with ct_result.sub_test("The board runs again"):
        assert processor.state() == "running"


@pytest.mark.ct(
    test_id="CT-JTAG-004",
    category="debug",
    fixture_id="FIXTURE-016",
    fixture_mode="mock",
    description="Write patterns to free RAM of the target board and read them back",
    outputs="the JTAG channel, and writes free RAM",
)
def test_ram(fixture_016: Fixture016, ct_result: CTResultRecorder) -> None:
    processor, wrong, seconds = fixture_016.processor, 0, 0.0
    patterns = {
        "zeros": [0] * WORDS,
        "ones": [0xFFFFFFFF] * WORDS,
        "single bits": [1 << number % 32 for number in range(WORDS)],
        "random": [random.Random(1).getrandbits(32) for _ in range(WORDS)],
    }
    processor.halt()
    before = processor.read_words(processor.free_ram, WORDS)
    try:
        for name, words in patterns.items():
            begin = time.monotonic()
            processor.write_words(processor.free_ram, words)
            answer = processor.read_words(processor.free_ram, WORDS)
            seconds += time.monotonic() - begin
            different = [number for number, (sent, got) in enumerate(zip(words, answer, strict=True)) if sent != got]
            wrong += len(different)
            with ct_result.sub_test(f"Pattern {name}"):
                assert not different, f"{len(different)} words differ, the first at {processor.free_ram + 4 * different[0]:#x}"
    finally:
        processor.write_words(processor.free_ram, before)
        processor.resume()
    ct_result.metrics.update({"words": WORDS * len(patterns), "wrong_words": wrong})
    if fixture_016.mode == "hil":
        ct_result.metrics["kbyte_per_s"] = round(2 * 4 * WORDS * len(patterns) / 1000 / seconds, 1)
