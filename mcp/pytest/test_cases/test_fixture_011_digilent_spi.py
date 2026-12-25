import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011


@pytest.mark.ct(
    test_id="CT-DIGILENT-016",
    category="communication",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Send SPI data at 1 MHz and read it back on MISO",
    outputs="DIO 1, 3, and 4",
    wiring="DIO 1 to DIO 2",
)
def test_digilent_spi(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    payload = bytes(range(256))
    received = fixture_011.digilent.spi_loopback(payload, frequency=1e6, select=3, clock=4, mosi=1, miso=2)
    errors = sum(sent != read for sent, read in zip(payload, received, strict=True))
    ct_result.metrics.update({"bytes_sent": len(payload), "byte_errors": errors})
    ct_result.statistics.update({"wiring": "MOSI DIO 1 to MISO DIO 2. CS is DIO 3 and SCK is DIO 4"})
    assert errors == 0
