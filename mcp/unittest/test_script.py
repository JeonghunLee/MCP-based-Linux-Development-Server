"""Pipelines whose steps are in a script, with the command lnxdev-pipeline."""

import json
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from main_mcp.locks import main_client
from pipeline_runner.step import parse
from test_pipeline import FIRMWARE, needs_board


@pytest.fixture
def pipeline(tmp_path, connect, monkeypatch):
    """Write the script of a pipeline and return its command."""
    config = tmp_path / "devices.toml"
    monkeypatch.setenv("LNXDEV_MCP_CONFIG", str(config))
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
        # A pipeline has at least two steps. This one is never called, so that a test can look at a single step.
        (folder / "job.sh").write_text(f"unused() {{ step unused true; }}\n{script}")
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
    assert open(f"{report['folder']}/job.sh").read().endswith(script)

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


def test_pause_and_order(pipeline, tmp_path):
    script = """
step first sh -c 'sleep 0.5; echo first >> order' &
sleep 0.2
step second --pause 1 sh -c 'echo second >> order'
wait
"""
    start = time.monotonic()
    [report] = run(pipeline(script), 0)["runs"]
    assert time.monotonic() - start > 1.5
    assert (tmp_path / "project" / "order").read_text() == "first\nsecond\n"  # one after another, even with &
    first, second = report["steps"]
    assert (first["pause_seconds"], second["pause_seconds"]) == (0, 1)
    assert second["seconds"] < 1  # without the pause
    assert "| test.second | passed | 1 |" in Path(report["folder"], "..", "report.md").read_text()

    wrong = run(pipeline("step one true\nstep two --pause -1 true"), 1)
    assert "pause_seconds of two" in str(wrong)


def test_publish_only_when_asked(pipeline):
    script = "step one true\nstep two true"
    for option, expected in (((), False), (("--publish",), True)):
        command = [part for part in pipeline(script, "", *option) if part != "--json"]
        process = subprocess.run(command, capture_output=True, text=True, timeout=60)
        assert process.returncode == 0 and ("No report on GitHub" in process.stdout) == expected  # there is no [db_branch] here


def test_stop_during_a_pause(pipeline, tmp_path):
    process = subprocess.Popen(pipeline("step one touch started\nstep two --pause 60 touch late"), stdout=subprocess.PIPE)
    while not any("pause of 60 s before test.two" in claim.progress for claim in main_client().status()):
        time.sleep(0.05)
        assert process.poll() is None
    process.send_signal(signal.SIGTERM)
    assert process.wait(20) == 130
    assert (tmp_path / "project" / "started").exists() and not (tmp_path / "project" / "late").exists()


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


@pytest.mark.parametrize("script, refused", [
    ("# step build make\nstep one true", True), ("[ -e x ] || step one true", True), ("step one true\nstep two true", False),
    ("step one true; step two true", False), ("for name in a b; do\n    step $name true\ndone", False),
])  # fmt: skip
def test_one_step_is_not_a_pipeline(pipeline, tmp_path, script, refused):
    command = pipeline("")
    (tmp_path / "pipelines" / "job" / "job.sh").write_text(script)
    process = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert process.returncode == (2 if refused else 0) and ("job has only one step" in process.stderr) == refused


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
    assert parse(["flash", "--pause", "2"]) == ("flash", {"pause_seconds": 2})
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
    assert "perf, memcheck, helgrind" in report["steps"][0]["log_end"]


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


def compiled(tmp_path, code, *options):
    (tmp_path / "project" / "app.c").write_text(code)
    subprocess.run(["gcc", "-g", "-O0", "app.c", "-o", "app", *options], cwd=tmp_path / "project", check=True)


def only_step(reports):
    return reports["runs"][0]["steps"][-1]


