import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-013",
    category="communication",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Transfer SPI data at four clocks with the loopback inside the chip",
    outputs="ADBUS0, 1, and 3, and BDBUS0, 1, and 3",
)
def test_ftdi_spi(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    data = bytes(range(256))
    for frequency in (100_000, 1_000_000, 10_000_000, 30_000_000):
        with ct_result.sub_test(f"{frequency / 1e6:g} MHz"):
            for channel in ftdi.channels:
                with ftdi.spi(channel, frequency, loopback=True) as spi:
                    assert spi.frequency == pytest.approx(frequency, rel=0.01)
                    assert spi.transfer(data) == data, channel
    ct_result.metrics["bytes_per_transfer"] = len(data)
