"""Add the test results of all db branches (db_result_00, db_result_01, ...) to docs/tests, before MkDocs builds the site.

    python scripts/add_results.py            # GitHub Actions does this; mkdocs serve uses scripts/show_results.py instead
    python scripts/add_results.py --index docs/tests/index.md

The servers write these branches with mcp/pipeline_runner/db_branch.py. It uses only the standard library, because the
site can be built from an older release that does not have this file.
"""

import argparse
import io
import json
import re
import subprocess
import tarfile
from pathlib import Path

RESULTS = "docs/tests"
MARKER = "<!-- result-tabs -->"
PARTS = ("issue-table", "db-list", "server-list", "continuous-table", "recent-table")  # markers of the pages Pytest and Pipeline Results
ROWS = 50  # in each tab
ALL_ROWS = 200  # of the GitHub issues
RECENT = 30
MOST_TESTS = 4  # of a pipeline in one row; the result page has all
PAGES = {"test": ("pytest-results.md", "Pytest Results"), "pipeline": ("pipeline-results.md", "Pipeline Results")}
SERVER_FILE, SERVER_PAGE = "server.json", "remote-server.md"
EARLIER_ISSUES = {  # before results had the number of their issue
    "20261226-085004-board-test": 9, "20261226-085144-board-test": 10, "20261226-130508-board-test": 11,
    "20261226-131434-board-test": 12, "20261226-133004-board-test": 13, "20261226-141330-board-test": 14,
}  # fmt: skip
SAME = 10  # other results of the same test on a result page
JOB = re.compile(r"[\w.-]+")
RESULT_HEAD = "| Date | Test ID | Pipeline ID | Server | Target Board | Mode | Result | Failed runs |"


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout


def fetch() -> list[str]:
    """Return the db branches, the newest first."""
    heads = git("ls-remote", "--heads", "origin", "refs/heads/db_result_*")
    numbers = sorted(re.findall(r"refs/heads/db_result_(\d{2,})$", heads, re.MULTILINE), key=int, reverse=True)
    for number in numbers:
        git("fetch", "--quiet", "--depth=1", "origin", f"+refs/heads/db_result_{number}:refs/remotes/origin/db_result_{number}")
    return [f"db_result_{number}" for number in numbers]


def date_of(data: dict) -> str:
    day = data["job_id"]
    return f"{day[:4]}-{day[4:6]}-{day[6:8]} {day[9:11]}:{day[11:13]}"


def test_of(data: dict) -> tuple[str, str]:
    """Results with the same test and the same board can be compared."""
    return data.get("test_id") or data["pipeline"], data["board"]


def kind_of(data: dict) -> str:
    return data.get("kind") or ("test" if data.get("test_id") else "pipeline")  # older results have no kind


def known_servers(servers: dict[str, dict]) -> dict[str, str]:
    """Return the current name for each name of a server that has a page, also for the names that it had before."""
    known = {}
    for name, data in servers.items():
        former = data.get("former_names", "")
        known |= {old: name for old in (former.split(", ") if isinstance(former, str) else ()) if JOB.fullmatch(old)}
    return known | {name: name for name in servers}


def server_link(name: str, known: dict[str, str], folder: str = "") -> str:
    """Link the name of a server to its page. The results stay in the folder with the old name, so links to them still work."""
    return f"[{known[name]}]({folder}{known[name]}/server.md)" if name in known else name


def repository(config: Path = Path("mkdocs.yml")) -> str:
    """Return the address of the project on GitHub, or ""."""
    address = re.search(r"^repo_url: (https://\S+?)/?$", config.read_text(encoding="utf-8"), re.MULTILINE) if config.is_file() else None
    return address[1] if address else ""


def issue_of(data: dict) -> int | None:
    """Return the number of the GitHub issue that asked for a result, or None if it was started on the server."""
    number = data.get("issue", EARLIER_ISSUES.get(data["job_id"]))
    return number if type(number) is int else None


def issue_link(data: dict) -> str:
    number = issue_of(data)
    return "" if number is None else f"[#{number}]({url}/issues/{number})" if (url := repository()) else f"#{number}"


def branch_link(data: dict) -> str:
    """Link the report on the DB Branch."""
    branch, url = data.get("db_branch", "-"), repository()
    return f"[{branch}]({url}/blob/{branch}/{RESULTS}/{data['server']}/{data['job_id']}.md)" if url and branch != "-" else branch


