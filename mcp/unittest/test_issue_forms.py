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
    for option in ("- Only tests", "- hello", "- CT-UART-001", "- CT-FTDI-*", "- CT-FTDI-016", "- CT-DIGILENT-028"):
        assert f"        {option}\n" in form
    assert "label: Pipeline ID\n" in form and "| Board-ESP32 | Builds the test firmware" in form


def title_of(title, pipeline="hello", test_id="CT-UART-001", mode="mock", runs="10", pause="0", server="Any server"):
    body = f"### Server\r\n\r\n{server}\r\n\r\n### Pipeline ID\r\n\r\n{pipeline}\r\n\r\n### Test ID\r\n\r\n{test_id}\r\n\r\n### Fixture Mode\r\n\r\n{mode}\r\n\r\n### Number of runs\r\n\r\n{runs}\r\n\r\n### Pause between runs (seconds)\r\n\r\n{pause}\r\n"
    environment = {**os.environ, "TITLE": title, "BODY": body}
    command = [sys.executable, str(ROOT / "scripts" / "issue_title.py")]
    return subprocess.run(command, env=environment, capture_output=True, text=True, check=True).stdout.strip().split("\n")


def test_title_and_labels_show_the_choices():
    title, labels = "[TEST-REQUEST] hello", "pipeline:hello,id:CT-UART-001,mode:mock,repeat:10"
    assert title_of("[TEST-REQUEST] ") == [title, labels]
    assert title_of("[TEST-REQUEST] ", pause="5") == [title, labels + ",interval:5"]
    assert title_of("[TEST-REQUEST] fails  sometimes") == [f"{title}: fails sometimes", labels]
    assert title_of("[TEST-REQUEST] ", server="Server-JH") == [title, labels + ",server:Server-JH"]
    assert title_of("[TEST-REQUEST] ", server="unknown") == [""]
    everything = title_of("[TEST-REQUEST]", test_id="All tests", mode="hil", runs="1")
    assert everything == ["[TEST-REQUEST] hello", "pipeline:hello,mode:hil,repeat:1"]
    group = title_of("[TEST-REQUEST]", pipeline="Only tests", test_id="CT-FTDI-*")
    assert group == ["[TEST-REQUEST] CT-FTDI-*", "id:CT-FTDI-*,mode:mock,repeat:10"]
    everything = title_of("[TEST-REQUEST]", pipeline="Only tests", test_id="All tests")
    assert everything == ["[TEST-REQUEST] all tests", "id:CT-*,mode:mock,repeat:10"]
    assert title_of("[TEST-REQUEST]", pipeline="$(touch x)") == [""]  # not a choice of the form
    assert title_of("[TEST-REQUEST]", mode="mock,test:repeat") == [""]
