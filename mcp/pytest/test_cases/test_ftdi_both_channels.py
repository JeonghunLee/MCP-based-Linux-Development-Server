import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-010",
    category="communication",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Use channels A and B at the same time with different data",
)
def test_ftdi_both_channels(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    if len(ftdi.channels) < 2:
        pytest.skip(f"the {ftdi.chip} has only one channel")
    first, second = ftdi.channels
    data = bytes(range(256)) * 2
    inverted = bytes(value ^ 0xFF for value in data)
    rounds = 20
    with ct_result.sub_test("Both channels"), ftdi.session(first) as one, ftdi.session(second) as two:
        for _ in range(rounds):
            assert one.loopback(data) == data, first
            assert two.loopback(inverted) == inverted, second
    ct_result.metrics.update({"rounds": rounds, "bytes_per_channel": rounds * len(data)})
