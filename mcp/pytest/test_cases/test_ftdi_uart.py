import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-016",
    category="communication",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Send UART data from TXD to RXD at five baud rates",
    outputs="BDBUS0",
    wiring="BDBUS0 (TXD) to BDBUS1 (RXD)",
)
def test_ftdi_uart(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    data = bytes(range(256))
    ct_result.statistics["wiring"] = "TXD to RXD of " + ftdi.channels[-1]
    for baudrate in (9_600, 115_200, 460_800, 921_600, 3_000_000):
        with ct_result.sub_test(f"{baudrate} baud"):
            assert ftdi.uart_loopback(ftdi.channels[-1], data, baudrate) == data
    ct_result.metrics["bytes_per_rate"] = len(data)
