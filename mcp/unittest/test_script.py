"""Pipelines whose steps are in a script, with the command linux-dev-pipeline."""

import json
import shutil
import signal
import subprocess
import sys
import time

import pytest

from main_mcp.locks import main_client
from pipeline_runner.step import parse
from test_pipeline import FIRMWARE, needs_board


@pytest.fixture
def pipeline(tmp_path, connect, monkeypatch):
    """Write the script of a pipeline and return its command."""
    config = tmp_path / "devices.toml"
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    config.write_text(
        f'pipelines_dir = "{tmp_path}/pipelines"\nresult_dir = "{tmp_path}/result"\n{config.read_text()}'
        f'\n[folders]\nproject = "{tmp_path}/project"\n'
    )
    (tmp_path / "project" / "sub").mkdir(parents=True)

    def _pipeline(script, settings="", *arguments):
        folder = tmp_path / "pipelines" / "job"
        folder.mkdir(parents=True, exist_ok=True)
        (folder.parent / "pipeline_runner.toml").write_text('directory = "{project}"\n')
        (folder / "job.toml").write_text(settings)
        (folder / "job.sh").write_text(script)
        return [sys.executable, "-m", "pipeline_runner.pipeline_cli", "run", "job", "--json", *arguments]

    return _pipeline


def run(command, code):
    process = subprocess.run(command, capture_output=True, text=True, timeout=90)
    assert process.returncode == code, process.stdout + process.stderr
    return json.loads(process.stdout)


def steps(report):
    return [(f"{step['stage']}.{step['name']}", step["status"]) for step in report["steps"]]


def test_order_loops_and_environment(pipeline, tmp_path):
    script = """
step build.app sh -c 'echo built > out'
cd sub
export COLOR=red
for number in 1 2; do
    step loop sh -c 'echo "$COLOR $(basename "$PWD") $(cat "$PROJECT_DIR/out")"'
done
if [ "$COLOR" = red ]; then step speed --min rate=3 echo "rate: 5"; fi
"""
    result = run(pipeline(script), 0)
    [report] = result["runs"]
    assert steps(report) == [
        ("build.app", "passed"), ("test.loop", "passed"), ("test.loop-2", "passed"), ("test.speed", "passed")
    ]  # fmt: skip
    assert open(report["steps"][2]["log"]).read() == "red sub built\n"
    assert report["steps"][3]["values"] == {"rate": 5}
    assert open(f"{report['folder']}/job.sh").read() == script

    [job] = main_client().request("results")["jobs"]
    assert (job["pipeline"], job["runs"], job["failed_runs"], job["folder"]) == ("job", 1, 0, result["folder"])
    assert json.loads((tmp_path / "main_mcp" / "results.json").read_text()) == [job]


@pytest.mark.parametrize(
    "script, expected",
    [
        ("step one false\nstep two true", [("test.one", "failed")]),  # ends at the first failure
        ("step one false || true\nstep two true", [("test.one", "failed"), ("test.two", "passed")]),  # still counts
        ("on_failure() { step look echo why; }\nstep one false", [("test.one", "failed"), ("check.look", "passed")]),
        ("step one true\nfalse", [("test.one", "passed"), ("test.script", "failed")]),
        ("step one true\nif", [("test.script", "failed")]),
        ("true", [("test.script", "failed")]),  # nothing was tested
        ("step one --colour red", [("test.script", "failed")]),
        ("step one --expect tick", [("test.script", "failed")]),  # no board
        ("step flash", [("test.script", "failed")]),
    ],
)
def test_failures(pipeline, script, expected):
    result = run(pipeline(script), 1)
    found = steps(result["runs"][0])
    if expected[0] == ("test.script", "failed"):
        assert found[-1] == expected[0]  # Bash may have run what is before a mistake
    else:
        assert found == expected
    assert result["statistics"]["failed_runs"] == 1


