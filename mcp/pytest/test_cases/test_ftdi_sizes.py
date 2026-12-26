import pytest

from conftest import CTResultRecorder
from single_parts import Ftdi


@pytest.mark.ct(
    test_id="CT-FTDI-003",
    category="communication",
    equipment="FT2232H",
    fixture_mode="mock",
    description="Loop back transfers around the USB packet limits",
)
def test_ftdi_sizes(ftdi: Ftdi, ct_result: CTResultRecorder) -> None:
    sizes = (1, 2, 63, 64, 65, 510, 511, 512, 513, 1023, 1024)
    for channel in ftdi.channels:
        with ct_result.sub_test(channel), ftdi.session(channel) as session:
            for size in sizes:
                data = bytes(index * 7 % 256 for index in range(size))
                assert session.loopback(data) == data, f"{size} bytes"
    ct_result.metrics.update({"sizes": len(sizes), "largest_bytes": max(sizes)})
