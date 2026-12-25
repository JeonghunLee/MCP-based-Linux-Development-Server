import pytest

from conftest import CTResultRecorder
from fixtures.fixture_005_bench import Fixture005, fixture_005
from test_equipments.bench import OFF_VOLTS, select


@pytest.mark.ct(
    test_id="CT-BENCH-001",
    category="functional",
    fixture_id="FIXTURE-005",
    fixture_mode="mock",
    description="Voltage and current of the board after power on, and none after power off",
    outputs="the power supply of the board",
    needs="voltage|current",
)
def test_bench_power(fixture_005: Fixture005, ct_result: CTResultRecorder) -> None:
    bench = fixture_005.bench
    volts, _ = bench.power(on=False)
    assert volts < OFF_VOLTS, f"{volts:g} V at the output that is switched off"

    volts, amperes = bench.cycle()
    ct_result.statistics.update(voltage=volts, current=amperes)
    assert not bench.outside({"voltage": volts, "current": amperes}, select(bench.limits, "voltage|current"))