def test_continuous_builds_once(pipeline, tmp_path):
    git = ["git", "-C", str(tmp_path / "project"), "-c", "user.name=a", "-c", "user.email=a@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "first"], check=True)
    command = pipeline("step build true\nstep check-it true", "", "--repeat", "2", "--continuous")
    first, second = run(command, 0)["runs"]
    assert steps(first)[0] == ("build.build", "passed") and steps(second)[0] == ("build.build", "skipped")


def test_time_limit_and_interrupt(pipeline, tmp_path):
    result = run(pipeline("step one true\nsleep 60", "timeout_seconds = 1"), 1)
    assert "1 seconds" in result["runs"][0]["steps"][-1]["failure"]

    process = subprocess.Popen(pipeline("step one sh -c 'touch started; sleep 60; touch late'"), stdout=subprocess.PIPE)
    while not (tmp_path / "project" / "started").exists():
        time.sleep(0.05)
    process.send_signal(signal.SIGTERM)
    assert process.wait(20) == 130


def test_real_hardware_needs_approval(pipeline, tmp_path):
    command = pipeline("touch started\nstep one true", 'device = "board-a"')
    process = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    assert process.returncode == 2 and "--approved" in process.stderr
    command = pipeline("touch started\nstep one true", 'uses = ["board-b"]')
    process = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    assert process.returncode == 2 and "--approved" in process.stderr
    assert not (tmp_path / "project" / "started").exists()


def test_selected_test_and_mode(pipeline, tmp_path):
    script = """step one sh -c 'echo "${TEST_ID:-all} ${FIXTURE_MODE:-mock}" >> chosen'"""
    run(pipeline(script), 0)
    run(pipeline(script, "", "--test-id", "CT-UART-*"), 0)
    run(pipeline(script, "", "--test-id", "CT-UART-001", "--fixture-mode", "hil", "--approved"), 0)
    chosen = tmp_path / "project" / "chosen"
    assert chosen.read_text().splitlines() == ["all mock", "CT-UART-* mock", "CT-UART-001 hil"]
    for text, script, arguments in (
        ("--approved", script, ["--fixture-mode", "hil"]),
        ("not a Test ID", script, ["--test-id", "x; y"]),
        ("does not use $TEST_ID", "step one true", ["--test-id", "CT-UART-001"]),
    ):
        process = subprocess.run(pipeline(script, "", *arguments), capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        assert process.returncode == 2 and text in process.stderr
    assert len(chosen.read_text().splitlines()) == 3


def test_report_never_changes_the_result(pipeline):
    process = subprocess.run(
        pipeline("step one sh -c 'echo warning: old'", 'report = ["local-llm"]'), capture_output=True, text=True, timeout=30
    )
    assert process.returncode == 0 and "No summary by the local LLM" in process.stderr  # [local_llm] is not configured


@needs_board
def test_virtual_board(pipeline, tmp_path):
    for name in ("Makefile", "hello.s"):
        (tmp_path / "project" / name).write_text((FIRMWARE / name).read_text())
    script = """
step build make
step flash
step boot --expect tick
step echo --send '#' --expect '#'
step print --gdb 'break print' --gdb continue --gdb bt --expect print
"""
    result = run(pipeline(script, 'device = "sim-1"\nfirmware = "hello.elf"'), 0)
    assert [name for name, _ in steps(result["runs"][0])] == [
        "build.build", "deploy.flash", "test.boot", "test.echo", "test.print"
    ]  # fmt: skip
    assert result["board"] == "MOCK sim-1"


def test_arguments_of_a_step():
    assert parse(["a", "make", "-j", "--power"]) == ("a", {"command": ["make", "-j", "--power"]})
    assert parse(["a", "--uart", "cat '/a b'", "--max", "x=2"]) == (
        "a", {"uart_command": ["cat", "/a b"], "values": {"x": {"max": 2}}}
    )  # fmt: skip
    for wrong in ([], ["--expect", "x"], ["a", "--expect"], ["a", "--timeout", "soon"]):
        with pytest.raises(ValueError):
            parse(wrong)


def test_perf(pipeline, tmp_path, monkeypatch):
    perf = tmp_path / "bin" / "perf"
    perf.parent.mkdir()
    perf.write_text("""#!/bin/bash
case "$1" in
    report) echo "    90.00%  app  [.] slow_error"; echo "     9.00%  app  [.] main" ;;
    record) while [ "$1" != -o ]; do shift; done; touch "$2"; shift 3; exec "$@" ;;
esac
""")
    perf.chmod(0o755)
    monkeypatch.setenv("PATH", str(perf.parent), prepend=":")
    [report] = run(pipeline("step speed --with perf --max ms=9 echo ms: 5"), 0)["runs"]
    [step] = report["steps"]
    assert step["profile"] == ["90.00% slow_error (app)", "9.00% main (app)"]
    assert step["values"] == {"ms": 5} and not step["issues"]  # names of functions are not errors
    assert step["log"].endswith("/profiling/speed.log")
    assert list((tmp_path / "result").glob("*/run-001/profiling/speed.perf"))

    [report] = run(pipeline("step speed --with perf sh -c 'exit 3'"), 1)["runs"]
    assert report["steps"][0]["failure"] == "Exit code 3."
    [report] = run(pipeline("step speed --with magic true"), 1)["runs"]
    assert "perf, memcheck, strace" in report["steps"][0]["log_end"]


@pytest.mark.skipif(not shutil.which("valgrind") or not shutil.which("gcc"), reason="valgrind and gcc are needed")
def test_memcheck(pipeline, tmp_path):
    (tmp_path / "project/bad.c").write_text(
        "#include <stdlib.h>\nint main(int n, char **v) { char *p = malloc(4); p[3 + n] = 1; if (n < 2) free(p); return 0; }\n"
    )
    script = "step build gcc -g bad.c -o bad\nstep memory --with memcheck ./bad"
    [report] = run(pipeline(script), 1)["runs"]
    step = report["steps"][-1]
    assert step["failure"] == "memcheck found memory errors: Invalid write of size 1"
    assert step["profile"][-1].startswith("ERROR SUMMARY: 1 errors")
    [report] = run(pipeline("step memory --with memcheck true"), 0)["runs"]
    assert report["steps"][0]["profile"][-1].startswith("ERROR SUMMARY: 0 errors")


@pytest.mark.skipif(not shutil.which("strace"), reason="strace is needed")
def test_strace(pipeline):
    [report] = run(pipeline("step calls --with strace cat /dev/null"), 0)["runs"]
    assert any("openat" in line for line in report["steps"][0]["profile"])
