import random

import pytest

from conftest import CTResultRecorder
from fixtures.fixture_012_ftdi import Fixture012, fixture_012


@pytest.mark.ct(
    test_id="CT-FTDI-004",
    category="communication",
    fixture_id="FIXTURE-012",
    fixture_mode="mock",
    description="Loop back fixed and random bit patterns",
)
def test_ftdi_patterns(fixture_012: Fixture012, ct_result: CTResultRecorder) -> None:
    ftdi = fixture_012.ftdi
    patterns = {
        "Zeros": bytes(1024),
        "Ones": b"\xff" * 1024,
        "Alternating": b"\x55\xaa" * 512,
        "Walking one": bytes(1 << index % 8 for index in range(1024)),
        "Random": random.Random(2232).randbytes(1024),
    }
    for name, data in patterns.items():
        with ct_result.sub_test(name):
            for channel in ftdi.channels:
                received = ftdi.loopback(channel, data)
                errors = sum((first ^ second).bit_count() for first, second in zip(data, received, strict=True))
                assert errors == 0, channel
    ct_result.metrics.update({"patterns": len(patterns), "bit_errors": 0})
