"""The lists in the form "Test Request" have exactly the pipelines and tests that exist."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "test_request.yml"

pytestmark = pytest.mark.skipif(not FORM.exists(), reason="only in the repository")


def test_lists_have_exactly_what_exists():
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "list_tests.py"), "--check"], capture_output=True, text=True)
    assert result.returncode == 0, f"{result.stdout}{result.stderr}Run: python scripts/list_tests.py"
    form = FORM.read_text(encoding="utf-8")
    for option in ("- ct", "- hello", "- CT-UART-001", "- CT-FTDI-*", "- CT-FTDI-016", "- CT-DIGILENT-028"):
        assert f"        {option}\n" in form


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
    group = title_of("[TEST-REQUEST]", pipeline="ct", test_id="CT-FTDI-*")
    assert group == ["[TEST-REQUEST] ct / CT-FTDI-* / mock / 10 runs", "id:CT-FTDI-*,mode:mock,repeat:10"]
    assert title_of("[TEST-REQUEST]", pipeline="$(touch x)") == [""]  # not a choice of the form
    assert title_of("[TEST-REQUEST]", mode="mock,test:repeat") == [""]
