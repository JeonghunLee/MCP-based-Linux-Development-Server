import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-028",
    category="functional",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Compare the resolution of the 5 V and 50 V oscilloscope ranges",
    picture="The noise of the open inputs in two ranges. The steps are larger in the 50 V range, because it divides a larger range into the same number of steps. So use the small range for small signals.",
)
def test_digilent_scope_ranges(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    limits = {5: (0.0, 0.001), 50: (0.001, 0.01)}
    for voltage_range, (low, high) in limits.items():
        capture = fixture_011.digilent.capture_scope(voltage_range=voltage_range)
        name = f"{voltage_range} V range"
        with ct_result.sub_test(name, scope_waves(capture, f"Open inputs, {name}")):
            for channel in (0, 1):
                step = capture.resolution(channel)
                ct_result.metrics[f"ch{channel + 1}_step_{voltage_range}v"] = step
                assert low < step < high