def _table(columns: str, rows: list[str]) -> str:
    return "\n".join([columns, "|" + "---|" * (columns.count("|") - 1), *rows])


def mode_of(data: dict) -> str:
    """A pipeline has no choice of the mode, but its board is real or imitated."""
    word = data["board"].split(" ")[0].lower()
    return data.get("fixture_mode") or (word if word in ("mock", "hil") else "-")


def test_links(data: dict) -> str:
    """Link the tests inside a pipeline. A pipeline can have one Test ID, many, or none."""
    page, names = f"{data['server']}/{data['job_id']}.md", sorted(data.get("tests", {}))
    links = ", ".join(f"[{re.sub(r'[^\w*.-]', ' ', name)}]({page}#{name.lower()})" for name in names[:MOST_TESTS])
    return f"{links}, and [{len(names) - MOST_TESTS} more]({page}#tests)" if len(names) > MOST_TESTS else links or "-"


def sources_of(tests: list[dict]) -> str:
    """Return whose designs or data the tests use, each once, with links, below the name in a table."""
    texts = dict.fromkeys(" ".join(re.sub(r"[|<>`]", " ", test["sources"]).split()) for test in tests if test.get("sources"))
    return "".join(f"<br/>{text}" for text in texts)


def result_rows(results: list[dict], kind: str, known: dict[str, str], issue: bool = False) -> list[str]:
    rows = []
    for data in results:
        failed, runs, page = data["statistics"]["failed_runs"], data["statistics"]["runs"], f"{data['server']}/{data['job_id']}.md"
        inside = kind_of(data) == "pipeline"
        if kind == "pipeline":
            names = f"[{data['pipeline']}]({page}) | {test_links(data)}"
        elif inside:  # only its tests count here, not for example a build that failed
            failed = max(test["failed"] for test in data["tests"].values())
            names = f"{test_links(data)}{sources_of(list(data['tests'].values()))} | [{data['pipeline']}]({page})"
        else:
            names = f"[{data.get('test_id') or data['pipeline']}]({page}){sources_of(list(data.get('tests', {}).values()))} | -"
        rows.append(
            (f"| **{issue_link(data)}** " if issue else "")
            + f"| {names} | {data.get('target_board', data['board'])} | {mode_of(data)} | **{'failed' if failed else 'passed'}** | {failed} of {runs} | {date_of(data)} "
            f"| {server_link(data['server'], known)} | {branch_link(data)} |"
        )
    return rows


def continuous_table(results: list[dict], kind: str, known: dict[str, str]) -> str:
    """Return one row for each test, or pipeline, and mode: the latest result, and how often it has run. Results are sorted, the newest first."""
    found: dict[tuple[str, str, str], list] = {}  # the newest result, whether it passed, its address, and all runs
    used: dict[tuple[str, str, str], set[str]] = {}  # the pipelines that ran a test
    sources: dict[tuple[str, str, str], str] = {}  # whose design or data a test uses, with links
    for data in results:
        page = f"{data['server']}/{data['job_id']}.md"
        if kind == "test":
            for name, test in data.get("tests", {}).items():
                sources.setdefault((test.get("category") or "-", name, test["mode"]), sources_of([test]))
        if kind == "pipeline":
            runs, failed = data["statistics"]["runs"], data["statistics"]["failed_runs"]
            entries = [((data.get("target_board", data["board"]), data["pipeline"], mode_of(data)), runs, failed, page)]
        else:
            entries = [
                ((test.get("category") or "-", name, test["mode"]), test["passed"] + test["failed"], test["failed"], f"{page}#{name.lower()}")
                for name, test in data.get("tests", {}).items()
            ]
        for key, runs, failed, address in entries:
            if runs:  # a test that was only skipped has no result
                found.setdefault(key, [data, not failed, address, 0])[3] += runs
                if kind_of(data) == "pipeline":
                    used.setdefault(key, set()).add(data["pipeline"])
    if not found:
        return "There are no results yet."
    rows = []
    for key, (data, passed, address, runs) in sorted(found.items(), key=lambda item: item[0]):
        group, name, mode = key
        other = test_links(data) if kind == "pipeline" else ", ".join(sorted(used.get(key, ()))) or "-"
        rows.append(
            f"| {group} | **{re.sub(r'[|<>`]', ' ', name)}**{sources.get(key, '')} | {other} | {mode} | **{'passed' if passed else 'failed'}**, [{date_of(data)}]({address}) | {runs} "
            f"| {server_link(data['server'], known)} | {branch_link(data)} |"
        )
    head = "| Category | Test ID | Pipeline ID |" if kind == "test" else "| Target Board | Pipeline ID | Test ID |"
    return _table(f"{head} Mode | Latest | Execution Count | Server | DB Branch |", rows)


