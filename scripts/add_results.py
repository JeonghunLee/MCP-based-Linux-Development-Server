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
ROWS = 50  # in each tab
ALL_ROWS = 200  # on the pages of one kind
PAGES = {"test": ("pytest-results.md", "Pytest Results"), "pipeline": ("pipeline-results.md", "Pipeline Results")}
SERVER_FILE, SERVER_PAGE = "server.json", "remote-server.md"
SAME = 10  # other results of the same test on a result page
JOB = re.compile(r"[\w.-]+")
RESULT_HEAD = "| Date | Test ID | Test Pipeline | Server | Target Board | Mode | Result | Failed runs |"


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


def kind_page(results: list[dict], kind: str) -> str:
    """Return the tables of the page Pytest Results or Pipeline Results: the latest result of each test, then all results."""
    results = sorted((data for data in results if kind_of(data) == kind), key=lambda data: data["job_id"], reverse=True)
    if not results:
        return "There are no results yet."
    name = "Test ID" if kind == "test" else "Pipeline"
    head = [f"| {name} | Target Board | Mode | Result | Failed runs | Date | Server |", "|---|---|---|---|---|---|---|"]

    def line(data: dict) -> str:
        statistics = data["statistics"]
        result, link = "failed" if statistics["failed_runs"] else "passed", f"{data['server']}/{data['job_id']}.md"
        shown = data.get("test_id") or data["pipeline"] if kind == "test" else data["pipeline"]
        return (
            f"| [{shown}]({link}) | {data.get('target_board', data['board'])} | {data.get('fixture_mode') or '-'} | **{result}** "
            f"| {statistics['failed_runs']} of {statistics['runs']} | {date_of(data)} | {data['server']} |"
        )

    latest: dict[tuple[str, str], dict] = {}
    for data in results:
        latest.setdefault((data.get("test_id") or data["pipeline"] if kind == "test" else data["pipeline"], data["board"]), data)
    lines = [f"### Latest Result of Each {name}", "", *head, *(line(latest[key]) for key in sorted(latest)), ""]
    count = f"Latest {ALL_ROWS} of {len(results)}." if len(results) > ALL_ROWS else f"{len(results)} results, the newest first."
    return "\n".join([*lines, "### All Results", "", count, "", *head, *(line(data) for data in results[:ALL_ROWS])])


def names_of(data: dict) -> tuple[str, str]:
    """Return the Test ID and the pipeline, for two columns. A single test has no pipeline, and a pipeline can have no Test ID."""
    test_id, pipeline = data.get("test_id") or "", data["pipeline"]
    return test_id or "-", pipeline if pipeline != test_id else "-"


def row(data: dict) -> str:
    statistics = data["statistics"]
    if not JOB.fullmatch(data["job_id"]) or not JOB.fullmatch(data["server"]):
        raise ValueError("not a name")
    result = "failed" if statistics["failed_runs"] else "passed"
    test_id, pipeline = names_of(data)
    return (
        f"| [{date_of(data)}]({data['server']}/{data['job_id']}.md) | {test_id} | {pipeline} | {data['server']} | {data.get('target_board', data['board'])} | {data.get('fixture_mode') or '-'} "
        f"| **{result}** | {statistics['failed_runs']} of {statistics['runs']} |"
    )


def add_ways_back(results: list[dict], root: Path) -> None:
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
        lines[1:1] = ["", f"{back} · See the [other results of this test](#other-results)"]
        lines += ["", "## Other Results", "", f"The latest results of {test_of(data)[0]}, {data['board']}:", ""]
        lines += ["| Date | Server | Result | Failed runs |", "|---|---|---|---|"]
        for other in same[:SAME]:
            statistics, date = other["statistics"], date_of(other)
            link = f"**{date}, this page**" if other is data else f"[{date}](../{other['server']}/{other['job_id']}.md)"
            result = "failed" if statistics["failed_runs"] else "passed"
            lines.append(f"| {link} | {other['server']} | **{result}** | {statistics['failed_runs']} of {statistics['runs']} |")
        page.write_text("\n".join([*lines, "", back, ""]), encoding="utf-8")


