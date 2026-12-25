import pytest

from conftest import CTResultRecorder
from fixtures.fixture_007_uart_usb_saleae_digilent import Fixture007, fixture_007


@pytest.mark.ct(
    test_id="CT-BRIDGE-001",
    category="communication",
    fixture_id="FIXTURE-007",
    fixture_mode="mock",
    description="Forward USB data to UART and measure both links",
)
def test_usb_uart_bridge(fixture_007: Fixture007, ct_result: CTResultRecorder) -> None:
    usb = fixture_007.usb
    uart = fixture_007.uart
    payload = bytes(range(128))
    usb.write(payload)
    uart.write(usb.read())
    assert uart.read() == payload

    timing = fixture_007.saleae.measure_uart()
    transfer = fixture_007.digilent.measure_usb()
    timing_metrics = timing.metrics()
    assert transfer.bytes_transferred == len(payload)
    assert timing_metrics["error"] < 0.02
    assert timing_metrics["jitter"] < 0.02

    ct_result.metrics.update({f"uart_{name}": value for name, value in timing_metrics.items()})
    ct_result.metrics.update({f"usb_{name}": value for name, value in transfer.metrics().items()})
    ct_result.statistics.update({f"uart_{name}": value for name, value in timing.statistics().items()})
