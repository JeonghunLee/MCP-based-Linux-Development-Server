import os
import subprocess
import sys

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from sub_mcp.profiling.profiler import find_perf, largest_processes, parse_perf_report, profile_process


def test_parse_perf_report():
    report = """
# Overhead  Shared Object      Symbol
# ........  .................  ......
#
    91.20%  python3.12         [.] _PyEval_EvalFrameDefault
     8.80%  libc.so.6          [.] operator new(unsigned long)
"""
    entries = [(entry.percent, entry.module, entry.function) for entry in parse_perf_report(report)]
    assert entries == [
        (91.2, "python3.12", "_PyEval_EvalFrameDefault"),
        (8.8, "libc.so.6", "operator new(unsigned long)"),
    ]


def test_largest_processes():
    block = "x = bytearray(300_000_000); print(flush=True); input()"
    with subprocess.Popen([sys.executable, "-c", block], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        process.stdout.readline()
        [found] = [entry for entry in largest_processes(100) if entry.pid == process.pid]
    assert found.resident_bytes > 300_000_000


def perf_works():
    try:
        perf = find_perf()
    except ToolError:
        return False
    command = [perf, "record", "-q", "-e", "cpu-clock", "-o", "/dev/null", "true"]
    return not subprocess.run(command, capture_output=True).returncode


@pytest.mark.skipif(not perf_works(), reason="perf is not usable here")
def test_profile_process():
    with subprocess.Popen([sys.executable, "-c", "while True: pass"]) as process:
        try:
            entries = profile_process(process.pid, 1)
        finally:
            process.kill()
    assert entries and sum(entry.percent for entry in entries) > 50
    assert not any("  " in entry.function for entry in entries)  # no other columns of perf


def test_profile_without_cycle_counter(tmp_path, monkeypatch):
    perf = tmp_path / "perf"
    perf.write_text("""#!/bin/sh
case "$*" in
    report*) echo "    99.00%  app  [.] main" ;;
    *cpu-clock* | --version) ;;
    *) printf 'Error:\\nThe cycles event is not supported.\\n' >&2; exit 1 ;;
esac
""")
    perf.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
    [entry] = profile_process(os.getpid(), 1)
    assert (entry.percent, entry.function) == (99.0, "main")


def test_profile_unknown_process():
    with pytest.raises(ToolError, match="No process"):
        profile_process(2**22 + 1, 1)
