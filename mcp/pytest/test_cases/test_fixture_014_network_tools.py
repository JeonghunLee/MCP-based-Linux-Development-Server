import pytest

from conftest import CTResultRecorder
from fixtures.fixture_014_network_tcpdump_perf import Fixture014, fixture_014

CONNECTIONS = 5


@pytest.mark.ct(
    test_id="CT-NETWORK-002",
    category="communication",
    fixture_id="FIXTURE-014",
    fixture_mode="mock",
    description="Connect 5 times to the SSH port of the target board, and record the packets and the CPU time",
)
def test_network(fixture_014: Fixture014, ct_result: CTResultRecorder) -> None:
    network, greetings = fixture_014.network, []
    for number in range(CONNECTIONS):
        if number:  # the fixture has made the first connection
            network.disconnect()
            network.connect()
        greetings.append(network.read())
    packets, functions = fixture_014.tcpdump.stop(), fixture_014.perf.stop()
    ct_result.metrics.update({"connections": len(greetings), "slowest_connection_ms": round(max(network.latencies_ms), 2)})
    ct_result.statistics.update({"packets": packets[0] if packets else "none", "functions": "; ".join(functions[:3])})
    with ct_result.sub_test("The board greets every time"):
        assert all(greeting.startswith(b"SSH-") for greeting in greetings), greetings
    with ct_result.sub_test("tcpdump has seen every connection"):
        assert packets and packets[0].endswith(f"in {CONNECTIONS} connections"), packets
