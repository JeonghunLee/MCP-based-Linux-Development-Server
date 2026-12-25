"""Print a title and labels for an issue of the form "Test Request", so that the list of issues shows what it asks for.

    [TEST-REQUEST] hello / CT-UART-001 / mock / 10 runs: fails sometimes
    id:CT-UART-001,mode:mock,repeat:10

.github/workflows/issue_title.yml runs it. Anyone can write an issue, so only the choices of the form are taken over.
"""

import os
import re
from pathlib import Path

PREFIX = "[TEST-REQUEST]"
FORM = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE" / "test_request.yml"
QUESTIONS = ("Pipeline", "Test ID", "Fixture Mode", "Number of runs")
SHORT = {"All tests of the pipeline": "all tests"}


def choices(form: str, question: str) -> list[str]:
    entry = re.search(rf"^      label: {question}\n(.*?)(?=^  - type:|\Z)", form, re.MULTILINE | re.DOTALL)
    return re.findall(r"^        - (.+)$", entry[1], re.MULTILINE) if entry else []


def describe(title: str, body: str, form: str) -> tuple[str, list[str]]:
    """Return the title and the labels, or nothing if the issue was not written with the form.

    The labels start nothing: the issue runner needs test:repeat and pipeline:<name>, which only a maintainer adds.
    """
    values = []
    for question in QUESTIONS:
        answer = re.search(rf"^### {question}\s*\n+(.+)$", body.replace("\r\n", "\n"), re.MULTILINE)
        if not answer or answer[1].strip() not in choices(form, question):
            return "", []
        values.append(answer[1].strip())
    _, test_id, mode, runs = values
    labels = ([] if test_id in SHORT else [f"id:{test_id}"]) + [f"mode:{mode}", f"repeat:{runs}"]
    values = [SHORT.get(value, value) for value in values[:3]] + [f"{runs} run{'s' if runs != '1' else ''}"]
    own = " ".join(title.removeprefix(PREFIX).split())
    return (f"{PREFIX} {' / '.join(values)}" + (f": {own}" if own else ""))[:250], labels


if __name__ == "__main__":
    new_title, new_labels = describe(os.environ["TITLE"], os.environ["BODY"], FORM.read_text(encoding="utf-8"))
    print(new_title, ",".join(new_labels), sep="\n")
