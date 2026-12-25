"""Results of the single tests of a job: how often each one failed, and between which limits its values were.

They come from the folder "test" of each run: <TEST ID>.json of mcp/pytest, and JUnit files (*.xml), which pytest
--junitxml, CTest, GoogleTest, and most other test programs can write.
"""

import json
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from main_mcp.config import TEST_ID

MOST_TESTS = 1000
MOST_VALUES = 30  # of one test
XML_BYTES = 20_000_000
STATUS = {"PASS": "passed", "FAIL": "failed", "SKIP": "skipped"}


@dataclass
class OneTest:
    """The result of a test in one run."""

    name: str
    status: str  # "passed", "failed", or "skipped"
    seconds: float = 0
    mode: str = ""  # "mock" or "hil"
    values: dict[str, float] = field(default_factory=dict)
    captures: list[tuple[str, Path]] = field(default_factory=list)  # name of the sub test, and its picture


@dataclass
class TestStatistics:
    """The results of a test in all runs."""

    __test__ = False  # pytest must not collect it

    mode: str = ""
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    seconds: float = 0  # of the last run
    values: dict[str, list[float]] = field(default_factory=dict)  # [smallest, largest, last]

    def add(self, test: OneTest) -> None:
        self.mode, self.seconds = test.mode, test.seconds
        setattr(self, test.status, getattr(self, test.status) + 1)
        for name, value in test.values.items():
            low, high, _ = self.values.get(name, (value, value, value))
            self.values[name] = [min(low, value), max(high, value), value]


def _is_number(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _seconds(value: object) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0
    return round(number, 3) if math.isfinite(number) else 0


def _read_json(path: Path) -> OneTest:
    data = json.loads(path.read_text(encoding="utf-8"))
    values = {str(name): value for name, value in (data["metrics"] | data["statistics"]).items() if _is_number(value)}
    captures = [
        (str(entry["name"]), path.with_name(Path(entry["capture"]).name)) for entry in data["sub_tests"] if entry.get("capture")
    ]
    return OneTest(
        str(data["test_id"]), STATUS[data["status"]], _seconds(data["seconds"]), str(data["mode"]),
        dict(list(values.items())[:MOST_VALUES]), captures,
    )  # fmt: skip


def _read_junit(path: Path) -> list[OneTest]:
    if path.stat().st_size > XML_BYTES:
        return []
    tests = []
    for case in ET.parse(path).getroot().iter("testcase"):
        name = ".".join(filter(None, (case.get("classname"), case.get("name"))))
        kinds = {child.tag for child in case}
        status = "failed" if kinds & {"failure", "error"} else "skipped" if "skipped" in kinds else "passed"
        tests.append(OneTest(re.sub(r"\s+", " ", name)[:200], status, _seconds(case.get("time"))))
    return tests


def read_tests(run: Path) -> list[OneTest]:
    """Return the results of the tests of one run. A damaged file is left out: the step itself has the result of the run."""
    tests: list[OneTest] = []
    for path in sorted((run / "test").glob("*")):
        try:
            if path.suffix == ".json":
                tests.append(_read_json(path))
            elif path.suffix == ".xml":
                tests += _read_junit(path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ET.ParseError):
            continue
    return tests[:MOST_TESTS]


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("<", "&lt;").replace("`", "'")


def _values(values: dict[str, list[float]]) -> str:
    """Return for example "error = 0.01, jitter = 0.02 to 0.03": one number if it was the same in all runs."""
    return ", ".join(
        f"{_cell(name)} = " + (f"{low:g}" if f"{low:g}" == f"{high:g}" else f"{low:g} to {high:g}")
        for name, (low, high, _) in values.items()
    )


def test_table(tests: dict[str, dict]) -> list[str]:
    """Return the section "Tests" of a report as lines of Markdown, the failed tests first. It has only names and numbers."""
    if not tests:
        return []
    failed = sum(bool(test["failed"]) for test in tests.values())
    lines = ["", "## Tests", "", f"{len(tests)} tests, " + (f"**{failed} of them failed**." if failed else "none failed.")]
    lines += ["", "| Test | Mode | Passed | Failed | Skipped | Seconds | Values |", "|---|---|---|---|---|---|---|"]
    for name, test in sorted(tests.items(), key=lambda item: (not item[1]["failed"], item[0])):
        bad = f"**{test['failed']}**" if test["failed"] else "0"
        lines.append(
            f"| {_cell(name)} | {test['mode'] or '-'} | {test['passed']} | {bad} | {test['skipped']} "
            f"| {test['seconds']:g} | {_values(test['values'])} |"
        )
    return lines


def summary_table(tests: dict[str, dict], page: str | None) -> list[str]:
    """Return one row for each test, the failed ones first. Each ID links to its part of the result page, "" is this page."""
    lines = ["| Test ID | Description | Result | Passed runs | Time (s) |", "|---|---|---|---|---:|"]
    for name, test in sorted(tests.items(), key=lambda item: (not item[1]["failed"], item[0])):
        result = "**FAIL**" if test["failed"] else "**PASS**" if test["passed"] else "SKIP"
        shown = f"[{_cell(name)}]({page}#{name.lower()})" if page is not None and TEST_ID.fullmatch(name) else _cell(name)
        runs = test["passed"] + test["failed"] + test["skipped"]
        lines.append(f"| {shown} | {_cell(test.get('description', ''))} | {result} | {test['passed']} of {runs} | {test['seconds']:g} |")
    return lines


test_table.__test__ = False
