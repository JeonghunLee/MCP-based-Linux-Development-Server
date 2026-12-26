import pytest

from conftest import CTResultRecorder
from fixtures.fixture_005_bench import Fixture005, fixture_005
from test_equipments.bench import select


@pytest.mark.ct(
    test_id="CT-BENCH-002",
    category="timing",
    fixture_id="FIXTURE-005",
    fixture_mode="mock",
    description="Edges and frequency of the digital signals of the board",
    picture="Each line is one signal of the board, from the moment before power on. It stays low until the board starts, and then changes regularly. A line that never changes: look at the wire and at the supply first.",
    outputs="the power supply of the board",
    needs="D*_edges|D*_hertz",
)
def test_bench_signals(fixture_005: Fixture005, ct_result: CTResultRecorder) -> None:
    bench = fixture_005.bench
    limits = select(bench.limits, "D*_edges|D*_hertz")
    capture = bench.record(limits)
    values = capture.metrics()
    ct_result.statistics.update({name: values[name] for name in limits if name in values})
    with ct_result.sub_test("Digital signals after power on", capture.digital_waves("Digital signals after power on")):
        assert not bench.outside(values, limits)
