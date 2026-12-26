"""Write the supported tests into the form "Test Request" and into the documentation, and the programs of the checklist into Install Tools.

    python scripts/list_tests.py          # after a change in mcp/pytest/ or of the pipelines
    python scripts/list_tests.py --check  # only tell whether something is missing
"""

import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mcp"))

from main_mcp.checklist import ITEMS  # noqa: E402
from sub_mcp.boards.known_tests import group_of, hil_text, names_of, read_fixtures, read_tests  # noqa: E402

FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "test_request.yml"
PAGES = ROOT / "docs" / "test-framework"
TOOLS = ROOT / "docs" / "install-tools.md"
GROUPS = {
    "FTDI": "Adapters with an FT2232H, FT4232H, or FT232H, such as an ESP-Prog: the chip, SPI, I2C, JTAG, GPIO, and UART",
    "DIGILENT": "Analog Discovery 2: oscilloscope, logic analyzer, generators, and supplies",
    "SALEAE": "Saleae logic analyzer: digital and analog recording, and decoding",
    "SNIFFER": "Wi-Fi sniffer: frames, signal, and repeated frames of the target board, heard by an ESP32-S3",
    "FPGA": "FPGA: loading, and simulation of its logic with waveforms and the FIFO of an FT2232H",
    "BENCH": "Bench of a board: power supply, start time, digital and analog signals with a Saleae, pins with a Digilent, and multimeters",
    "PCB": "Circuit board that is still a file: rules of the design with KiCad, circuits with ngspice, tracks with FastHenry and FastCap, the files for the factory with Gerbv, and a comparison with a real board of TI, the SK-AM62A-LP for the AM62A7 (CT-PCB-016 and 017)",
    "THERMAL": "Thermal camera on the target board: parts, hot spots, rise, and final temperature",
}


def form_table(tests: list[dict]) -> list[str]:
    lines = ["| Test ID | What it checks | mock | hil |", "| --- | --- | --- | --- |"]
    for name, what in GROUPS.items():
        count = sum(group_of(test) == name for test in tests)
        hil = any(group_of(test) == name and test["hil"] for test in tests)
        lines.append(f"| CT-{name}-* | {count} tests. {what} | **Yes** | {'**Yes**' if hil else 'Not yet'} |")
    others = [test for test in tests if group_of(test) not in GROUPS]
    return lines + [f"| {test['test_id']} | {test['description']} | **Yes** | {hil_text(test)} |" for test in others]


def pipeline_table(folder: Path) -> list[str]:
    """Return what each pipeline does: the first sentence of its README."""
    lines = ["| Pipeline ID | What it does | Board |", "| --- | --- | --- |"]
    for path in sorted(folder.glob("*/*.toml"), key=lambda path: path.parent.name):
        text = (path.parent / "README.md").read_text(encoding="utf-8").split("\n\n")[1]
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", " ".join(text.split()).replace("**", ""))
        device = tomllib.loads(path.read_text(encoding="utf-8")).get("device")
        board = "None" if not device else f"{device} (virtual)" if device.lower().startswith("sim-") else f"**{device}** (real)"
        lines.append(f"| {path.parent.name} | {re.split(r'(?<=[.])(?: |$)', text)[0].rstrip('.')} | {board} |")
    return lines


def fixture_text(test: dict) -> str:
    return f"`{test['fixture_id']}`" if test.get("fixture_id") else "-"  # a single part


def page_table(tests: list[dict], group: str) -> str:
    """Return the table of a group for the pages of the test framework. OTHER are the interfaces and their combinations."""
    some = [test for test in tests if (group_of(test) == group if group in GROUPS else group_of(test) not in GROUPS)]
    lines = ["| Test ID | What it checks | Fixture | mock | hil |", "|---|---|---|---|---|"]
    lines += [f"| `{test['test_id']}` | {test['description']} | {fixture_text(test)} | **Yes** | {hil_text(test)} |" for test in some]
    return "\n".join(lines)


def tool_table(kind: str) -> str:
    """Return the programs of the checklist that are installed in this way."""
    code = lambda text: f"`{text.partition('     #')[0]}`"  # noqa: E731
    chosen = {
        "automatic": ("Package", [(item, code(item.package) + (f" from `{item.repository}`" if item.repository else "")) for item in ITEMS if item.package]),
        "download": ("Download page and file", [(item, f"[Open]({item.download}), `{item.file}`") for item in ITEMS if item.file]),
        "own": ("How", [(item, code(item.how) if item.how.startswith(("bash", "sudo", "lnxdev-")) else item.how) for item in ITEMS if item.how]),
        "permission": ("Command", [(item, code(item.permission)) for item in ITEMS if item.permission]),
    }
    title, rows = chosen[kind]
    lines, group = [f"| Group | Program | What you need it for | {title} |", "|---|---|---|---|"], ""
    for item, how in rows:
        lines.append(f"| {f'**{item.group}**' if item.group != group else ''} | `{item.name}` | {item.purpose} | {how} |")
        group = item.group
    return "\n".join(lines)


