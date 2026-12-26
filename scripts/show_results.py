"""Hook of MkDocs: "mkdocs serve" also shows the test results of the db branches.

It reads them from GitHub into a temporary folder, so docs/ stays as it is, and reads them again when there are new
ones. "mkdocs build" does nothing here: GitHub Actions adds the results with add_results.py.
"""

import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from mkdocs.structure.files import File

sys.path.insert(0, str(Path(__file__).parent))
from add_results import MARKER, PARTS, SERVER_PAGE, collect, fill, git, server_menu  # noqa: E402

SECONDS = 120  # between two looks at GitHub

folder: tempfile.TemporaryDirectory | None = None
newer: list[tuple[tempfile.TemporaryDirectory, dict]] = []  # results that the next build takes
shown = ""  # the commits of the db branches that were read last
stopped = threading.Event()
tables: dict[str, str | dict[str, str]] = {}


def read() -> bool:
    """Read the results if the db branches have changed, and keep them for the next build."""
    global shown
    commits = git("ls-remote", "--heads", "origin", "refs/heads/db_result_*")
    if commits == shown:
        return False
    place = tempfile.TemporaryDirectory(prefix="mkdocs-results-", ignore_cleanup_errors=True)
    newer.append((place, collect(Path(place.name))))
    shown = commits
    return True


def on_startup(command: str, dirty: bool) -> None:
    if command != "serve":
        return
    try:
        read()
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"No test results: GitHub cannot be reached ({exc}).", file=sys.stderr)


def on_serve(server, config, builder):
    """Look for new results in the background. A change of the watched file builds the pages again."""
    signal = tempfile.TemporaryDirectory(prefix="mkdocs-signal-", ignore_cleanup_errors=True)
    server.watch(signal.name)

    def look() -> None:
        while not stopped.wait(SECONDS):
            try:
                if read():
                    (Path(signal.name) / "new").write_text(shown, encoding="utf-8")
            except (OSError, subprocess.CalledProcessError):
                pass  # the next look may reach GitHub

    threading.Thread(target=look, daemon=True).start()
    return server


def on_shutdown() -> None:
    stopped.set()


def on_config(config):
    """Take the newest results, and add the servers to the menu, below All Servers."""
    global folder
    while newer:  # only here, so that a build never sees two states
        folder, found = newer.pop(0)
        tables.clear()
        tables.update(found)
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
