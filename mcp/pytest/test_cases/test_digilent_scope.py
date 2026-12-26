import pytest

from conftest import CTResultRecorder
from single_parts import Digilent
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-002",
    category="functional",
    equipment="Digilent",
    fixture_mode="mock",
    description="Capture both oscilloscope channels with open inputs",
    picture="The noise of an input with nothing connected. It should stay close to 0 V. A large wave means that a wire is still connected and works as an antenna.",
)
def test_digilent_scope(digilent: Digilent, ct_result: CTResultRecorder) -> None:
    capture = digilent.capture_scope()
    ct_result.statistics.update({"samples": len(capture.channels[0]), "sample_rate": capture.sample_rate})
    for channel in (0, 1):
        name = f"Channel {channel + 1}"
        ct_result.metrics[f"ch{channel + 1}_offset_v"] = capture.mean(channel)
        ct_result.metrics[f"ch{channel + 1}_noise_v"] = capture.noise(channel)
        with ct_result.sub_test(name, scope_waves(capture, f"{name}, open input", (channel,))):
            assert abs(capture.mean(channel)) < 0.2
            assert 0 < capture.noise(channel) < 0.2