def result_parts(results: list[dict], kind: str, known: dict[str, str], servers: dict[str, dict]) -> dict[str, str]:
    """Return the tables of the page Pytest Results or Pipeline Results, by the names of their markers.

    Pytest Results also have the tests that ran inside a pipeline.
    """
    own = sorted((data for data in results if kind_of(data) == kind or kind == "test" and data.get("tests")), key=lambda data: data["job_id"], reverse=True)
    issues, local = [data for data in own if issue_of(data) is not None], [data for data in own if issue_of(data) is None]
    name, columns = "Test ID | Pipeline ID" if kind == "test" else "Pipeline ID | Test ID", "Target Board | Mode | Result | Failed runs | Date | Server | DB Branch |"
    rows = result_rows(issues, kind, known, True)
    failed = sum("| **failed** |" in line for line in rows)
    count = f"**Jobs of GitHub issues: {len(issues)}**, {len(issues) - failed} passed, {failed} failed.\n\n"
    branches = {}
    for data in local:
        branches.setdefault(data.get("db_branch", "-"), []).append(data)
    url = repository()
    names = sorted({known.get(data["server"], data["server"]) for data in local})
    return {
        "issue-table": count + _table(f"| Issue | {name} | {columns}", rows[:ALL_ROWS]) if issues else "There are no results of GitHub issues yet.",
        "db-list": _table(
            "| DB Branch | Jobs | Latest | Servers |",
            [f"| {f'**[{branch}]({url}/tree/{branch})**' if url else branch} | {len(jobs)} | {date_of(jobs[0])} | {', '.join(sorted({known.get(job['server'], job['server']) for job in jobs}))} |" for branch, jobs in branches.items()],
        ) if local else "There are no results yet.",
        "server-list": _table(
            "| Server | OS | Target Board | Equipment |",
            [_row([f"**{server_link(server, known)}**", *((servers[server]["system"][0][1], _names(servers[server]["interfaces"], 1), _names(servers[server]["equipment"], 0)) if server in servers else ("-", "-", "-"))]) for server in names],
        ) if local else "There are no results yet.",
        "continuous-table": continuous_table(local, kind, known),
        "recent-table": (f"Latest {RECENT} of {len(local)}.\n\n" if len(local) > RECENT else "") + _table(f"| {name} | {columns}", result_rows(local[:RECENT], kind, known)) if local else "There are no results yet.",
    }


def fill(text: str, tables: str | dict[str, str]) -> str:
    """Put the tables of a page in the place of their markers."""
    if isinstance(tables, str):
        return text.replace(MARKER, tables)
    for part in PARTS:
        text = text.replace(f"<!-- {part} -->", tables[part])
    return text


def names_of(data: dict) -> tuple[str, str]:
    """Return the Test ID and the pipeline, for two columns. A single test has no pipeline. A pipeline can have several Test IDs, or none."""
    test_id, pipeline = data.get("test_id") or "", data["pipeline"]
    if kind_of(data) == "pipeline" and not test_id and (names := sorted(data.get("tests", {}))):
        test_id = ", ".join(names[:MOST_TESTS]) + (f", and {len(names) - MOST_TESTS} more" if len(names) > MOST_TESTS else "")
    return test_id or "-", pipeline if pipeline != test_id else "-"


def row(data: dict, known: dict[str, str]) -> str:
    statistics = data["statistics"]
    if not JOB.fullmatch(data["job_id"]) or not JOB.fullmatch(data["server"]):
        raise ValueError("not a name")
    result = "failed" if statistics["failed_runs"] else "passed"
    test_id, pipeline = names_of(data)
    return (
        f"| [{date_of(data)}]({data['server']}/{data['job_id']}.md) | {test_id} | {pipeline} | {server_link(data['server'], known)} | {data.get('target_board', data['board'])} | {data.get('fixture_mode') or '-'} "
        f"| **{result}** | {statistics['failed_runs']} of {statistics['runs']} |"
    )


LOG = re.compile(r"^- \[([\w./-]+)\]\(([\w.-]+/[\w.-]+\.log)\)$", re.MULTILINE)  # a line of the section Log


