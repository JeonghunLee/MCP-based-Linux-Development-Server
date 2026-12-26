import pytest

from conftest import CTResultRecorder
from fixtures.fixture_005_bench import Fixture005, fixture_005
from test_equipments.bench import select


@pytest.mark.ct(
    test_id="CT-BENCH-006",
    category="functional",
    fixture_id="FIXTURE-005",
    fixture_mode="mock",
    description="Drive inputs of the board with a Digilent, and check the levels that it answers",
    outputs="the power supply of the board, and the pins in drive",
    needs="DIO*",
)
def test_bench_levels(fixture_005: Fixture005, ct_result: CTResultRecorder) -> None:
    bench = fixture_005.bench
    bench.cycle()
    values = bench.drive_and_read()
    ct_result.statistics.update(values)
    assert not bench.outside(values, select(bench.limits, "DIO*"))
