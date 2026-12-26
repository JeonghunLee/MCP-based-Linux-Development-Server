"""Check that the documents agree with the source: people and AI agents work from them.

    python scripts/check_docs.py

It finds commands, MCP tools, modules, scripts, and pipelines that do not exist or are missing, wrong numbers of tests,
old names, and links with another name than the menu.
"""

import ast
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_WORDS = {"Set Up": "Setup", "Set up": "Setup, or Create", "Supported Tests": "Pytest", "Repeat Tests]": "Repeat with GitHub Issues]"}
MENU_NAMES = {"Pipeline": "Pipeline Runner", "Workspace": "Check Workspace", "Profiling": "Profiler"}  # or in small letters


def read(path: str | Path) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def tools() -> set[str]:
    """Return the names of the MCP tools in the source."""
    functions = [node for node in ast.walk(ast.parse(read("mcp/main_mcp/server.py"))) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]
    return {node.name for node in functions if any(ast.unparse(entry).startswith("mcp.tool") for entry in node.decorator_list)}


def missing() -> list[str]:
    """Return the modules, scripts, commands, and pipelines without a line in the documents, and wrong numbers of tests."""
    structure, pipelines = read("docs/source-structure.md"), read("docs/tools/pipeline.md")
    found = [f"docs/source-structure.md: {path.relative_to(ROOT).as_posix()} is missing"
             for folder in ("mcp/main_mcp", "mcp/sub_mcp", "mcp/pipeline_runner", "scripts") for path in sorted((ROOT / folder).rglob("*"))
             if path.suffix in (".py", ".sh") and not path.name.startswith("__") and path.stem != path.parent.name and f"{path.name}`" not in structure]
    commands = tomllib.loads(read("pyproject.toml"))["project"]["scripts"]
    found += [f"docs/source-structure.md: the command {name} is missing" for name in commands if f"`{name}`" not in structure]
    found += [f"docs/tools/pipeline.md: the pipeline {path.stem} is missing" for path in sorted((ROOT / "mcp/pipeline_runner").glob("*/*.toml"))
              if path.stem == path.parent.name and not re.search(rf"^\| \**`{path.stem}`\** \|", pipelines, re.MULTILINE)]
    source = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "mcp/pytest/test_cases").rglob("*.py"))
    tests = Counter(name.split("-")[1] for name in set(re.findall(r'test_id="(CT-[A-Z0-9]+-\d+)"', source)))
    for path in sorted((ROOT / "docs").rglob("*.md")):
        for number, line in enumerate(read(path).split("\n"), 1):
            for group, count in re.findall(r"`CT-([A-Z0-9]+)-\*`.*?\b\d+ of (\d+) (?:tests|passed)", line):
                if int(count) != tests[group]:
                    found.append(f"{path.relative_to(ROOT).as_posix()}:{number}: there are {tests[group]} tests CT-{group}-*, not {count}")
    return found


def problems() -> list[str]:
    commands, found = set(tomllib.loads(read("pyproject.toml"))["project"]["scripts"]), []
    pages = [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "mcp").rglob("*.md")]
    for path in sorted(pages):
        for number, line in enumerate(read(path).split("\n"), 1):
            where = f"{path.relative_to(ROOT).as_posix()}:{number}:"
            for name in re.findall(r"(?<!share/)(?<!config/)\blnxdev-[a-z][a-z_-]*[a-z]", line):
                if name not in commands and not name.startswith("lnxdev-sub_mcp"):
                    found.append(f"{where} the command {name} does not exist")
            found += [f"{where} write {new} instead of {word}" for word, new in OLD_WORDS.items() if word in line and "RULE_" not in where]
            found += [f"{where} the menu says {new}, not {name}" for name, new in MENU_NAMES.items() if f"[{name}](" in line]
    listed = set(re.findall(r"^\|[^|]*\| `([a-z_]+)` \|", read("docs/tools/overview.md"), re.MULTILINE))
    found += [f"docs/tools/overview.md: the tool {name} is missing" for name in sorted(tools() - listed)]
    found += [f"docs/tools/overview.md: the tool {name} does not exist" for name in sorted(listed - tools())]
    names = read("docs/workspace.md")
    return found + missing() + [f"docs/workspace.md: the command {name} is missing in Process Names" for name in sorted(commands) if f"| [`{name}`](" not in names.replace("**", "")]


if __name__ == "__main__":
    errors = problems()
    print("\n".join(errors) or "The documents agree with the source.")
    sys.exit(bool(errors))
