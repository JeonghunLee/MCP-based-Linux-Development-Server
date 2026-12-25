"""Print a title for an issue of the form "Test Request", so that the list of issues shows what each one asks for.

    [TEST-REQUEST] hello / CT-UART-001 / mock: fails sometimes

.github/workflows/issue_title.yml runs it. Anyone can write an issue, so only the choices of the form are taken over.
"""

import os
import re
from pathlib import Path

PREFIX = "[TEST-REQUEST]"
FORM = Path(__file__).resolve().parents[1] / ".github" / "ISSUE_TEMPLATE" / "test_request.yml"
QUESTIONS = ("Pipeline", "Test ID", "Fixture Mode")
SHORT = {"All tests of the pipeline": "all tests"}


def choices(form: str, question: str) -> list[str]:
    entry = re.search(rf"^      label: {question}\n(.*?)(?=^  - type:|\Z)", form, re.MULTILINE | re.DOTALL)
    return re.findall(r"^        - (.+)$", entry[1], re.MULTILINE) if entry else []


def new_title(title: str, body: str, form: str) -> str:
    """Return the title, or "" if the issue was not written with the form."""
    values = []
    for question in QUESTIONS:
        answer = re.search(rf"^### {question}\s*\n+(.+)$", body.replace("\r\n", "\n"), re.MULTILINE)
        if not answer or answer[1].strip() not in choices(form, question):
            return ""
        values.append(SHORT.get(answer[1].strip(), answer[1].strip()))
    own = " ".join(title.removeprefix(PREFIX).split())
    return f"{PREFIX} {' / '.join(values)}" + (f": {own}" if own else "")


if __name__ == "__main__":
    print(new_title(os.environ["TITLE"], os.environ["BODY"], FORM.read_text(encoding="utf-8"))[:250])
