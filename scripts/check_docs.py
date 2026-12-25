"""Check that the documents agree with the source: people and AI agents work from them.

    python scripts/check_docs.py

It finds commands and MCP tools that do not exist or are missing, old names, and links with another name than the menu.
"""

import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_COMMAND = re.compile(r"\blinux-dev(?:-[a-z-]*[a-z])?\b")
OLD_WORDS = {"Set Up": "Setup", "Set up": "Setup, or Create", "Supported Tests": "Pytest", "Repeat Tests]": "Repeat with GitHub Issues]"}
MENU_NAMES = {"Pipeline": "Pipeline Runner", "Workspace": "Check the Workspace", "Profiling": "Profiler"}  # or in small letters


def read(path: str | Path) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def tools() -> set[str]:
    """Return the names of the MCP tools in the source."""
    functions = [node for node in ast.walk(ast.parse(read("mcp/main_mcp/server.py"))) if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]
    return {node.name for node in functions if any(ast.unparse(entry).startswith("mcp.tool") for entry in node.decorator_list)}


def problems() -> list[str]:
    commands, found = set(tomllib.loads(read("pyproject.toml"))["project"]["scripts"]), []
    pages = [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "mcp").rglob("*.md")]
    for path in sorted(pages):
        for number, line in enumerate(read(path).split("\n"), 1):
            where = f"{path.relative_to(ROOT).as_posix()}:{number}:"
            for name in re.findall(r"(?<!share/)(?<!config/)\blnxdev-[a-z][a-z_-]*[a-z]", line):
                if name not in commands and not name.startswith("lnxdev-sub_mcp"):
                    found.append(f"{where} the command {name} does not exist")
            if (old := OLD_COMMAND.search(line)) and "old name" not in line:
                found.append(f"{where} {old[0]} is an old name, use {old[0].replace('linux-dev', 'lnxdev')}")
            found += [f"{where} write {new} instead of {word}" for word, new in OLD_WORDS.items() if word in line and "RULE_" not in where]
            found += [f"{where} the menu says {new}, not {name}" for name, new in MENU_NAMES.items() if f"[{name}](" in line]
    listed = set(re.findall(r"^\|[^|]*\| `([a-z_]+)` \|", read("docs/tools/overview.md"), re.MULTILINE))
    found += [f"docs/tools/overview.md: the tool {name} is missing" for name in sorted(tools() - listed)]
    found += [f"docs/tools/overview.md: the tool {name} does not exist" for name in sorted(listed - tools())]
    names = read("docs/workspace.md")
    return found + [f"docs/workspace.md: the command {name} is missing in Names" for name in sorted(commands) if f"| `{name}` |" not in names.replace("**", "")]


if __name__ == "__main__":
    errors = problems()
    print("\n".join(errors) or "The documents agree with the source.")
    sys.exit(bool(errors))
