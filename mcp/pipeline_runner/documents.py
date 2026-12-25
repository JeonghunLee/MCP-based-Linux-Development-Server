"""lnxdev-report: turn the report of a job into one HTML or Word file, with the pictures in it, by means of Pandoc.

    lnxdev-report install             # once: downloads Pandoc into mcp/tools
    lnxdev-report html                # the latest job
    lnxdev-report docx 20260115-100000-ct
"""

import argparse
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import load_result_dir, load_tools_dir
from main_mcp.process_name import show_command
from pipeline_runner.github import unpack

FORMATS = ("html", "docx")
VERSION = "3.8.3"
URL = "https://github.com/jgm/pandoc/releases/download"
CHECKSUMS = {
    "amd64": "c224fab89f827d3623380ecb7c1078c163c769c849a14ac27e8d3bfbb914c9b4",
    "arm64": "166a5a37387eb10bd4c4f242a8109beef755ac1e8d4eb039c6b5ebd1d918d8d7",
}
SECONDS = 120
# Text in logs and summaries is never HTML: show it as it is instead of passing it on.
FILTER = """
function RawBlock(block) return pandoc.CodeBlock(block.text) end
function RawInline(inline) return pandoc.Code(inline.text) end
"""
STYLE = """
body { max-width: 75rem; margin: 2rem auto; padding: 0 1rem; font: 16px/1.5 system-ui, sans-serif; color: #212529; background: #fff }
table { border-collapse: collapse; margin: 1rem 0; display: block; overflow-x: auto }
th, td { border: 1px solid #ced4da; padding: .3rem .6rem; text-align: left; vertical-align: top }
th { background: #f1f3f5 }
img { max-width: 100%; height: auto }
code { background: #f1f3f5; padding: .1rem .3rem; overflow-wrap: anywhere }
"""


def install() -> Path:
    machine = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    if machine not in CHECKSUMS:
        raise ToolError(f"There is no Pandoc for {machine}. Install it with the package manager.")
    with urllib.request.urlopen(f"{URL}/{VERSION}/pandoc-{VERSION}-linux-{machine}.tar.gz", timeout=60) as response:
        data = response.read()
    return unpack(data, CHECKSUMS[machine], load_tools_dir(), "pandoc", f"pandoc-{VERSION}/bin/pandoc")


def find_pandoc() -> str:
    try:
        own = load_tools_dir() / "pandoc"
    except ToolError:
        own = None
    if own is not None and own.is_file():
        return str(own)
    if program := shutil.which("pandoc"):
        return program
    raise ToolError("Pandoc is missing. Install it with: lnxdev-report install")


def convert(job: Path, kind: str) -> Path:
    """Write report.html or report.docx next to report.md of a job."""
    source, target = job / "report.md", job / f"report.{kind}"
    if not source.is_file():
        raise ToolError(f"{job} has no report.md.")
    with tempfile.TemporaryDirectory(prefix="report-") as folder:
        style, new = Path(folder) / "style.css", Path(folder) / target.name
        only_text = Path(folder) / "only_text.lua"
        style.write_text(STYLE, encoding="utf-8")
        only_text.write_text(FILTER, encoding="utf-8")
        command = [find_pandoc(), "--from=gfm", f"--lua-filter={only_text}", f"--output={new}", "--standalone"]
        command += [f"--metadata=pagetitle:{job.name}"]
        command += ["--embed-resources", f"--css={style}"] if kind == "html" else []
        try:
            process = subprocess.run([*command, "report.md"], cwd=job, capture_output=True, text=True, timeout=SECONDS)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ToolError(f"Pandoc failed: {exc}") from exc
        if process.returncode:
            raise ToolError(f"Pandoc failed: {process.stderr.strip()[-500:]}")
        shutil.copyfile(new, target)
    return target


def find_job(name: str | None) -> Path:
    results = load_result_dir()
    if results is None:
        raise ToolError("result_dir is not set in server.toml, so no reports are kept.")
    if name:
        if not re.fullmatch(r"[\w.-]+", name) or not (results / name).is_dir():
            raise ToolError(f"There is no job {name} in {results}.")
        return results / name
    jobs = sorted(path.parent for path in results.glob("[0-9]*-*/report.md"))
    if not jobs:
        raise ToolError(f"There is no report in {results}.")
    return jobs[-1]


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-report", description="Turn the report of a job into one HTML or Word file.")
    parser.add_argument("action", choices=[*FORMATS, "install"], help="the format, or install to download Pandoc into mcp/tools")
    parser.add_argument("job", nargs="?", help="the name of the folder in result/; without it, the latest job")
    arguments = parser.parse_args()
    show_command()
    try:
        print(install() if arguments.action == "install" else convert(find_job(arguments.job), arguments.action))
        return 0
    except (ToolError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