def box(title: str, language: str, text: str) -> str:
    """Return a closed box with a text of the db branch. Nothing in it may end the code block or include a file."""
    text = text.replace("```", "'''").replace("8<", "8 <").rstrip().replace("\n", "\n    ")
    return f'??? example "{title}"\n\n    ```{language}\n    {text}\n    ```\n'


def show_log(match: re.Match, folder: Path) -> str:
    """Show the text of a log below its name, instead of only a link to the file."""
    path = folder / match[2]
    return box(match[1], "text", path.read_text(encoding="utf-8")) if path.is_file() else match[0]


def add_ways_back(results: list[dict], root: Path, known: dict[str, str]) -> None:
    """Every result page links to the list of all results and to the other results of the same test.

    The files on the db branches stay as they are, so this also works for older results.
    """
    results.sort(key=lambda data: data["job_id"], reverse=True)
    for data in results:
        file, title = PAGES[kind_of(data)]
        back = f"Go Back to the [Test Results Index](../index.md) or to all [{title}](../{file})"
        page = root / RESULTS / data["server"] / f"{data['job_id']}.md"
        lines = page.read_text(encoding="utf-8").rstrip().split("\n")
        same = [other for other in results if test_of(other) == test_of(data)]
        lines = [f"| Server | {server_link(data['server'], known, '../')} |" if line == f"| Server | {data['server']} |" else line for line in lines]
        if issue := issue_link(data):
            place = next((number for number, line in enumerate(lines) if line.startswith("| Server | ")), None)
            if place is not None:
                lines.insert(place + 1, f"| GitHub Issue | {issue} |")
        lines[1:1] = ["", f"{back} · See the [other results of this test](#other-results)"]
        report = json.dumps({key: value for key, value in data.items() if key != "db_branch"}, indent=2, ensure_ascii=False)
        lines += ["", "## JSON", "", f"The summary of the report, for programs: [{data['job_id']}.json]({data['job_id']}.json)", ""]
        lines += box("Summary of the report", "json", report).split("\n")
        lines += ["", "## Other Results", "", f"The latest results of {test_of(data)[0]}, {data['board']}:", ""]
        lines += ["| Date | Server | Result | Failed runs |", "|---|---|---|---|"]
        for other in same[:SAME]:
            statistics, date = other["statistics"], date_of(other)
            link = f"**{date}, this page**" if other is data else f"[{date}](../{other['server']}/{other['job_id']}.md)"
            result = "failed" if statistics["failed_runs"] else "passed"
            lines.append(f"| {link} | {server_link(other['server'], known, '../')} | **{result}** | {statistics['failed_runs']} of {statistics['runs']} |")
        text = make_boxes("\n".join(lines))
        text = LOG.sub(lambda match: show_log(match, page.parent), text)
        page.write_text(f"{text}\n\n{back}\n", encoding="utf-8")


BOXES = {"Why this test": "question", "What the values mean": "note", "What the picture shows": "info"}  # GitHub does not know boxes


def make_boxes(text: str) -> str:
    """Make a box of each explanation in a result page."""
    text = re.sub(r"^\*\*Terms:\*\*\n\n((?:- .+(?:\n|$))+)", lambda found: '!!! abstract "Terms"\n' + re.sub(r"^(?=.)", "    ", found[1], flags=re.MULTILINE), text, flags=re.MULTILINE)
    for title, kind in BOXES.items():
        text = re.sub(rf"^\*\*{title}:\*\* (.+)$", lambda found: f'!!! {kind} "{title}"\n    {found[1]}', text, flags=re.MULTILINE)
    return text


BOARD_USB = "303a:"  # Espressif: the USB port of the processor itself, so this instrument is a board with our firmware

SERVER_TABLES = [  # title, key in server.json, columns
    ("Operating System", "system", ("Item", "Value")),
    ("Settings", "software", ("Item", "Value")),  # this software and its settings
    ("Setup Target Board", "boards", ("Setting", "Value", "Meaning")),  # from the settings
    ("Setup Equipment", "equipment", ("Name", "Equipment", "Connected board", "USB ID", "Can do", "State")),  # with their settings
    ("Setup Interface", "interfaces", ("Interface", "Target Board", "Through", "Settings", "State")),
    ("Supported Test IDs", "tests", ("Test ID", "What it checks", "mock", "hil")),
    ("Supported Pipelines", "pipelines", ("Pipeline", "Target Board", "Can run", "From GitHub issues")),
    ("Installed Programs", "programs", ("Used for", "Program", "Version", "State")),
]


