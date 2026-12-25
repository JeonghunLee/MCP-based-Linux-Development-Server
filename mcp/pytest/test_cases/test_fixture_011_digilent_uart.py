import pytest

from conftest import CTResultRecorder
from fixtures.fixture_011_digilent import Fixture011, fixture_011


@pytest.mark.ct(
    test_id="CT-DIGILENT-010",
    category="communication",
    fixture_id="FIXTURE-011",
    fixture_mode="mock",
    description="Send UART data from DIO 1 and receive it on DIO 2",
    outputs="DIO 1",
    wiring="DIO 1 to DIO 2",
)
def test_digilent_uart(fixture_011: Fixture011, ct_result: CTResultRecorder) -> None:
    payload = b"Digilent UART loopback " + bytes(range(64))
    received = fixture_011.digilent.uart_loopback(payload, baudrate=115_200, tx=1, rx=2)
    ct_result.metrics.update({"bytes_sent": len(payload), "bytes_received": len(received)})
    ct_result.statistics.update({"wiring": "DIO 1 to DIO 2", "baudrate": 115_200})
    assert received == payload
