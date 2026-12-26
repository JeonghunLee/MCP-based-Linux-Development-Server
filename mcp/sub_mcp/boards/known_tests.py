"""The tests in mcp/pytest, read from their files. It needs no other package, because scripts/list_tests.py uses it too."""

import ast
from pathlib import Path

SINGLE = {"interface": "interfaces", "equipment": "equipments", "tool": "tools", "profiler": "profilers"}


def read_fixtures(folder: Path) -> list[dict]:
    """Return FIXTURE_META of each fixture."""
    return [
        ast.literal_eval(node.value)
        for path in sorted(folder.glob("fixtures/fixture_*.py"))
        for node in ast.parse(path.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign) and node.targets[0].id == "FIXTURE_META"
    ]


def parts_of(marker: dict, fixtures: dict[str, dict]) -> dict:
    """Return FIXTURE_META of a test. A test with a single part names it in its marker and has no fixture, and no hil mode yet."""
    if fixture := marker.get("fixture_id"):
        return fixtures[fixture]
    parts = {kind: [marker[name]] if name in marker else [] for name, kind in SINGLE.items()}
    return parts | {"fixture_id": "", "modes": {"mock": {"enabled": True}, "hil": {"enabled": False}}}


def read_tests(folder: Path) -> list[dict]:
    """Return the ct markers of the tests, and whether they have a hil mode, without running anything."""
    fixtures = {meta["fixture_id"]: meta for meta in read_fixtures(folder)}
    tests = []
    for path in folder.glob("test_cases/test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "ct":
                values = {word.arg: ast.literal_eval(word.value) for word in node.keywords}
                fixture = parts_of(values, fixtures)
                tests.append(values | {"hil": fixture["modes"]["hil"]["enabled"], "instrument": fixture.get("instrument", ""), "board": fixture.get("board", [])})
    return sorted(tests, key=lambda test: test["test_id"])


def group_of(test: dict) -> str:
    return test["test_id"].split("-")[1]


def hil_text(test: dict) -> str:
    if not test["hil"]:
        return "Not yet"
    if "wiring" in test:
        return f"Needs wires: {test['wiring']}"
    return f"Drives {test['outputs']}" if "outputs" in test else "**Yes**"