PROGRAM_KINDS = [  # title, what they are for, and the use of each program
    ("Base", "Needed by everything else.", {"python3": "Runs this server and the tests", "git": "Versions of the projects"}),
    ("Build", "Make firmware and programs from the source.", {
        "gcc": "Programs of the server", "make": "Runs the build of a project", "cmake": "Prepares the build of a project",
        "arm-none-eabi-as": "Assembler for Cortex-M boards", "arm-none-eabi-gcc": "C compiler for Cortex-M boards", "idf.py": "ESP-IDF, for ESP32 boards"}),
    ("Virtual Board", "Run firmware without hardware.", {"qemu-system-arm": "Imitates a Cortex-M3 board", "qemu-system-xtensa": "Imitates an ESP32"}),
    ("Debug", "Flash a board, stop it, and look inside.", {
        "openocd": "Flash and debug through JTAG or SWD", "openocd-esp32": "The same, for an ESP32", "gdb": "Programs of the server", "gdb-multiarch": "Firmware of a board"}),
    ("Test Tools", "Find out why a program fails.", {
        "strace": "Calls of the kernel", "ltrace": "Calls of libraries", "valgrind": "Wrong use of memory and threads", "trace-cmd": "What happens inside the kernel", "iverilog": "Simulates the logic of an FPGA"}),
    ("PCB Tools", "Check a circuit board while it is still a file.", {"ngspice": "Simulates an analog circuit", "gerbv": "Shows the files for the factory", "kicad-cli": "Checks a design, and makes the files for the factory",
        "fasthenry": "Resistance and inductance of tracks", "fastcap": "Capacitance between tracks", "gnuradio-python": "GNU Radio: frequencies of a signal", "openems-python": "openEMS: fields of fast signals", "Xyce": "Simulates very large circuits"}),
    ("Profilers", "Find out where time and memory are spent.", {"perf": "Functions that need the processor", "time": "Time and memory of one program", "vmstat": "Load of the whole server", "iperf3": "Speed of the network", "gprof": "Time and calls of each function", "uftrace": "Exact time of each call of a function", "systemd-analyze": "What was slow when the server started"}),
    ("Network", "Reach other computers, and look at the packets.", {
        "ssh": "Connection to other computers and boards", "ethtool": "State of a network connection", "tcpdump": "Records packets", "tshark": "Shows what is in the packets"}),
    ("Signals", "Measure signals, and look at them.", {
        "WaveForms SDK": "Measures with a Digilent device", "sigrok-cli": "Measures with many logic analyzers", "gtkwave": "Shows recorded signals"}),
    ("Local LLM", "Easy work of the AI agents.", {"ollama": "Runs the model on this server"}),
]  # fmt: skip


TEST_KINDS = [  # title, what they check, and the groups: the middle of the Test ID, and what it is about
    ("Communication", "The connections to the Target Board.", {
        "UART": "Serial connection", "JTAG": "Debug connection to the processor", "USB": "USB connection", "NETWORK": "Network connection"}),
    ("Target Board", "The board itself and its firmware.", {"ESP32": "ESP32 with our test firmware", "BENCH": "Voltage, current, and signals of a board"}),
    ("Test Equipment", "The instruments, so that you can trust what they measure.", {
        "FTDI": "FTDI adapter", "DIGILENT": "Digilent Analog Discovery 2", "SALEAE": "Saleae logic analyzer", "SNIFFER": "Wi-Fi sniffer that hears the board", "FPGA": "FPGA, also its logic in a simulation"}),
    ("PCB Tools", "The circuit board: its design, and its heat.", {"PCB": "Circuit and factory files, before the board is made", "THERMAL": "Thermal camera"}),
    ("Test Tools and Profilers", "Linux tools that watch a test while it runs.", {"TOOL": "Test tools, such as strace and gdb", "PROFILE": "Profilers: where the time is spent"}),
    ("Several Parts Together", "Data goes through more than one connection.", {
        "BRIDGE": "From USB to UART", "GATEWAY": "From USB to the network", "SOFTCORE": "Processor inside an FPGA", "SYSTEM": "Everything at once"}),
]  # fmt: skip


