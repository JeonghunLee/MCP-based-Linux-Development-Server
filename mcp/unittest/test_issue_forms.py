"""The lists in the form "Test Request" have exactly the pipelines and tests that exist."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "test_request.yml"

pytestmark = pytest.mark.skipif(not FORM.exists(), reason="only in the repository")


def options(name):
    text = FORM.read_text(encoding="utf-8")
    entry = re.search(rf"^    id: {name}\n(.*?)(?=^  - type:|\Z)", text, re.MULTILINE | re.DOTALL)[1]
    return re.findall(r"^        - (.+)$", entry, re.MULTILINE)


def test_only_supported_tests_can_be_selected():
    cases = (ROOT / "mcp" / "pytest" / "test_cases").glob("test_*.py")
    tests = {name for path in cases for name in re.findall(r'test_id="([^"]+)"', path.read_text(encoding="utf-8"))}
    assert options("test_id")[0] == "All tests of the pipeline" and set(options("test_id")[1:]) == tests
    assert all(f"| {name} |" in FORM.read_text(encoding="utf-8") for name in tests)


def test_only_existing_pipelines_can_be_selected():
    folders = {path.parent.name for path in (ROOT / "mcp" / "pipeline_runner").glob("*/*.toml")}
    assert set(options("pipeline")) == folders