@pytest.mark.skipif(not shutil.which("valgrind") or not shutil.which("gcc"), reason="valgrind and gcc are needed")
def test_threads_and_heap(pipeline, tmp_path):
    script = pipeline("step race --with helgrind ./app")
    compiled(tmp_path, """
#include <pthread.h>
#include <stdlib.h>
int shared; char *kept;
void *add(void *p) { shared++; return p; }
int main(void) { pthread_t a, b; kept = malloc(50000);
  pthread_create(&a, 0, add, 0); pthread_create(&b, 0, add, 0); pthread_join(a, 0); pthread_join(b, 0); return 0; }
""", "-pthread")
    assert only_step(run(script, 1))["failure"].startswith("helgrind found thread errors: Possible data race")
    step = only_step(run(pipeline("step heap --with massif ./app"), 0))
    assert int(step["profile"][0].split()[-2]) >= 50000 and any("main (app.c" in line for line in step["profile"])
    step = only_step(run(pipeline("step calls --with callgrind ./app"), 0))
    assert int(step["profile"][0].removesuffix(" instructions")) > 10000 and all("%" in line for line in step["profile"][1:]) and len(step["profile"]) > 3


FUNCTIONS = """
volatile long sum;
__attribute__((noinline)) void small(void) { for (int i = 0; i < 1000000; i++) sum += i; }
__attribute__((noinline)) void big(void) { for (int i = 0; i < 90000000; i++) sum += i; }
int main(void) { for (int i = 0; i < 20; i++) small(); big(); return 0; }
"""


@pytest.mark.parametrize("profiler", ["gprof", "uftrace"])
@pytest.mark.skipif(not shutil.which("gcc"), reason="gcc is needed")
def test_time_and_calls_of_each_function(pipeline, tmp_path, profiler):
    if not shutil.which(profiler):
        pytest.skip(f"{profiler} is needed")
    compiled(tmp_path, FUNCTIONS, "-pg")
    lines = only_step(run(pipeline(f"step functions --with {profiler} ./app"), 0))["profile"]
    assert "big, " in lines[0] and "1 calls" in lines[0] and any("small, " in line and "20 calls" in line for line in lines), lines
    compiled(tmp_path, "int main(void) { return 3; }", "-pg")
    assert only_step(run(pipeline(f"step code --with {profiler} ./app"), 1))["status"] == "failed"


@pytest.mark.skipif(not shutil.which("gprof") or not shutil.which("gcc"), reason="gprof and gcc are needed")
def test_a_program_that_is_not_prepared_for_gprof(pipeline, tmp_path):
    compiled(tmp_path, "int main(void) { return 0; }")
    assert "gcc -pg" in only_step(run(pipeline("step functions --with gprof ./app"), 0))["profile"][0]


@pytest.mark.skipif(not shutil.which("gdb") or not shutil.which("gcc"), reason="gdb and gcc are needed")
def test_gdb_shows_where_a_program_crashed(pipeline, tmp_path):
    script = pipeline("step crash --with gdb ./app now")
    compiled(tmp_path, "int broken(int *p) { return *p; }\nint main(int n, char **v) { return n > 1 ? broken(0) : 3; }\n")
    step = only_step(run(script, 1))
    assert "SIGSEGV" in step["failure"] and "broken (p=0x0) at app.c:1" in step["failure"]
    assert only_step(run(pipeline("step code --with gdb ./app"), 1))["failure"] == "Exit code 3."
    assert only_step(run(pipeline("step good --with gdb true"), 0))["status"] == "passed"


@pytest.mark.skipif(not Path("/usr/bin/time").exists() or not shutil.which("vmstat"), reason="time and vmstat are needed")
def test_time_and_load(pipeline):
    step = only_step(run(pipeline("step memory --with time true"), 0))
    assert any(line.startswith("Maximum resident set size") for line in step["profile"])
    step = only_step(run(pipeline("step load --with vmstat sleep 2.5"), 0))
    assert step["profile"][0].startswith("Processor: ") and "seconds measured" in step["profile"][-1]
    assert only_step(run(pipeline("step code --with vmstat sh -c 'exit 7'"), 1))["failure"] == "Exit code 7."


@pytest.mark.skipif(not shutil.which("ltrace"), reason="ltrace is needed")
def test_ltrace(pipeline, tmp_path):
    script = pipeline("step calls --with ltrace ./app")
    compiled(tmp_path, '#include <stdio.h>\nint main(void) { puts("x"); return 0; }\n', "-Wl,-z,lazy", "-no-pie")
    assert any("puts" in line for line in only_step(run(script, 0))["profile"])


SEND = """
import socket
server = socket.create_server(("127.0.0.1", 0))
client = socket.create_connection(server.getsockname())
client.sendall(b"hello"); server.accept()[0].recv(5)
print("port", server.getsockname()[1])
"""