def short_list(names: list[str]) -> str:
    """Return sorted Test IDs, with "to" only between numbers that follow each other."""
    runs: list[list[str]] = []
    for name in names:
        group, number = name.rsplit("-", 1)
        if runs and runs[-1][-1] == f"{group}-{int(number) - 1:03}":
            runs[-1].append(name)
        else:
            runs.append([name])
    texts, before = [], ""
    for run in runs:
        group = run[0].rsplit("-", 1)[0]
        ends = [run[0] if group != before else run[0].rsplit("-", 1)[1]] + ([run[-1].rsplit("-", 1)[1]] if len(run) > 1 else [])
        texts.append((" to " if len(run) > 2 else ", ").join(f"`{end}`" for end in ends))
        before = group
    return ", ".join(texts)


def fixture_table(tests: list[dict], root: Path) -> str:
    lines = ["| Fixture | Combines | hil | Tests |", "|---|---|---|---|"]
    for meta in read_fixtures(root / "mcp" / "pytest"):
        names = [test["test_id"] for test in tests if test.get("fixture_id") == meta["fixture_id"]]
        shown = short_list(names) or "-"
        parts = " + ".join(names_of(meta))
        lines.append(f"| `{meta['fixture_id']}` | {parts} | {'**Yes**' if meta['modes']['hil']['enabled'] else 'Not yet'} | {shown} |")
    return "\n".join(lines)


def replace_options(form: str, name: str, options: list[str]) -> str:
    pattern = rf"(^    id: {name}\n.*?^      options:\n)(?:^        - [^\n]+\n)+"
    lines = "".join(f"        - {option}\n" for option in options)
    text, count = re.subn(pattern, lambda match: match[1] + lines, form, count=1, flags=re.MULTILINE | re.DOTALL)
    assert count == 1, f"The form has no list {name}"
    return text


def updated(root: Path = ROOT) -> dict[Path, str]:
    """Return the text that the files should have."""
    tests = read_tests(root / "mcp" / "pytest")
    pipelines = sorted({path.parent.name for path in (root / "mcp" / "pipeline_runner").glob("*/*.toml")})
    form = FORM.read_text(encoding="utf-8")
    form = replace_options(form, "pipeline", ["Only tests", *pipelines])
    settings = tomllib.loads((root / "mcp" / "pytest" / "tests.toml").read_text(encoding="utf-8"))
    groups = Counter(group_of(test) for test in tests)  # a group of one test is only this test
    names = [f"CT-{name}-*" for name, count in sorted(groups.items()) if count > 1] + [test["test_id"] for test in tests]
    form = replace_options(form, "test_id", ["All tests", *settings["test_groups"], *names])
    table = "".join(f"        {line}\n" for line in form_table(tests))
    form = re.sub(r"^        \| Test ID \|.*?(?=^\s*$)", lambda _: table, form, count=1, flags=re.MULTILINE | re.DOTALL)
    table_of_pipelines = "".join(f"        {line}\n" for line in pipeline_table(root / "mcp" / "pipeline_runner"))
    form = re.sub(r"^        \| Pipeline ID \|.*?(?=^\s*$)", lambda _: table_of_pipelines, form, count=1, flags=re.MULTILINE | re.DOTALL)
    texts = {FORM: form}
    for path in sorted(PAGES.glob("*.md")):
        page = path.read_text(encoding="utf-8")
        page = re.sub(r"(<!-- tests:(\w+) -->\n).*?(<!-- /tests:\2 -->)",
                      lambda match: f"{match[1]}\n{page_table(tests, match[2])}\n\n{match[3]}", page, flags=re.DOTALL)  # fmt: skip
        texts[path] = re.sub(r"(<!-- fixtures -->\n).*?(<!-- /fixtures -->)",
                             lambda match: f"{match[1]}\n{fixture_table(tests, root)}\n\n{match[2]}", page, flags=re.DOTALL)  # fmt: skip
    texts[TOOLS] = re.sub(r"(<!-- tools:(\w+) -->\n).*?(<!-- /tools:\2 -->)",
                          lambda match: f"{match[1]}\n{tool_table(match[2])}\n\n{match[3]}", TOOLS.read_text(encoding="utf-8"), flags=re.DOTALL)  # fmt: skip
    return texts


if __name__ == "__main__":
    wrong = {path: text for path, text in updated().items() if path.read_text(encoding="utf-8") != text}
    if "--check" not in sys.argv:
        for changed, new in wrong.items():
            changed.write_text(new, encoding="utf-8", newline="\n")
    for changed in wrong:
        print(f"{'out of date' if '--check' in sys.argv else 'updated'}: {changed.relative_to(ROOT)}")
    sys.exit(bool(wrong) and "--check" in sys.argv)
