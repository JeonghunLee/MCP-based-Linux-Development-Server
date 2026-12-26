"""The tests in mcp/pytest, read from their files. It needs no other package, because scripts/list_tests.py uses it too."""

import ast
from pathlib import Path


def read_fixtures(folder: Path) -> list[dict]:
    """Return FIXTURE_META of each fixture."""
    return [
        ast.literal_eval(node.value)
        for path in sorted(folder.glob("fixtures/fixture_*.py"))
        for node in ast.parse(path.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign) and node.targets[0].id == "FIXTURE_META"
    ]


def read_tests(folder: Path) -> list[dict]:
    """Return the ct markers of the tests, and whether their fixture has a hil mode, without running anything."""
    fixtures = {meta["fixture_id"]: meta for meta in read_fixtures(folder)}
    tests = []
    for path in folder.glob("test_cases/test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "ct":
                values = {word.arg: ast.literal_eval(word.value) for word in node.keywords}
                fixture = fixtures[values["fixture_id"]]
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