def can_capture():
    if not shutil.which("tcpdump"):
        return False
    return "listening on" in subprocess.run(["timeout", "1", "tcpdump", "-i", "lo"], capture_output=True, text=True).stderr


@pytest.mark.skipif(not can_capture(), reason="tcpdump with the permission to capture is needed")
def test_tcpdump(pipeline, tmp_path):
    script = pipeline(f"step net --with tcpdump --max port=65535 {shlex.quote(sys.executable)} send.py")
    (tmp_path / "project" / "send.py").write_text(SEND)
    step = only_step(run(script, 0))
    port = int(step["values"]["port"])
    assert any("127.0.0.1" in line and f".{port}" in line for line in step["profile"]), step["profile"]
    assert list((tmp_path / "result").glob("*/run-001/profiling/net.pcap"))


def test_packets_of_both_directions_count_together():
    from sub_mcp.profiling.profiler import summarize_packets

    text = "lo In IP 127.0.0.1.4 > 127.0.0.1.5: tcp 0\nlo In IP 127.0.0.1.5 > 127.0.0.1.4: tcp 9\nBULK COMPLETE from 1:2:1\n"
    assert summarize_packets(text)[:2] == ["3 packets in 2 connections", "2 packets  127.0.0.1.4 - 127.0.0.1.5"]


def test_recorder_without_permission_fails_clearly(pipeline, tmp_path, monkeypatch):
    tool = tmp_path / "tools" / "tcpdump"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text("#!/bin/sh\necho 'any: You do not have permission to capture' >&2\nexit 1\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", str(tool.parent), prepend=":")
    step = only_step(run(pipeline("step net --with tcpdump true"), 1))
    assert step["failure"] == "Exit code 126." and "do not have permission" in step["log_end"]


def test_instruments_are_locked_only_with_real_hardware(pipeline, tmp_path):
    (tmp_path / "pytest.test_equipments.ftdi.toml").write_text('[equipment.ft2232]\nusb_id = "0403:6010"\n')
    script = 'step tests echo "$TEST_ID" "$FIXTURE_MODE"'
    command = pipeline(script, '[uses_hil]\n"CT-FTDI-*" = ["ft2232"]\n')

    assert run([*command, "--fixture-mode", "mock"], 0)["board"] == "MOCK"
    assert run([*command, "--test-id", "CT-FTDI-*", "--fixture-mode", "hil", "--approved"], 0)["board"] == "HIL ft2232"
    for arguments in (["--test-id", "CT-UART-001"], []):  # nothing tells which instrument this one uses
        process = subprocess.run([*command, "--fixture-mode", "hil", "--approved", *arguments], capture_output=True, text=True)
        assert process.returncode and "needs one of these Test IDs for hil: CT-FTDI-*" in process.stderr

    lock = [sys.executable, "-m", "main_mcp.main_mcp", "use", "ft2232", *command, "--test-id", "CT-FTDI-001", "--fixture-mode"]
    process = subprocess.run([*lock, "hil", "--approved"], capture_output=True, text=True)
    assert process.returncode == 2 and "ft2232 is" in process.stdout, process.stdout
    assert subprocess.run([*lock, "mock"], capture_output=True).returncode == 0


def test_next_run_can_start_as_soon_as_one_is_finished(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from main_mcp.config import PipelineConfig, PipelineStep
    from pipeline_runner import pipeline as runner

    save = runner.ResultFolder.finish_run

    def slow(*arguments):
        time.sleep(0.5)
        return save(*arguments)

    monkeypatch.setattr(runner.ResultFolder, "finish_run", slow)
    step = PipelineStep("one", ["true"], [], 0, "", "", 10, [], [], "", 2, {}, [])
    config = PipelineConfig("job", tmp_path, None, None, [], [], [step], [])
    actions = SimpleNamespace(
        reserve=lambda config: lambda: None, label=lambda config: "no board", finished=lambda job: None,
        progress=lambda config, text: None,
    )  # fmt: skip
    runs = runner.PipelineRuns(actions)
    results = runs.result_folder(config, tmp_path / "result")
    for _ in range(3):
        run_id = runs.start(config, results)
        while not runs.report(run_id, 0.01).finished:
            pass
        assert runs.report(run_id, 0).passed