def test_tables(rows: list[list[str]]) -> list[str]:
    """Return an overview, and one table for each group of Test IDs, sorted by kind."""
    if not rows:
        return ["", "None."]
    groups: dict[str, list[list[str]]] = {}
    for row in rows:
        groups.setdefault(row[0].removeprefix("CT-").rsplit("-", 1)[0], []).append(row)
    known = {name for _, _, names in TEST_KINDS for name in names}
    others = {name: "" for name in groups if name not in known}
    overview = ["", "| Kind | Group | Tests | Can run with `mock` | Can run with `hil` |", "|---|---|---|---|---|"]
    lines = []
    for title, about, names in [*TEST_KINDS, ("Other", "", others)]:
        found = [name for name in names if name in groups]
        if not found:
            continue
        lines += ["", f"### {title}", *(["", about] if about else [])]
        for name in found:
            group, test = groups[name], "CT-" + re.sub(r"[^\w-]", "", name)
            mock, hil = (sum(row[column] == "Yes" for row in group) for column in (2, 3))
            overview.append(f"| {f'**{title}**' if name == found[0] else ''} | [`{test}-*`](#{test.lower()}) | {len(group)} | {mock} | {f'**{hil}**' if hil else 0} |")
            lines += ["", f"#### {test}", *(["", f"{names[name]}."] if names[name] else []), "", "| Test ID | What it checks | mock | hil |", "|---|---|---|---|", *map(_row, group)]
    return [*overview, *lines]


BOARD, EQUIPMENT = "Board: ", "Equipment: "  # how a server names these parts of its settings


def setting_tables(rows: list[list[str]], prefix: str = "") -> list[str]:
    """Return one table for each part of the settings that starts with prefix; without it, those of this software.

    The server sends only the settings that everyone may see.
    """
    lines = []
    for part in dict.fromkeys(row[0] for row in rows):
        if not (part.startswith(prefix) if prefix else not part.startswith((BOARD, EQUIPMENT))):
            continue
        lines += ["", f"### {_row([part.removeprefix(prefix)])[2:-2]}", "", "| Setting | Value | Meaning |", "|---|---|---|"]
        lines += [_row([f"**{name}**", value, meaning]) for kind, name, value, meaning in rows if kind == part]
    return lines


def board_tables(rows: list[list[str]], interfaces: list[list[str]], equipment: list[list[str]] = ()) -> list[str]:
    """Return an overview of the boards with their connections, and the settings of each one.

    An instrument can be a board itself, such as an ESP32-S3 that is the Wi-Fi sniffer.
    """
    instruments = [row for row in equipment if any(cell.startswith(BOARD_USB) for cell in row)]
    names = [*dict.fromkeys([row[0].removeprefix(BOARD) for row in rows if row[0].startswith(BOARD)] + [row[1] for row in interfaces])]
    if not names and not instruments:
        return ["", "None."]
    lines = ["", "| Target Board | Real or virtual | Interfaces | State |", "|---|---|---|---|"]
    for name in names:
        own = [row for row in interfaces if row[1] == name]
        virtual = any(row[2] == "QEMU" for row in own)
        states = ", ".join(dict.fromkeys(row[4] for row in own)) or "-"
        lines.append(_row([f"**{name}**", "Virtual, with QEMU" if virtual else "Real", ", ".join(row[0] for row in own) or "none", states]))
    for name, what, *_, state in instruments:
        product = what.rpartition(" on ")[2]
        lines.append(f"{_row([f'**{product}**'])[:-1]}| Real, used as the instrument [{_row([name])[2:-2]}](#setup-equipment) | USB | {_row([state])[2:]}")
    return lines + setting_tables(rows, BOARD)


def program_tables(rows: list[list[str]]) -> list[str]:
    """Return one table for each kind of program. A program that is not in PROGRAM_KINDS keeps the kind that its server sent."""
    known = {name for _, _, uses in PROGRAM_KINDS for name in uses}
    kinds = [(title, about, uses, sorted((row for row in rows if row[1] in uses), key=lambda row: list(uses).index(row[1]))) for title, about, uses in PROGRAM_KINDS]
    others = [row for row in rows if row[1] not in known]
    kinds += [(f"Other: {kind}", "", {}, [row for row in others if row[0] == kind]) for kind in dict.fromkeys(row[0] for row in others)]
    lines = []
    for title, about, uses, found in kinds:
        if found:
            ready = sum(row[3] == "Installed" for row in found)
            lines += ["", f"### {title}", "", f"{about} {ready} of {len(found)} installed.".strip(), "", "| Program | Used for | Version | State |", "|---|---|---|---|"]
            lines += [_row([f"**{name}**", uses.get(name, "-"), version, state if state == "Installed" else f"**{state}**"]) for _, name, version, state in found]
    return lines or ["", "None."]


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(re.sub(r"[|\n<>`]", " ", str(cell)) for cell in cells) + " |"


