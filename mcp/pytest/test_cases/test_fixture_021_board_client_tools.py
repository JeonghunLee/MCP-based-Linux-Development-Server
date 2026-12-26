import re

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_021_board_client_tools import Fixture021, fixture_021
from test_tools import MESSAGES


def number(pattern: str, lines: list[str]) -> float:
    """Return the number after a text in the lines of a tool."""
    found = re.search(pattern + r"\D*?([\d.]+)", "\n".join(lines))
    assert found, f"{pattern!r} is not in {lines}"
    return float(found[1])


def check_good_and_bad(fixture: Fixture021, ct_result: CTResultRecorder, tool: str, mistake: str, found: str) -> None:
    good, bad = fixture.client.run(tool), fixture.client.run(tool, mistake)
    ct_result.metrics.update({"errors_without_mistake": number("ERROR SUMMARY:", good.lines), "errors_with_mistake": number("ERROR SUMMARY:", bad.lines)})
    ct_result.statistics["found"] = bad.lines[0]
    with ct_result.sub_test("The program is right, and every message comes back"):
        assert good.code == 0, good
    with ct_result.sub_test(f"The tool finds the mistake: {mistake}"):
        assert bad.code == 99 and any(found in line for line in bad.lines), bad


@pytest.mark.ct(
    test_id="CT-TOOL-003",
    category="functional",
    fixture_id="FIXTURE-021",
    fixture_mode="mock",
    description="A C program talks to the UART under memcheck: no memory error, and a leak made on purpose is found",
)
def test_memcheck(fixture_021: Fixture021, ct_result: CTResultRecorder) -> None:
    check_good_and_bad(fixture_021, ct_result, "memcheck", "leak", "definitely lost")


@pytest.mark.ct(
    test_id="CT-TOOL-004",
    category="functional",
    fixture_id="FIXTURE-021",
    fixture_mode="mock",
    description="A C program with two threads talks to the UART under helgrind: a race made on purpose is found",
)
def test_helgrind(fixture_021: Fixture021, ct_result: CTResultRecorder) -> None:
    check_good_and_bad(fixture_021, ct_result, "helgrind", "race", "Possible data race")


@pytest.mark.ct(
    test_id="CT-TOOL-005",
    category="functional",
    fixture_id="FIXTURE-021",
    fixture_mode="mock",
    description="A C program crashes on purpose after it has used the UART, and gdb names the function",
)
def test_gdb(fixture_021: Fixture021, ct_result: CTResultRecorder) -> None:
    lines = fixture_021.client.run("gdb", "crash").lines
    ct_result.statistics["crash"] = "; ".join(lines[:3])
    with ct_result.sub_test("gdb tells the signal"):
        assert any("SIGSEGV" in line for line in lines), lines
    with ct_result.sub_test("gdb names the function"):
        assert "crash_client" in next((line for line in lines if line.startswith("#0")), ""), lines


@pytest.mark.ct(
    test_id="CT-TOOL-006",
    category="functional",
    fixture_id="FIXTURE-021",
    fixture_mode="mock",
    description="Count with ltrace the library functions that a C program calls while it talks to the UART",
)
def test_ltrace(fixture_021: Fixture021, ct_result: CTResultRecorder) -> None:
    run = fixture_021.client.run("ltrace")
    calls = {words[-1]: int(words[3]) for line in run.lines if len(words := line.split()) == 5 and words[3].isdigit()}
    ct_result.metrics["write_calls"] = calls.get("write", 0)
    ct_result.statistics["most_time"] = ", ".join(list(calls)[:5])
    with ct_result.sub_test("Every message comes back"):
        assert run.code == 0, run
    with ct_result.sub_test("Each message needs one call of write, or one more if it is repeated"):
        assert MESSAGES <= calls.get("write", 0) <= MESSAGES + 3, run.lines


@pytest.mark.ct(
    test_id="CT-PROFILE-003",
    category="functional",
    fixture_id="FIXTURE-021",
    fixture_mode="mock",
    description="Measure with massif the memory of a C program that talks to the UART: one megabyte more is found",
)
def test_massif(fixture_021: Fixture021, ct_result: CTResultRecorder) -> None:
    good, bad = fixture_021.client.run("massif"), fixture_021.client.run("massif", "heap")
    usual, more = (number("Highest use of the heap:", run.lines) for run in (good, bad))
    ct_result.metrics.update({"heap_bytes": usual, "heap_with_mistake_bytes": more})
    with ct_result.sub_test("Every message comes back"):
        assert good.code == 0, good
    with ct_result.sub_test("The megabyte and its function are found"):
        assert 990_000 < more - usual < 1_010_000 and any("use_memory" in line for line in bad.lines), bad.lines


@pytest.mark.ct(
    test_id="CT-PROFILE-004",
    category="timing",
    fixture_id="FIXTURE-021",
    fixture_mode="mock",
    description="Measure the time and the memory of a C program that talks to the UART",
)
def test_time(fixture_021: Fixture021, ct_result: CTResultRecorder) -> None:
    run = fixture_021.client.run("time")
    minutes, seconds = re.search(r"Elapsed.*?(\d+):([\d.]+)$", "\n".join(run.lines), re.MULTILINE).groups()
    elapsed = 60 * int(minutes) + float(seconds)
    ct_result.metrics.update({"seconds": elapsed, "memory_kbytes": number("Maximum resident set size", run.lines), "waited": number("Voluntary context switches", run.lines)})
    with ct_result.sub_test("Every message comes back"):
        assert run.code == 0, run
    with ct_result.sub_test("20 messages need less than 5 seconds"):
        assert elapsed < 5
