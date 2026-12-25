"""The lists in the form "Test Request" have exactly the pipelines and tests that exist."""

import os
import re
import subprocess
import sys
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


def title_of(title, pipeline="hello", test_id="CT-UART-001", mode="mock", runs="10"):
    body = f"### Pipeline\r\n\r\n{pipeline}\r\n\r\n### Test ID\r\n\r\n{test_id}\r\n\r\n### Fixture Mode\r\n\r\n{mode}\r\n\r\n### Number of runs\r\n\r\n{runs}\r\n"
    environment = {**os.environ, "TITLE": title, "BODY": body}
    command = [sys.executable, str(ROOT / "scripts" / "issue_title.py")]
    return subprocess.run(command, env=environment, capture_output=True, text=True, check=True).stdout.strip().split("\n")


def test_title_and_labels_show_the_choices():
    title, labels = "[TEST-REQUEST] hello / CT-UART-001 / mock / 10 runs", "id:CT-UART-001,mode:mock,repeat:10"
    assert title_of("[TEST-REQUEST] ") == [title, labels]
    assert title_of("[TEST-REQUEST] fails  sometimes") == [f"{title}: fails sometimes", labels]
    everything = title_of("[TEST-REQUEST]", test_id="All tests of the pipeline", mode="hil", runs="1")
    assert everything == ["[TEST-REQUEST] hello / all tests / hil / 1 run", "mode:hil,repeat:1"]
    assert title_of("[TEST-REQUEST]", pipeline="$(touch x)") == [""]  # not a choice of the form
    assert title_of("[TEST-REQUEST]", mode="mock,test:repeat") == [""]
