import pytest

from conftest import CTResultRecorder
from fixtures.fixture_004_jtag_fpga import Fixture004, fixture_004


@pytest.mark.ct(
    test_id="CT-FPGA-001",
    category="functional",
    fixture_id="FIXTURE-004",
    fixture_mode="mock",
    description="Program the FPGA and check the JTAG data path",
)
def test_fpga_program(fixture_004: Fixture004, ct_result: CTResultRecorder) -> None:
    jtag = fixture_004.jtag
    fpga = fixture_004.fpga
    image = "ct_bitstream.bit"
    fpga.program(image)
    assert fpga.programmed_image == image

    pattern = bytes.fromhex("a55a00ff")
    assert jtag.write(pattern) == len(pattern)
    assert jtag.read() == pattern

    ct_result.metrics.update({"jtag_bytes": len(pattern), "integrity_error": 0.0})
    ct_result.statistics.update({"programmed_image": fpga.programmed_image})
