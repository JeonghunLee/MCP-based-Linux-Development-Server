import pytest

from conftest import CTResultRecorder
from fixtures.fixture_022_fpga_simulation import Fixture022, fixture_022

PERIOD_NS = 2000  # 100 clocks of 50 MHz
RESET_NS = 100
DUTIES = (25, 50, 80)
PERIODS = 5


@pytest.mark.ct(
    test_id="CT-FPGA-002",
    category="timing",
    fixture_id="FIXTURE-022",
    fixture_mode="mock",
    description="Simulate a PWM in an FPGA, and check its period and three duties in the waveform",
    picture="The output has five periods for each duty: high for 25, 50, and then 80 % of 2 µs. The distance between rising edges must always be the same. If not, look at the counter in pwm.v.",
)
def test_fpga_waveform(fixture_022: Fixture022, ct_result: CTResultRecorder) -> None:
    result = fixture_022.fpga.run("pwm", duties=DUTIES, periods=PERIODS)
    end = RESET_NS + len(DUTIES) * PERIODS * PERIOD_NS
    rises = result.rises("out")
    periods = [after - before for before, after in zip(rises, rises[1:])]
    ct_result.metrics.update({"periods": len(periods), "period_ns_min": min(periods), "period_ns_max": max(periods)})
    with ct_result.sub_test("The output is low during the reset"):
        assert result.high_time("out", 0, RESET_NS) == 0
    with ct_result.sub_test("Every period has the same length", result.waves("PWM with 25, 50, and 80 %", ["rst_n", "out"], 0, end)):
        assert len(rises) == len(DUTIES) * PERIODS and set(map(round, periods)) == {PERIOD_NS}
    for number, duty in enumerate(DUTIES):
        first = rises[number * PERIODS + 1]  # the first period may begin before the new duty
        measured = 100 * result.high_time("out", first, first + PERIOD_NS) / PERIOD_NS
        ct_result.metrics[f"duty_{duty}"] = round(measured, 3)
        with ct_result.sub_test(f"Duty of {duty} %"):
            assert measured == pytest.approx(duty, abs=0.01)
