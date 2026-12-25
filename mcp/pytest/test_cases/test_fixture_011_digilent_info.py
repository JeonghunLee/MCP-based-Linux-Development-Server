import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011


@pytest.mark.ct(
    test_id="CT-DIGILENT-019",
    category="functional",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Read the channels and buffer sizes of the Digilent device",
)
def test_digilent_info(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    info = fixture_011.digilent.device_info()
    ct_result.metrics.update({name: value for name, value in info.items() if name != "sdk_version"})
    ct_result.statistics.update({"device": fixture_011.digilent.device_name, "sdk_version": info["sdk_version"]})
    expected = {
        "scope_channels": 2,
        "wave_channels": 2,
        "digital_inputs": 16,
        "digital_outputs": 16,
        "scope_buffer": 8192,
        "logic_buffer": 4096,
    }
    for name, minimum in expected.items():
        with ct_result.sub_test(name):
            assert info[name] >= minimum
