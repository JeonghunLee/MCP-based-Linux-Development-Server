"""The speed of the network with iperf3. The real program runs, but only inside this computer. One part needs no fixture."""

from collections.abc import Iterator

import pytest

from sub_mcp.equipment.capture_svg import line_chart

from conftest import CTResultRecorder
from fixtures.compose import connected
from profilers import Iperf
from profilers.iperf import missing_program


@pytest.fixture
def iperf() -> Iterator[Iperf]:
    if missing := missing_program():
        pytest.skip(missing)
    part = Iperf()
    with connected(part):
        yield part


@pytest.mark.ct(
    test_id="CT-PROFILE-007",
    category="timing",
    profiler="iperf3",
    fixture_mode="mock",
    description="Measure with iperf3 how fast TCP is inside the server",
    picture="The speed over time. An even line is good. A deep notch means that the sender had to wait, for example because the processor was busy or packets were lost.",
)
def test_tcp(iperf: Iperf, ct_result: CTResultRecorder) -> None:
    speed = iperf.tcp(seconds=2)
    ct_result.metrics.update({"mbit_per_s": speed.bits_per_second / 1e6, "repeated_packets": speed.repeated})
    picture = line_chart("Speed of TCP", "Time (s)", "Speed (Gbit/s)", [("TCP", speed.times, [part / 1e9 for part in speed.parts])])
    with ct_result.sub_test("Faster than a cable of 1 Gbit/s", picture):  # otherwise the server would limit each measurement of a board
        assert speed.bits_per_second > 1e9


@pytest.mark.ct(
    test_id="CT-PROFILE-008",
    category="communication",
    profiler="iperf3",
    fixture_mode="mock",
    description="Measure with iperf3 how many packets of UDP are lost at 50 Mbit/s inside the server",
)
def test_udp(iperf: Iperf, ct_result: CTResultRecorder) -> None:
    speed = iperf.udp(megabits=50, seconds=2)
    ct_result.metrics.update({"mbit_per_s": speed.bits_per_second / 1e6, "lost_percent": speed.lost_percent, "jitter_ms": speed.jitter_ms})
    with ct_result.sub_test("The speed is kept"):
        assert speed.bits_per_second == pytest.approx(50e6, rel=0.1)
    with ct_result.sub_test("At most 1 % is lost"):
        assert speed.lost_percent <= 1