def _names(rows: list[list[str]], column: int) -> str:
    return ", ".join(dict.fromkeys(row[column] for row in rows)) or "none"


def version_links(text: str, config: Path = Path("mkdocs.yml")) -> str:
    """Link a version such as "v0.7.0 + 44 commits (506ebdc)" to its release, its changes, and its commit on GitHub."""
    found = re.fullmatch(r"(v\d+(?:\.\d+)+)(?: \+ (\d+) commits \(([0-9a-f]{7,40})\))?", text)
    if not found or not (url := repository(config)):
        return text
    tag, count, commit = found.groups()
    release = f"[{tag}]({url}/releases/tag/{tag})"
    return f"{release} + [{count} commits]({url}/compare/{tag}...{commit}) ([{commit}]({url}/commit/{commit}))" if commit else release


def server_page(data: dict, results: list[dict], known: dict[str, str]) -> str:
    """Return the page of one server, with its latest results."""
    lines = [f"# {data['server']}", "", "Go Back to all [Remote Servers](../remote-server.md)", "", f"Software version **{version_links(data['version'])}**, described on {data['updated']}."]
    if former := [old for old, name in known.items() if name == data["server"] != old]:
        lines += ["", f"Its name was {', '.join(former)} before. Older results are in the folder with this name."]
    for title, key, columns in SERVER_TABLES:
        settings = data.get("settings", [])  # from version 0.9.0
        if key == "boards":
            lines += ["", f"## {title}", *board_tables(settings, data["interfaces"], data["equipment"])]
            continue
        rows = data[key]
        if key in ("programs", "tests"):
            lines += ["", f"## {title}", *(program_tables(rows) if key == "programs" else test_tables(rows))]
            continue
        if key == "software":
            rows = [[name, version_links(value)] for name, value in rows]
        rows = [_row(row) for row in rows]
        if key == "equipment" and data[key] and len(data[key][0]) == 5:  # from version 0.8.0, without the board
            columns = ("Name", "Equipment", "USB ID", "Can do", "State")
        table = [_row(list(columns)), "|" + "---|" * len(columns), *rows] if rows else ["None."]
        lines += ["", f"## {title}", *(["", "### This Software"] if key == "software" else []), "", *table]
        if key in ("software", "equipment"):
            lines += setting_tables(settings, EQUIPMENT if key == "equipment" else "")
    lines += ["", "## Latest Results", ""]
    own = [result for result in results if known.get(result["server"], result["server"]) == data["server"]][:SAME]
    if own:
        lines += [RESULT_HEAD, "|" + "---|" * (RESULT_HEAD.count("|") - 1), *(row(result, known).replace("](", "](../") for result in own)]
    else:
        lines.append("There are no results yet.")
    return "\n".join(lines) + "\n"


def server_table(servers: dict[str, dict], results: list[dict], root: Path, known: dict[str, str]) -> str:
    """Write the page of each server, and return the table of all of them. Results are sorted, the newest first."""
    lines = ["| Server | Version | OS | Target Board | Equipment | Test IDs | Pipelines | Latest result |", "|---|---|---|---|---|---|---|---|"]
    for name in sorted({*servers, *(known.get(data["server"], data["server"]) for data in results)}):
        latest = next((date_of(data) for data in results if known.get(data["server"], data["server"]) == name), "-")
        try:
            data = servers[name]
            page = server_page(data, results, known)
            tests = f"{len(data['tests'])} mock, {sum(row[3] == 'Yes' for row in data['tests'])} hil"
            boards, instruments, pipelines = _names(data["interfaces"], 1), _names(data["equipment"], 0), _names(data["pipelines"], 0)
            cells = [version_links(data["version"]), data["system"][0][1], boards, instruments, tests, pipelines, latest]
            (root / RESULTS / name / "server.md").write_text(page, encoding="utf-8")
            lines.append(_row([f"**[{name}]({name}/server.md)**", *cells]))
        except (KeyError, IndexError, TypeError):  # only results, from before servers described themselves
            lines.append(_row([name, "not described", "-", "-", "-", "-", "-", latest]))
    return "\n".join(lines) if len(lines) > 2 else "No server has described itself yet."