SERVER_TABLES = [  # title, key in server.json, columns
    ("Operating System", "system", ("Item", "Value")),
    ("MCP Server", "software", ("Item", "Value")),
    ("Installed Interfaces", "interfaces", ("Interface", "Target Board", "Through", "Settings", "State")),
    ("Installed Equipment", "equipment", ("Name", "Equipment", "Connected board", "USB ID", "Can do", "State")),
    ("Supported Test IDs", "tests", ("Test ID", "What it checks", "mock", "hil")),
    ("Supported Pipelines", "pipelines", ("Pipeline", "Target Board", "Can run", "From GitHub issues")),
    ("Installed Programs", "programs", ("Used for", "Program", "Version", "State")),
]


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(re.sub(r"[|\n<>`]", " ", str(cell)) for cell in cells) + " |"


def _names(rows: list[list[str]], column: int) -> str:
    return ", ".join(dict.fromkeys(row[column] for row in rows)) or "none"


def version_links(text: str, config: Path = Path("mkdocs.yml")) -> str:
    """Link a version such as "v0.7.0 + 44 commits (506ebdc)" to its release, its changes, and its commit on GitHub."""
    found = re.fullmatch(r"(v\d+(?:\.\d+)+)(?: \+ (\d+) commits \(([0-9a-f]{7,40})\))?", text)
    address = re.search(r"^repo_url: (https://\S+?)/?$", config.read_text(encoding="utf-8"), re.MULTILINE) if config.is_file() else None
    if not found or not address:
        return text
    (tag, count, commit), url = found.groups(), address[1]
    release = f"[{tag}]({url}/releases/tag/{tag})"
    return f"{release} + [{count} commits]({url}/compare/{tag}...{commit}) ([{commit}]({url}/commit/{commit}))" if commit else release


def server_page(data: dict, results: list[dict]) -> str:
    """Return the page of one server, with its latest results."""
    lines = [f"# {data['server']}", "", "Go Back to all [Remote Servers](../remote-server.md)", "", f"Software version **{version_links(data['version'])}**, described on {data['updated']}."]
    for title, key, columns in SERVER_TABLES:
        rows = data[key]
        if key == "software":
            rows = [[name, version_links(value)] for name, value in rows]
        rows = [_row(row) for row in rows]
        if key == "equipment" and data[key] and len(data[key][0]) == 5:  # from version 0.8.0, without the board
            columns = ("Name", "Equipment", "USB ID", "Can do", "State")
        table = [_row(list(columns)), "|" + "---|" * len(columns), *rows] if rows else ["None."]
        lines += ["", f"## {title}", "", *table]
    lines += ["", "## Latest Results", ""]
    own = [data for data in results if data["server"] == lines[0][2:]][:SAME]
    if own:
        lines += [RESULT_HEAD, "|" + "---|" * (RESULT_HEAD.count("|") - 1), *(row(data).replace("](", "](../") for data in own)]
    else:
        lines.append("There are no results yet.")
    return "\n".join(lines) + "\n"


def server_table(servers: dict[str, dict], results: list[dict], root: Path) -> str:
    """Write the page of each server, and return the table of all of them. Results are sorted, the newest first."""
    lines = ["| Server | Version | OS | Target Board | Equipment | Test IDs | Pipelines | Latest result |", "|---|---|---|---|---|---|---|---|"]
    for name in sorted({*servers, *(data["server"] for data in results)}):
        latest = next((date_of(data) for data in results if data["server"] == name), "-")
        try:
            data = servers[name]
            page = server_page(data, results)
            tests = f"{len(data['tests'])} mock, {sum(row[3] == 'Yes' for row in data['tests'])} hil"
            boards, instruments, pipelines = _names(data["interfaces"], 1), _names(data["equipment"], 0), _names(data["pipelines"], 0)
            cells = [version_links(data["version"]), data["system"][0][1], boards, instruments, tests, pipelines, latest]
            (root / RESULTS / name / "server.md").write_text(page, encoding="utf-8")
            lines.append(_row([f"**[{name}]({name}/server.md)**", *cells]))
        except (KeyError, IndexError, TypeError):  # only results, from before servers described themselves
            lines.append(_row([name, "not described", "-", "-", "-", "-", "-", latest]))
    return "\n".join(lines) if len(lines) > 2 else "No server has described itself yet."


