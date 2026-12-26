"""Speed of the network, and the start of the server: how the answers of the programs are read."""

import json
from pathlib import Path

import pytest

from sub_mcp.equipment.capture_svg import time_chart
from sub_mcp.profiling.profiler import summarize_calls


@pytest.fixture(autouse=True)
def folder(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "pytest"))


def test_iperf():
    from profilers.iperf import read_speed

    parts = [{"sum": {"end": 1.0, "bits_per_second": 9e8}}]
    sent, received = {"bits_per_second": 9.5e8, "retransmits": 7}, {"bits_per_second": 9.4e8}
    tcp = read_speed(json.dumps({"intervals": parts, "end": {"sum_sent": sent, "sum_received": received}}))
    assert (tcp.bits_per_second, tcp.repeated, tcp.times, tcp.parts) == (9.4e8, 7, [1.0], [9e8])
    udp = read_speed(json.dumps({"intervals": parts, "end": {"sum": {"bits_per_second": 5e7, "lost_percent": 2.5, "jitter_ms": 0.1}}}))
    assert (udp.bits_per_second, udp.lost_percent, udp.jitter_ms, udp.repeated) == (5e7, 2.5, 0.1, 0)
    with pytest.raises(RuntimeError, match="unable to connect"):
        read_speed(json.dumps({"intervals": [], "end": {}, "error": "unable to connect"}))


def test_boot_chart():
    from profilers.boot_chart import read_plot

    def unit(name, begin, seconds):
        return {"name": name, "activating": begin * 10**6, "activated": (begin + seconds) * 10**6, "time": seconds * 10**6}

    units = [unit("a.service", 1, 2), unit("b.service", 3, 5), unit("late.service", 5, 90), unit("c.mount", 1, 1), unit("none.service", 0, 0), unit("multi-user.target", 9, 0)]
    end, services = read_plot(json.dumps(units) + "\n\n[]\n", "multi-user.target")
    assert end == 9 and [(service.name, service.begin, service.seconds) for service in services] == [("b", 3, 5), ("a", 1, 2)]
    with pytest.raises(RuntimeError, match="not reached graphical.target"):
        read_plot(json.dumps(units), "graphical.target")
    picture = time_chart("Start", [("<b>", 3, 5), ("n" * 50, 1, 2)], end)
    assert picture.count("<rect") == 3 and "&lt;b&gt;" in picture and "n" * 35 not in picture


def test_callgrind():
    text = """Profile data file 'x' (creator: callgrind-3.22.0)
1,234,567 (100.0%)  PROGRAM TOTALS
  900,000 (72.90%)  /src/app.c:main [/home/me/app]
   10,000 ( 0.81%)  ???:_dl_start [/usr/lib/ld-linux.so.2]
"""
    assert summarize_calls(text) == ["1234567 instructions", "72.90% /src/app.c:main [app]", "0.81% _dl_start [ld-linux.so.2]"]
    assert summarize_calls("") == []
