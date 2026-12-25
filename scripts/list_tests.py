"""Write the supported tests into the form "Test Request" and into the documentation.

    python scripts/list_tests.py          # after a change in mcp/pytest/ or of the pipelines
    python scripts/list_tests.py --check  # only tell whether something is missing
"""

import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "test_request.yml"
PAGE = ROOT / "docs" / "tests" / "supported-tests.md"
GROUPS = {
    "FTDI": "FT2232H adapter, such as an ESP-Prog: the chip, SPI, I2C, JTAG, GPIO, and UART",
    "DIGILENT": "Analog Discovery 2: oscilloscope, logic analyzer, generators, and supplies",
    "BENCH": "Bench of a board: power supply, start time, digital and analog signals with a Saleae, and multimeters",
    "THERMAL": "Thermal camera on the target board: parts, hot spots, rise, and final temperature",
}


def read_tests(root: Path = ROOT) -> list[dict]:
    """Return the ct markers of the tests, and whether their fixture has a hil mode, without running anything."""
    folder, tests = root / "mcp" / "pytest", []
    modes = {}
    for path in folder.glob("fixtures/fixture_*.py"):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and node.targets[0].id == "FIXTURE_META":
                meta = ast.literal_eval(node.value)
                modes[meta["fixture_id"]] = meta["modes"]["hil"]["enabled"]
    for path in folder.glob("test_cases/test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "ct":
                values = {word.arg: ast.literal_eval(word.value) for word in node.keywords}
                tests.append(values | {"hil": modes[values["fixture_id"]]})
    return sorted(tests, key=lambda test: test["test_id"])


def group_of(test: dict) -> str:
    return test["test_id"].split("-")[1]


def hil_text(test: dict) -> str:
    if not test["hil"]:
        return "Not yet"
    if "wiring" in test:
        return f"Needs wires: {test['wiring']}"
    return f"Drives {test['outputs']}" if "outputs" in test else "**Yes**"


def form_table(tests: list[dict]) -> list[str]:
    lines = ["| Test ID | What it checks | mock | hil |", "| --- | --- | --- | --- |"]
    for name, what in GROUPS.items():
        count = sum(group_of(test) == name for test in tests)
        hil = any(group_of(test) == name and test["hil"] for test in tests)
        lines.append(f"| CT-{name}-* | {count} tests. {what} | **Yes** | {'**Yes**' if hil else 'Not yet'} |")
    others = [test for test in tests if group_of(test) not in GROUPS]
    return lines + [f"| {test['test_id']} | {test['description']} | **Yes** | {hil_text(test)} |" for test in others]


def page_tables(tests: list[dict]) -> list[str]:
    lines = []
    for name in [*GROUPS, ""]:
        some = [test for test in tests if (group_of(test) == name if name else group_of(test) not in GROUPS)]
        title = f"CT-{name}-*" if name else "Interfaces and fixtures"
        lines += ["", f"### {title}", "", f"{GROUPS[name]}." if name else "Combinations of interfaces and instruments."]
        lines += ["", "| Test ID | What it checks | Fixture | mock | hil |", "|---|---|---|---|---|"]
        lines += [
            f"| `{test['test_id']}` | {test['description']} | `{test['fixture_id']}` | **Yes** | {hil_text(test)} |" for test in some
        ]
    return [*lines, ""]


def replace_options(form: str, name: str, options: list[str]) -> str:
    pattern = rf"(^    id: {name}\n.*?^      options:\n)(?:^        - [^\n]+\n)+"
    lines = "".join(f"        - {option}\n" for option in options)
    text, count = re.subn(pattern, lambda match: match[1] + lines, form, count=1, flags=re.MULTILINE | re.DOTALL)
    assert count == 1, f"The form has no list {name}"
    return text


def updated(root: Path = ROOT) -> dict[Path, str]:
    """Return the text that the files should have."""
    tests = read_tests(root)
    pipelines = sorted({path.parent.name for path in (root / "mcp" / "pipeline_runner").glob("*/*.toml")})
    form = FORM.read_text(encoding="utf-8")
    form = replace_options(form, "pipeline", pipelines)
    settings = tomllib.loads((root / "mcp" / "pipeline_runner" / "ct" / "ct.toml").read_text(encoding="utf-8"))
    names = [f"CT-{name}-*" for name in GROUPS] + [test["test_id"] for test in tests]
    form = replace_options(form, "test_id", ["All tests of the pipeline", *settings["test_groups"], *names])
    table = "".join(f"        {line}\n" for line in form_table(tests))
    form = re.sub(r"^        \| Test ID \|.*?(?=^\s*$)", lambda _: table, form, count=1, flags=re.MULTILINE | re.DOTALL)
    page = PAGE.read_text(encoding="utf-8")
    page = re.sub(
        r"(<!-- tests -->\n).*?(<!-- /tests -->)",
        lambda match: match[1] + "\n".join(page_tables(tests)) + "\n" + match[2], page, flags=re.DOTALL,
    )  # fmt: skip
    return {FORM: form, PAGE: page}


if __name__ == "__main__":
    wrong = {path: text for path, text in updated().items() if path.read_text(encoding="utf-8") != text}
    if "--check" not in sys.argv:
        for changed, new in wrong.items():
            changed.write_text(new, encoding="utf-8", newline="\n")
    for changed in wrong:
        print(f"{'out of date' if '--check' in sys.argv else 'updated'}: {changed.relative_to(ROOT)}")
    sys.exit(bool(wrong) and "--check" in sys.argv)
