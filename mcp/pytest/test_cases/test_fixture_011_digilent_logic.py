import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-003",
    category="functional",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Capture the 16 digital inputs with the logic analyzer",
    picture="All 16 digital inputs with nothing connected. Each line should stay on one level. A line that changes has a wire connected.",
)
def test_digilent_logic(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    capture = fixture_011.digilent.capture_logic(samples=4096)
    ct_result.metrics.update({"samples": len(capture.words), "sample_rate": capture.sample_rate})
    ct_result.statistics.update({"last_word": f"0x{capture.words[-1]:04X}"})
    with ct_result.sub_test("Digital inputs", logic_waves(capture, "Digital inputs DIO 0 to 15", range(16))):
        assert len(capture.words) == 4096
        assert capture.sample_rate == pytest.approx(1e6, rel=0.01)
