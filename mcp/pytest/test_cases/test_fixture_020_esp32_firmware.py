import re

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_020_esp32_firmware import Fixture020, fixture_020

PANIC, INTERRUPT_WATCHDOG = 4, 5  # esp_reset_reason_t


def values(output: bytes, name: str) -> dict[str, int]:
    """Return the numbers of a line such as "memory free=1 lowest=1"."""
    line = re.findall(rb"^" + name.encode() + rb" (.+?)\r?$", output, re.MULTILINE)[-1].decode()
    return {key: int(number) for key, number in (word.split("=") for word in line.split())}


@pytest.mark.ct(
    test_id="CT-ESP32-001",
    category="functional",
    fixture_id="FIXTURE-020",
    fixture_mode="mock",
    description="Measure the free memory of the ESP32, and whether a test uses it up",
)
def test_memory(fixture_020: Fixture020, ct_result: CTResultRecorder) -> None:
    first, *_, last = [values(fixture_020.uart.test("memory", b"memory free=", 3), "memory") for _ in range(10)]
    ct_result.metrics.update({f"{name}_bytes": value for name, value in last.items()} | {"lost_bytes": first["free"] - last["free"]})
    with ct_result.sub_test("Enough memory is free"):
        assert last["lowest"] > 50_000 and last["stack"] > 500, last
    with ct_result.sub_test("Nothing is lost"):
        assert first["free"] - last["free"] <= 0, (first, last)


@pytest.mark.ct(
    test_id="CT-ESP32-002",
    category="communication",
    fixture_id="FIXTURE-020",
    fixture_mode="mock",
    description="The radio of the ESP32 receives Wi-Fi networks, without joining one or showing its name",
)
def test_wifi(fixture_020: Fixture020, ct_result: CTResultRecorder) -> None:
    found = values(fixture_020.uart.test("wifi", b"wifi error=", 20), "wifi")
    ct_result.metrics.update({"networks": found["networks"], "strongest_dbm": found["strongest"]})
    with ct_result.sub_test("The radio starts"):
        assert found["error"] == 0, f"esp_err_t {found['error']:#x}"
    with ct_result.sub_test("At least one network is received"):
        assert found["networks"] > 0


@pytest.mark.ct(
    test_id="CT-ESP32-003",
    category="functional",
    fixture_id="FIXTURE-020",
    fixture_mode="mock",
    description="Crash the firmware on purpose: the report names the function, and the board starts again",
    outputs="the reset line, and crashes the firmware",
)
def test_crash(fixture_020: Fixture020, ct_result: CTResultRecorder) -> None:
    check_restart(fixture_020, ct_result, "crash", b"StoreProhibited", PANIC)


@pytest.mark.ct(
    test_id="CT-ESP32-004",
    category="functional",
    fixture_id="FIXTURE-020",
    fixture_mode="mock",
    description="Let the firmware hang on purpose: the watchdog finds the function and restarts the board",
    outputs="the reset line, and stops the firmware",
)
def test_hang(fixture_020: Fixture020, ct_result: CTResultRecorder) -> None:
    check_restart(fixture_020, ct_result, "hang", b"Interrupt wdt timeout", INTERRUPT_WATCHDOG)


@pytest.mark.ct(
    test_id="CT-ESP32-005",
    category="timing",
    fixture_id="FIXTURE-020",
    fixture_mode="mock",
    description="FreeRTOS measures the time of each task: the task work needs a quarter of one processor",
)
def test_tasks(fixture_020: Fixture020, ct_result: CTResultRecorder) -> None:
    shares = values(fixture_020.uart.test("tasks", b"tasks count=", 5), "tasks")
    ct_result.metrics.update({f"{name}_percent": share / 10 for name, share in shares.items() if name != "count"})
    with ct_result.sub_test("The task work needs a quarter"):
        assert 230 <= shares["work"] <= 270, shares
    with ct_result.sub_test("Both processors have time left"):
        assert shares["IDLE0"] > 500 and shares["IDLE1"] > 500, shares


@pytest.mark.ct(
    test_id="CT-ESP32-006",
    category="communication",
    fixture_id="FIXTURE-020",
    fixture_mode="mock",
    description="Send a command letter by letter with pauses, as from a computer that is very busy: the ESP32 must still run it",
)
def test_slow_command(fixture_020: Fixture020, ct_result: CTResultRecorder) -> None:
    for pause in (0.005, 0.03, 0.1):
        found = values(fixture_020.uart.test("memory", b"memory free=", 3, pause=pause), "memory")
        with ct_result.sub_test(f"{pause * 1000:g} ms between two letters"):
            assert found["free"] > 0


def check_restart(fixture: Fixture020, ct_result: CTResultRecorder, name: str, cause: bytes, reason: int) -> None:
    output = fixture.uart.test(name, b"tick 1\r", 15)
    functions = fixture.backtrace.functions(output)
    ct_result.statistics["functions"] = " < ".join(functions[:5])
    ct_result.metrics["reset_reason"] = values(output, "reset")["reason"]
    with ct_result.sub_test("The report tells the cause"):
        assert cause in output, output[-1500:]
    with ct_result.sub_test("The report names the function"):
        assert f"{name}_here" in functions, functions
    with ct_result.sub_test("The board tells why it has started again"):
        assert ct_result.metrics["reset_reason"] == reason
