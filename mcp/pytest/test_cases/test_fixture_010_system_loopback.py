import pytest

from conftest import CTResultRecorder
from fixtures.fixture_010_full_system import Fixture010, fixture_010


@pytest.mark.ct(
    test_id="CT-SYSTEM-001",
    category="functional",
    fixture_id="FIXTURE-010",
    fixture_mode="mock",
    description="Check every interface and instrument in one system test",
)
def test_system_loopback(fixture_010: Fixture010, ct_result: CTResultRecorder) -> None:
    fixture_010.fpga.program("system_test.bit")
    links = {
        "uart": fixture_010.uart,
        "usb": fixture_010.usb,
        "network": fixture_010.network,
        "jtag": fixture_010.jtag,
    }
    for name, link in links.items():
        payload = f"{name} system check".encode()
        assert link.write(payload) == len(payload)
        assert link.read() == payload, name

    timing = fixture_010.saleae.measure_uart().metrics()
    transfer = fixture_010.digilent.measure_usb()
    assert timing["error"] < 0.02
    ct_result.metrics.update(
        {
            "links_checked": len(links),
            "uart_error": timing["error"],
            "uart_jitter": timing["jitter"],
            "usb_bus_voltage": transfer.bus_voltage,
            "network_latency_ms": fixture_010.network.packets[-1].latency_ms,
            "integrity_error": 0.0,
        }
    )
    ct_result.statistics.update({"programmed_image": fixture_010.fpga.programmed_image, "links": ", ".join(links)})
