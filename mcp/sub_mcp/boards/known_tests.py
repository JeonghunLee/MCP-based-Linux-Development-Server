"""The tests in mcp/pytest, read from their files. It needs no other package, because scripts/list_tests.py uses it too."""

import ast
from pathlib import Path


def read_tests(folder: Path) -> list[dict]:
    """Return the ct markers of the tests, and whether their fixture has a hil mode, without running anything."""
    tests, modes = [], {}
    for path in folder.glob("fixtures/fixture_*.py"):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and node.targets[0].id == "FIXTURE_META":
                meta = ast.literal_eval(node.value)
                modes[meta["fixture_id"]] = meta["modes"]["hil"]["enabled"]
    for path in folder.glob("test_cases/test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "ct":
                values = {word.arg: ast.literal_eval(word.value) for word in node.keywords}
                tests.append(values | {"hil": modes[values["fixture_id"]]})
    return sorted(tests, key=lambda test: test["test_id"])


def group_of(test: dict) -> str:
    return test["test_id"].split("-")[1]


def hil_text(test: dict) -> str:
    if not test["hil"]:
        return "Not yet"
    if "wiring" in test:
        return f"Needs wires: {test['wiring']}"
    return f"Drives {test['outputs']}" if "outputs" in test else "**Yes**"
