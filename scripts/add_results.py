"""Add the test results of all db branches (db_result_00, db_result_01, ...) to docs/tests, before MkDocs builds the site.

    python scripts/add_results.py            # GitHub Actions does this; to look at it on your computer, use a second clone
    python scripts/add_results.py --index docs/tests/index.md

The servers write these branches with mcp/pipeline_runner/db_branch.py. It uses only the standard library, because the
site can be built from an older release that does not have this file.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

RESULTS = "docs/tests"
MARKER = "<!-- result-tabs -->"
ROWS = 50  # in each tab
JOB = re.compile(r"[\w.-]+")


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout


def fetch() -> list[str]:
    """Return the db branches, the newest first."""
    heads = git("ls-remote", "--heads", "origin", "refs/heads/db_result_*")
    numbers = sorted(re.findall(r"refs/heads/db_result_(\d{2,})$", heads, re.MULTILINE), key=int, reverse=True)
    for number in numbers:
        git("fetch", "--quiet", "--depth=1", "origin", f"+refs/heads/db_result_{number}:refs/remotes/origin/db_result_{number}")
    return [f"db_result_{number}" for number in numbers]


def row(data: dict) -> str:
    statistics, day = data["statistics"], data["job_id"]
    if not JOB.fullmatch(data["job_id"]) or not JOB.fullmatch(data["server"]):
        raise ValueError("not a name")
    result = "failed" if statistics["failed_runs"] else "passed"
    date = f"{day[:4]}-{day[4:6]}-{day[6:8]} {day[9:11]}:{day[11:13]}"
    return (
        f"| {date} | [{data['pipeline']}]({data['server']}/{data['job_id']}.md) | {data['server']} | {data['board']} "
        f"| **{result}** | {statistics['failed_runs']} of {statistics['runs']} |"
    )


def tab(branch: str) -> str:
    """Return one tab with the latest results of a branch, and take over its files."""
    names = [name for name in git("ls-tree", "-r", "--name-only", f"origin/{branch}", f"{RESULTS}/").splitlines()]
    if names:
        git("checkout", f"origin/{branch}", "--", RESULTS)
    rows = []
    for name in names:
        if name.endswith(".json"):
            try:
                data = json.loads(Path(name).read_text(encoding="utf-8"))
                rows.append((data["job_id"], row(data)))
            except (OSError, ValueError, KeyError, TypeError):
                print(f"{name} is not a report.")
    rows.sort(reverse=True)
    count = f"Latest {ROWS} of {len(rows)} jobs." if len(rows) > ROWS else f"{len(rows)} jobs."
    lines = [count, "", "| Date | Pipeline | Server | Board | Result | Failed runs |", "|---|---|---|---|---|---|"]
    lines += [text for _, text in rows[:ROWS]]
    return f'=== "{branch}"\n\n' + "\n".join(f"    {line}" if line else "" for line in lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Add the test results of all db branches to the documentation.")
    parser.add_argument("--index", type=Path, default=Path(RESULTS) / "index.md", help="the page that gets the tabs")
    page = parser.parse_args().index.read_text(encoding="utf-8")
    tabs = "\n\n".join(tab(branch) for branch in fetch()) or "There are no results yet."
    target = Path(RESULTS) / "index.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page.replace(MARKER, tabs), encoding="utf-8")


if __name__ == "__main__":
    main()
