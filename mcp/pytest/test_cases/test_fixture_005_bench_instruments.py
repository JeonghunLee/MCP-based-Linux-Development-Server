import pytest

from conftest import CTResultRecorder
from fixtures.fixture_005_bench import Fixture005, fixture_005
from test_equipments.bench import select


@pytest.mark.ct(
    test_id="CT-BENCH-005",
    category="functional",
    fixture_id="FIXTURE-005",
    fixture_mode="mock",
    description="Values of other instruments, such as a multimeter",
    outputs="the power supply of the board",
    needs="other",
)
def test_bench_instruments(fixture_005: Fixture005, ct_result: CTResultRecorder) -> None:
    bench = fixture_005.bench
    bench.cycle()
    values = bench.measure_others()
    ct_result.statistics.update(values)
    assert not bench.outside(values, select(bench.limits, "other"))
