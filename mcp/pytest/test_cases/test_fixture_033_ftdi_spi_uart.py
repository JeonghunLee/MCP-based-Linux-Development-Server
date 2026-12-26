import pytest

from conftest import CTResultRecorder
from fixtures.fixture_033_ftdi_spi_uart import Fixture033, fixture_033

ROUNDS = 5


@pytest.mark.ct(
    test_id="CT-FTDI-017",
    category="communication",
    fixture_id="FIXTURE-033",
    fixture_mode="mock",
    description="Keep SPI open on one channel while the other one sends UART data: neither changes the data of the other",
    outputs="ADBUS0, 1, and 3, and BDBUS0",
    wiring="BDBUS0 (TXD) to BDBUS1 (RXD)",
)
def test_ftdi_spi_and_uart(fixture_033: Fixture033, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_033.ftdi
    first, second = ftdi.channels
    with ftdi.spi(first, 1_000_000, loopback=True) as spi:
        for number in range(1, ROUNDS + 1):
            up, down = bytes(range(number, 200)), bytes(range(200, number, -1))
            with ct_result.sub_test(f"Round {number}"):
                assert spi.transfer(up) == up, "SPI before the UART"
                assert ftdi.uart_loopback(second, down, 115_200) == down, "UART"
                assert spi.transfer(down) == down, "SPI after the UART"
    ct_result.metrics["rounds"] = ROUNDS
