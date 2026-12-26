import pytest

from conftest import CTResultRecorder
from fixtures.fixture_005_bench import Fixture005, fixture_005
from test_equipments.bench import select


@pytest.mark.ct(
    test_id="CT-BENCH-004",
    category="functional",
    fixture_id="FIXTURE-005",
    fixture_mode="mock",
    description="Lowest and highest voltage of the analog signals",
    picture="The voltages of the board after power on. They rise once and then stay flat. A dip or a slow rise points to the supply or to a load that is too high.",
    outputs="the power supply of the board",
    needs="A*_min|A*_max",
)
def test_bench_analog(fixture_005: Fixture005, ct_result: CTResultRecorder) -> None:
    bench = fixture_005.bench
    limits = select(bench.limits, "A*_min|A*_max")
    capture = bench.record(limits)
    values = capture.metrics()
    ct_result.statistics.update({name: values[name] for name in limits if name in values})
    with ct_result.sub_test("Analog signals after power on", capture.analog_waves("Analog signals after power on")):
        assert not bench.outside(values, limits)
