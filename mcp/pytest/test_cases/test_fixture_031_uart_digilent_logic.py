import pytest

from conftest import CTResultRecorder
from fixtures.fixture_031_uart_digilent_logic import Fixture031, fixture_031
from test_equipments.digilent.captures import logic_waves


@pytest.mark.ct(
    test_id="CT-UART-005",
    category="timing",
    fixture_id="FIXTURE-031",
    fixture_mode="mock",
    description="Send text through the UART, and check its bits and their time with the logic analyzer of a Digilent",
    picture="The TX pin of the UART. High is idle, and each byte begins with a low start bit. All single bits should have the same width. A narrower or wider one is an error of the clock.",
)
def test_uart_bits(fixture_031: Fixture031, ct_result: CTResultRecorder) -> None:
    uart, text = fixture_031.uart, b"UART-OK"
    uart.write(text)
    capture = fixture_031.digilent.capture_logic(sample_rate=5e6)
    baudrate = 1 / capture.shortest_pulse(0)
    ct_result.metrics.update({"baudrate": baudrate, "error_percent": abs(baudrate / uart.baudrate - 1) * 100})
    with ct_result.sub_test("Time of one bit", logic_waves(capture, "TX of the UART, 115200 baud", (0,), 3500)):
        assert baudrate == pytest.approx(uart.baudrate, rel=0.03)
    with ct_result.sub_test("Same data on the wire"):
        assert capture.decode_uart(0, uart.baudrate) == text
