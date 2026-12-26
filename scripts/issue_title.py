"""Print a short title and labels for an issue of the form "Test Request": the title says what to test, the labels how.

    [TEST-REQUEST] CT-UART-001: fails sometimes
    id:CT-UART-001,mode:mock,repeat:10,interval:5,server:Server-JH

.github/workflows/issue_title.yml runs it. Anyone can write an issue, so only the choices of the form are taken over.
"""

import os
import re
from pathlib import Path

PREFIX = "[TEST-REQUEST]"
FORM = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE" / "test_request.yml"
QUESTIONS = ("Server", "What to run", "Test ID", "Fixture Mode", "Number of runs", "Pause between runs (seconds)")
ANY_SERVER = "Any server"
ALL_TESTS = "All tests"
ONLY_TESTS = "Only tests"  # a single job, not a pipeline


def choices(form: str, question: str) -> list[str]:
    entry = re.search(rf"^      label: {re.escape(question)}\n(.*?)(?=^  - type:|\Z)", form, re.MULTILINE | re.DOTALL)
    return re.findall(r"^        - (.+)$", entry[1], re.MULTILINE) if entry else []


def describe(title: str, body: str, form: str) -> tuple[str, list[str]]:
    """Return the title and the labels, or nothing if the issue was not written with the form.

    The labels start nothing: the issue runner needs test:repeat, which only a maintainer adds.
    """
    values = []
    for question in QUESTIONS:
        answer = re.search(rf"^### {re.escape(question)}\s*\n+(.+)$", body.replace("\r\n", "\n"), re.MULTILINE)
        if not answer or answer[1].strip() not in choices(form, question):
            return "", []
        values.append(answer[1].strip())
    server, pipeline, test_id, mode, runs, pause = values
    if pipeline == ONLY_TESTS:
        name, labels = (test_id, [f"id:{test_id}"]) if test_id != ALL_TESTS else ("all tests", ["id:CT-*"])
    else:
        name, labels = pipeline, [f"pipeline:{pipeline}"] + ([f"id:{test_id}"] if test_id != ALL_TESTS else [])
    labels += [f"mode:{mode}", f"repeat:{runs}"] + ([f"interval:{pause}"] if pause != "0" else [])
    labels += [f"server:{server}"] if server != ANY_SERVER else []
    own = " ".join(title.removeprefix(PREFIX).split())
    return (f"{PREFIX} {name}" + (f": {own}" if own else ""))[:250], labels


if __name__ == "__main__":
    new_title, new_labels = describe(os.environ["TITLE"], os.environ["BODY"], FORM.read_text(encoding="utf-8"))
    print(new_title, ",".join(new_labels), sep="\n")
