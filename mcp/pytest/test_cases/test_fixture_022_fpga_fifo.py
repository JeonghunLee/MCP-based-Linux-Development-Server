import random

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_022_fpga_simulation import Fixture022, fixture_022
from test_tools.fpga_simulation import Simulation

LOOPBACK, PATTERN, VECTORS, CAPTURE = range(4)  # the modes of fpga/fifo_link.v
PINS = ["clk", "rxf_n", "oe_n", "rd_n", "txe_n", "wr_n"]


def link(fixture: Fixture022, ct_result: CTResultRecorder, mode: int, send: bytes, receive: int, pauses: bool = False) -> tuple[bytes, Simulation]:
    """Send bytes to the FPGA, and return its answer. The data pins must never have two outputs."""
    result = fixture.fpga.run("fifo_link", mode=mode, send=send.hex(), receive=receive, pauses=pauses)
    received, name = bytes.fromhex(result.answer["received"]), "with pauses" if pauses else "without pauses"
    ct_result.metrics[f"megabytes_per_second_{name.replace(' ', '_')}"] = round(len(received) / result.answer["ns"] * 1000, 1)
    with ct_result.sub_test(f"Pins of the FIFO, {name}", result.waves(f"Pins of the FIFO, {name}", PINS, 0, 1500)):
        assert result.answer["contention"] == 0 and result.answer["not_taken"] == 0
    return received, result


@pytest.mark.ct(
    test_id="CT-FPGA-003",
    category="communication",
    fixture_id="FIXTURE-022",
    fixture_mode="mock",
    description="FIFO of an FT2232H and a simulated FPGA: 4096 random bytes come back, also with pauses",
    picture="The pins between the adapter and the FPGA; low means active. The FPGA reads while oe_n and rd_n are low, and writes while wr_n is low. oe_n and wr_n must never be low together, because then two outputs would work against each other.",
)
def test_fifo_loopback(fixture_022: Fixture022, ct_result: CTResultRecorder) -> None:
    data = random.Random(7).randbytes(4096)
    for pauses in (False, True):
        received, _ = link(fixture_022, ct_result, LOOPBACK, data, len(data), pauses)
        wrong = sum(a != b for a, b in zip(data, received)) + len(data) - len(received)
        ct_result.metrics["wrong_bytes"] = ct_result.metrics.get("wrong_bytes", 0) + wrong
        with ct_result.sub_test("Every byte comes back" + (" with pauses" if pauses else "")):
            assert received == data


@pytest.mark.ct(
    test_id="CT-FPGA-004",
    category="communication",
    fixture_id="FIXTURE-022",
    fixture_mode="mock",
    description="FIFO of an FT2232H and a simulated FPGA: a counter arrives without lost bytes, also with pauses",
    picture="The pins between the adapter and the FPGA; low means active. The FPGA reads while oe_n and rd_n are low, and writes while wr_n is low. oe_n and wr_n must never be low together, because then two outputs would work against each other.",
)
def test_fifo_pattern(fixture_022: Fixture022, ct_result: CTResultRecorder) -> None:
    for pauses in (False, True):
        received, _ = link(fixture_022, ct_result, PATTERN, b"", 4096, pauses)
        lost = [index for index, value in enumerate(received) if value != index % 256]
        with ct_result.sub_test("No byte is lost" + (" with pauses" if pauses else "")):
            assert len(received) == 4096 and not lost, f"first wrong byte: {lost[:1]}, {len(received)} bytes"


@pytest.mark.ct(
    test_id="CT-FPGA-005",
    category="functional",
    fixture_id="FIXTURE-022",
    fixture_mode="mock",
    description="FIFO of an FT2232H and a simulated FPGA: all 256 inputs of a multiplier give the right result",
    picture="The pins between the adapter and the FPGA; low means active. The FPGA reads while oe_n and rd_n are low, and writes while wr_n is low. oe_n and wr_n must never be low together, because then two outputs would work against each other.",
)
def test_fifo_vectors(fixture_022: Fixture022, ct_result: CTResultRecorder) -> None:
    inputs = bytes(range(256))
    received, _ = link(fixture_022, ct_result, VECTORS, inputs, len(inputs))
    expected = bytes((value >> 4) * (value & 15) for value in inputs)
    ct_result.metrics["vectors"] = len(received)
    with ct_result.sub_test("Every result is right"):
        assert received == expected


@pytest.mark.ct(
    test_id="CT-FPGA-006",
    category="functional",
    fixture_id="FIXTURE-022",
    fixture_mode="mock",
    description="FIFO of an FT2232H and a simulated FPGA: signals inside the FPGA are recorded and sent",
    picture="The pins between the adapter and the FPGA; low means active. The FPGA reads while oe_n and rd_n are low, and writes while wr_n is low. oe_n and wr_n must never be low together, because then two outputs would work against each other.",
)
def test_fifo_capture(fixture_022: Fixture022, ct_result: CTResultRecorder) -> None:
    received, result = link(fixture_022, ct_result, CAPTURE, b"\x01", 32)
    ct_result.metrics["samples"] = len(received)
    with ct_result.sub_test("32 samples without a gap"):
        assert len(received) == 32 and all((after - before) % 256 == 1 for before, after in zip(received, received[1:])), received.hex()
    with ct_result.sub_test("They are the values that the simulator shows inside the FPGA"):
        recorded = [value for _, value in result.signals["inside"]]
        assert received[0] in recorded and bytes(recorded[recorded.index(received[0]):][:32]) == received