def read_branch(branch: str, results: list[dict], root: Path, servers: dict[str, dict]) -> list[dict]:
    """Return the results of a branch, copy its files to root, and add their data to the results and servers."""
    names = [name for name in git("ls-tree", "-r", "--name-only", f"origin/{branch}", f"{RESULTS}/").splitlines()]
    if names:
        files = subprocess.run(["git", "archive", f"origin/{branch}", RESULTS], check=True, stdout=subprocess.PIPE).stdout
        with tarfile.open(fileobj=io.BytesIO(files)) as archive:
            archive.extractall(root, filter="data")
    own = []
    for name in names:
        if name.endswith(".json"):
            try:
                data = json.loads((root / name).read_text(encoding="utf-8"))
                if name.endswith(f"/{SERVER_FILE}"):
                    if JOB.fullmatch(data["server"]) and name == f"{RESULTS}/{data['server']}/{SERVER_FILE}":
                        if data["server"] not in servers:  # the newest branch comes first
                            server_page(data, [], {})  # a description that makes no page is not used
                            servers[data["server"]] = data
                    continue
                row(data, {})  # a result without everything that a row needs is not used
                data["db_branch"] = branch
                own.append(data)
                if (root / name).with_suffix(".md").is_file():
                    results.append(data)
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                print(f"{name} is not a report.")
    return own


def tab(branch: str, own: list[dict], known: dict[str, str]) -> str:
    """Return one tab with the latest results of a branch."""
    rows = [row(data, known) for data in sorted(own, key=lambda data: data["job_id"], reverse=True)]
    count = f"Latest {ROWS} of {len(rows)} jobs." if len(rows) > ROWS else f"{len(rows)} jobs."
    lines = [count, "", RESULT_HEAD, "|" + "---|" * (RESULT_HEAD.count("|") - 1)]
    lines += rows[:ROWS]
    servers = ", ".join(sorted({known.get(data["server"], data["server"]) for data in own}))
    return f'=== "{branch}{servers and f": {servers}"}"\n\n' + "\n".join(f"    {line}" if line else "" for line in lines)


def server_menu(root: Path) -> list[tuple[str, str]]:
    """Return title and page of each server that has described itself, for the menu."""
    return [(page.parent.name, f"tests/{page.parent.name}/server.md") for page in sorted((root / RESULTS).glob("*/server.md"))]


def add_to_menu(config: Path, servers: list[tuple[str, str]]) -> None:
    """Write the servers into mkdocs.yml, below All Servers. An older release has no such entry and stays as it is."""
    text = config.read_text(encoding="utf-8")
    entries = "".join(f"\n          - {title}: {page}" for title, page in servers)
    config.write_text(re.sub(rf"^          - All Servers: {RESULTS.removeprefix('docs/')}/{SERVER_PAGE}$", lambda found: found[0] + entries, text, flags=re.MULTILINE), encoding="utf-8")


def collect(root: Path) -> dict[str, str | dict[str, str]]:
    """Copy the results of all db branches to docs/tests in root, and return the tables for the pages of the results."""
    results: list[dict] = []
    servers: dict[str, dict] = {}
    branches = {branch: read_branch(branch, results, root, servers) for branch in fetch()}
    known = known_servers(servers)
    tabs = "\n\n".join(tab(branch, own, known) for branch, own in branches.items()) or "There are no results yet."
    add_ways_back(results, root, known)
    return {"index.md": tabs, SERVER_PAGE: server_table(servers, results, root, known)} | {
        name: result_parts(results, kind, known, servers) for kind, (name, _) in PAGES.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Add the test results of all db branches to the documentation.")
    parser.add_argument("--index", type=Path, default=Path(RESULTS) / "index.md", help="the page that gets the tabs; the pages for tests and pipelines are next to it")
    index = parser.parse_args().index
    Path(RESULTS).mkdir(parents=True, exist_ok=True)
    for name, tables in collect(Path()).items():
        page = (index if name == "index.md" else index.with_name(name)).read_text(encoding="utf-8")
        (Path(RESULTS) / name).write_text(fill(page, tables), encoding="utf-8")
    if (config := Path("mkdocs.yml")).is_file():
        add_to_menu(config, server_menu(Path()))


if __name__ == "__main__":
    main()
