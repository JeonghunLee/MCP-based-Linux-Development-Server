import pytest

from conftest import CTResultRecorder
from fixtures.fixture_009_uart_fpga_saleae import Fixture009, fixture_009


@pytest.mark.ct(
    test_id="CT-SOFTCORE-001",
    category="timing",
    fixture_id="FIXTURE-009",
    fixture_mode="mock",
    description="Program the FPGA soft core and measure its UART console",
)
def test_fpga_console_timing(fixture_009: Fixture009, ct_result: CTResultRecorder) -> None:
    uart = fixture_009.uart
    fpga = fixture_009.fpga
    fpga.program("softcore_console.bit")
    banner = b"SOFTCORE READY\r\n"
    uart.write(banner)
    assert uart.read() == banner

    measurement = fixture_009.saleae.measure_uart()
    metrics = measurement.metrics()
    assert metrics["error"] < 0.02
    assert metrics["jitter"] < 0.02
    ct_result.metrics.update(metrics)
    ct_result.statistics.update({"programmed_image": fpga.programmed_image, **measurement.statistics()})
