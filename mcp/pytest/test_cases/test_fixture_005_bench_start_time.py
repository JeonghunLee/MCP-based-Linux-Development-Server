import pytest

from conftest import CTResultRecorder
from fixtures.fixture_005_bench import Fixture005, fixture_005
from test_equipments.bench import select


@pytest.mark.ct(
    test_id="CT-BENCH-003",
    category="timing",
    fixture_id="FIXTURE-005",
    fixture_mode="mock",
    description="Time from power on to the first edge, in five starts",
    outputs="the power supply of the board",
    needs="D*_first_edge",
)
def test_bench_start_time(fixture_005: Fixture005, ct_result: CTResultRecorder) -> None:
    bench = fixture_005.bench
    limits = select(bench.limits, "D*_first_edge")
    starts = [bench.record(limits).metrics() for _ in range(5)]
    for name in limits:
        times = [start[name] for start in starts if name in start]
        if times:
            ct_result.statistics.update({f"{name}_fastest": min(times), f"{name}_slowest": max(times)})
    wrong = [f"start {number}: {text}" for number, start in enumerate(starts, 1) for text in bench.outside(start, limits)]
    assert not wrong
