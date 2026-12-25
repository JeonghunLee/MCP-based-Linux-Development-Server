"""Results of single tests in the reports, the times of a request, and HTML and Word files."""

import json
import os
import shutil
import zipfile
from datetime import datetime, timedelta

import pytest

from main_mcp.config import ToolError
from pipeline_runner import documents
from pipeline_runner.issues import Times, _moment
from pipeline_runner.pipeline import PipelineReport, StepReport
from pipeline_runner.results import ResultFolder
from pipeline_runner.test_results import read_tests

JUNIT = """<testsuites><testsuite name="s">
<testcase classname="uart" name="echo[a|b]" time="0.5"/>
<testcase classname="uart" name="slow" time="1"><failure message="x">secret text</failure></testcase>
<testcase name="other"><skipped/></testcase></testsuite></testsuites>"""


def ct(folder, name, status="PASS", **values):
    data = {
        "test_id": name, "status": status, "mode": "hil", "seconds": 0.25, "metrics": values, "statistics": {"text": "a", "bad": None},
        "sub_tests": [{"name": "Channel A", "status": status, "capture": f"{name}-1.svg"}, {"name": "B", "status": status}],
    }  # fmt: skip
    (folder / "test" / f"{name}.json").write_text(json.dumps(data))
    (folder / "test" / f"{name}-1.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><path d="M0 0H9"/></svg>')


@pytest.fixture
def job(tmp_path):
    results = ResultFolder("ct", tmp_path / "result", None, "HIL ft2232")
    for number, status in enumerate(("PASS", "FAIL", "PASS")):
        folder = results.add_run()
        (folder / "test").mkdir()
        ct(folder, "CT-FTDI-002", rate=5)
        ct(folder, "CT-FTDI-004", status, latency=1.5 + number)
        if number == 2:
            (folder / "test" / "unit.xml").write_text(JUNIT)
            (folder / "test" / "broken.xml").write_text("<a>")
            (folder / "test" / "broken.json").write_text("{}")
        steps = [StepReport("test", "tests", "passed" if status == "PASS" else "failed", 1)]
        results.finish_run(folder, PipelineReport(1, "ct", "/p", str(folder), True, status == "PASS", steps))
    return results


def test_tests_of_all_runs(job):
    page = (job.path / "report.md").read_text()
    assert "5 tests, **2 of them failed**." in page
    assert "| CT-FTDI-004 | hil | 2 | **1** | 0 | 0.25 | latency = 1.5 to 3.5 |" in page
    assert "| CT-FTDI-002 | hil | 3 | 0 | 0 | 0.25 | rate = 5 |" in page
    assert page.index("| CT-FTDI-004 |") < page.index("| CT-FTDI-002 |")  # the failed ones first
    assert "| uart.echo[a\\|b] | - | 1 | 0 | 0 | 0.5 |  |" in page and "| other | - | 0 | 0 | 1 |" in page
    assert "secret text" not in page
    assert "![CT-FTDI-002: Channel A](run-003/test/CT-FTDI-002-1.svg)" in page and "run-001/test" not in page
    tests = json.loads((job.path / "report.json").read_text())["tests"]
    assert tests["CT-FTDI-004"]["values"] == {"latency": [1.5, 3.5, 3.5]}


def test_too_large_or_missing_results(tmp_path):
    assert read_tests(tmp_path) == []
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "bomb.xml").write_text(
        '<!DOCTYPE a [<!ENTITY a "aaaaaaaaaa">' + "".join(f'<!ENTITY {chr(98 + n)} "{f"&{chr(97 + n)};" * 10}">' for n in range(9))
        + ']><testsuite><testcase name="&j;"/></testsuite>'
    )
    assert read_tests(tmp_path) == []


def test_times_of_a_request():
    start = datetime(2026, 1, 15, 10, 0, 0).astimezone()
    times = Times(start, start + timedelta(minutes=4, seconds=5), start + timedelta(minutes=5), start + timedelta(hours=1))
    table = "\n".join(times.table())
    assert "| Waiting for the server | 2026-01-15 10:00:00" in table and "| 4 min 5 s |" in table
    assert table.endswith("| **Total** | | **1 h** |")
    times.received = None
    assert "Waiting" not in "\n".join(times.table()) and "**55 min 55 s**" in times.table()[-1]
    assert _moment(None) is None and _moment("2026-01-15T10:00:00Z").year == 2026
    assert _moment("2999-01-15T10:00:00Z") <= datetime.now().astimezone()


@pytest.mark.skipif(not shutil.which("pandoc") and "CI" not in os.environ, reason="needs pandoc")
def test_one_file_for_people(job, tmp_path, monkeypatch):
    config = tmp_path / "devices.toml"
    config.write_text(f'result_dir = "{tmp_path}/result"\n')
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    with (job.path / "report.md").open("a") as file:
        file.write("\n<script>alert(1)</script>\n\ntext <img src=x onerror=alert(2)>\n")
    page = documents.convert(documents.find_job(None), "html").read_text()
    assert "<table>" in page and "CT-FTDI-004" in page and "run-003/test" not in page  # the pictures are in the file
    assert "<script>" not in page and "<img src=x" not in page and ("<svg" in page or "data:image/svg+xml" in page)
    with zipfile.ZipFile(documents.convert(documents.find_job(job.path.name), "docx")) as file:
        assert "CT-FTDI-004" in file.read("word/document.xml").decode()
        assert [name for name in file.namelist() if name.endswith(".svg")]


def test_jobs_are_only_in_the_result_folder(tmp_path, monkeypatch):
    config = tmp_path / "devices.toml"
    config.write_text(f'result_dir = "{tmp_path}/result"\n')
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    for name in ("../x", "..", "missing", None):
        with pytest.raises(ToolError, match="There is no"):
            documents.find_job(name)
