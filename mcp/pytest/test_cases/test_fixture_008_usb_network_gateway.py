import pytest

from conftest import CTResultRecorder
from fixtures.fixture_008_usb_network_digilent import Fixture008, fixture_008


@pytest.mark.ct(
    test_id="CT-GATEWAY-001",
    category="communication",
    fixture_id="FIXTURE-008",
    fixture_mode="mock",
    description="Forward USB data to the network and check every packet",
)
def test_usb_network_gateway(fixture_008: Fixture008, ct_result: CTResultRecorder) -> None:
    usb = fixture_008.usb
    network = fixture_008.network
    messages = [f"sensor={index}".encode() for index in range(8)]
    for message in messages:
        usb.write(message)
        network.write(usb.read())
        assert network.read() == message
    assert [packet.data for packet in network.packets] == messages

    transfer = fixture_008.digilent.measure_usb()
    assert transfer.bus_voltage == pytest.approx(5.0, abs=0.25)
    ct_result.metrics.update(
        {
            "message_count": len(messages),
            "bytes_forwarded": sum(len(packet.data) for packet in network.packets),
            "network_latency_ms": max(packet.latency_ms for packet in network.packets),
            "usb_bus_voltage": transfer.bus_voltage,
            "integrity_error": 0.0,
        }
    )
    ct_result.statistics.update({"usb_transfers": len(usb.transfers), "network_packets": len(network.packets)})
