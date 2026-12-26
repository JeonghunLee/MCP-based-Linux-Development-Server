"""Hook of MkDocs: "mkdocs serve" also shows the test results of the db branches.

It reads them from GitHub once, at the start, into a temporary folder, so docs/ stays as it is. "mkdocs build" does
nothing here: GitHub Actions adds the results with add_results.py.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from mkdocs.structure.files import File

sys.path.insert(0, str(Path(__file__).parent))
from add_results import MARKER, PARTS, SERVER_PAGE, collect, fill, server_menu  # noqa: E402

folder: tempfile.TemporaryDirectory | None = None
tables: dict[str, str | dict[str, str]] = {}


def on_startup(command: str, dirty: bool) -> None:
    global folder
    if command != "serve":
        return
    folder = tempfile.TemporaryDirectory(prefix="mkdocs-results-", ignore_cleanup_errors=True)
    try:
        tables.update(collect(Path(folder.name)))
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"No test results: GitHub cannot be reached ({exc}).", file=sys.stderr)


def on_config(config):
    """Add the servers to the menu, below All Servers."""
    servers = server_menu(Path(folder.name)) if tables else []

    def add(entries: list) -> None:
        for entry in list(entries):
            for value in entry.values() if isinstance(entry, dict) else ():
                if isinstance(value, list):
                    add(value)
                elif value == f"tests/{SERVER_PAGE}" and len(entries) == 1:  # not twice after a reload
                    entries += [{title: page} for title, page in servers]

    add(config.nav or [])
    return config


def on_files(files, config):
    if tables:
        docs = Path(folder.name) / "docs"
        for path in sorted(docs.rglob("*")):
            name = path.relative_to(docs).as_posix()
            if path.is_file() and not files.get_file_from_path(name):
                files.append(File.generated(config, name, abs_src_path=str(path)))
    return files


def on_page_markdown(markdown: str, page, **_) -> str:
    folder_name, _, name = page.file.src_uri.rpartition("/")
    if folder_name != "tests" or not any(marker in markdown for marker in (MARKER, *(f"<!-- {part} -->" for part in PARTS))):
        return markdown
    missing = "The results are shown on the website, and by `mkdocs serve` when GitHub can be reached."
    return fill(markdown, tables[name]) if name in tables else fill(fill(markdown, missing), dict.fromkeys(PARTS, missing))