def tab(branch: str, results: list[dict], root: Path, servers: dict[str, dict]) -> str:
    """Return one tab with the latest results of a branch, copy its files to root, and add their data to the results."""
    names = [name for name in git("ls-tree", "-r", "--name-only", f"origin/{branch}", f"{RESULTS}/").splitlines()]
    if names:
        files = subprocess.run(["git", "archive", f"origin/{branch}", RESULTS], check=True, stdout=subprocess.PIPE).stdout
        with tarfile.open(fileobj=io.BytesIO(files)) as archive:
            archive.extractall(root, filter="data")
    rows = []
    for name in names:
        if name.endswith(".json"):
            try:
                data = json.loads((root / name).read_text(encoding="utf-8"))
                if name.endswith(f"/{SERVER_FILE}"):
                    if JOB.fullmatch(data["server"]) and name == f"{RESULTS}/{data['server']}/{SERVER_FILE}":
                        servers.setdefault(data["server"], data)  # the newest branch comes first
                    continue
                rows.append((data["job_id"], row(data)))
                if (root / name).with_suffix(".md").is_file():
                    results.append(data)
            except (OSError, ValueError, KeyError, TypeError):
                print(f"{name} is not a report.")
    rows.sort(reverse=True)
    count = f"Latest {ROWS} of {len(rows)} jobs." if len(rows) > ROWS else f"{len(rows)} jobs."
    lines = [count, "", RESULT_HEAD, "|" + "---|" * (RESULT_HEAD.count("|") - 1)]
    lines += [text for _, text in rows[:ROWS]]
    return f'=== "{branch}"\n\n' + "\n".join(f"    {line}" if line else "" for line in lines)


def server_menu(root: Path) -> list[tuple[str, str]]:
    """Return title and page of each server that has described itself, for the menu."""
    return [(page.parent.name, f"tests/{page.parent.name}/server.md") for page in sorted((root / RESULTS).glob("*/server.md"))]


def add_to_menu(config: Path, servers: list[tuple[str, str]]) -> None:
    """Write the servers into mkdocs.yml, below All Servers. An older release has no such entry and stays as it is."""
    text = config.read_text(encoding="utf-8")
    entries = "".join(f"\n          - {title}: {page}" for title, page in servers)
    config.write_text(re.sub(rf"^          - All Servers: {RESULTS.removeprefix('docs/')}/{SERVER_PAGE}$", lambda found: found[0] + entries, text, flags=re.MULTILINE), encoding="utf-8")


def collect(root: Path) -> dict[str, str]:
    """Copy the results of all db branches to docs/tests in root, and return the tables for the pages of the results."""
    results: list[dict] = []
    servers: dict[str, dict] = {}
    tabs = "\n\n".join(tab(branch, results, root, servers) for branch in fetch()) or "There are no results yet."
    add_ways_back(results, root)
    return {"index.md": tabs, SERVER_PAGE: server_table(servers, results, root)} | {name: kind_page(results, kind) for kind, (name, _) in PAGES.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Add the test results of all db branches to the documentation.")
    parser.add_argument("--index", type=Path, default=Path(RESULTS) / "index.md", help="the page that gets the tabs; the pages for tests and pipelines are next to it")
    index = parser.parse_args().index
    Path(RESULTS).mkdir(parents=True, exist_ok=True)
    for name, tables in collect(Path()).items():
        page = (index if name == "index.md" else index.with_name(name)).read_text(encoding="utf-8")
        (Path(RESULTS) / name).write_text(page.replace(MARKER, tables), encoding="utf-8")
    if (config := Path("mkdocs.yml")).is_file():
        add_to_menu(config, server_menu(Path()))


if __name__ == "__main__":
    main()
