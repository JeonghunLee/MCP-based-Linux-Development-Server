import pytest

from conftest import CTResultRecorder
from single_parts import Digilent


@pytest.mark.ct(
    test_id="CT-DIGILENT-019",
    category="functional",
    equipment="Digilent",
    fixture_mode="mock",
    description="Read the channels and buffer sizes of the Digilent device",
)
def test_digilent_info(digilent: Digilent, ct_result: CTResultRecorder) -> None:
    info = digilent.device_info()
    ct_result.metrics.update({name: value for name, value in info.items() if name != "sdk_version"})
    ct_result.statistics.update({"device": digilent.device_name, "sdk_version": info["sdk_version"]})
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
