import pytest

from conftest import CTResultRecorder
from fixtures.fixture_023_saleae import Fixture023, fixture_023

DIGITAL, ANALOG = range(4), range(2)  # every Saleae has these channels


@pytest.mark.ct(
    test_id="CT-SALEAE-001",
    category="functional",
    fixture_id="FIXTURE-023",
    fixture_mode="mock",
    description="Record four digital channels of a Saleae with open inputs",
    picture="Four digital inputs with nothing connected. Each line should stay low. A line that changes has a wire connected.",
)
def test_saleae_digital(fixture_023: Fixture023, ct_result: CTResultRecorder) -> None:
    capture = fixture_023.saleae.capture(DIGITAL, [])
    ct_result.metrics.update({"channels": len(capture.digital), "seconds": capture.seconds})
    ct_result.statistics.update({f"D{channel}_edges": len(changes) - 1 for channel, changes in capture.digital.items()})
    with ct_result.sub_test("Open digital inputs", capture.digital_waves("Open digital inputs")):
        assert list(capture.digital) == list(DIGITAL)


@pytest.mark.ct(
    test_id="CT-SALEAE-002",
    category="functional",
    fixture_id="FIXTURE-023",
    fixture_mode="mock",
    description="Record two analog channels of a Saleae with open inputs, and measure their noise",
    picture="The noise of two analog inputs with nothing connected. It should stay close to 0 V. A large wave means that a wire is still connected.",
)
def test_saleae_analog(fixture_023: Fixture023, ct_result: CTResultRecorder) -> None:
    capture = fixture_023.saleae.capture([], ANALOG)
    ct_result.statistics.update({name: round(value, 4) for name, value in capture.metrics().items()})
    noise = {channel: max(volts) - min(volts) for channel, (_, volts) in capture.analog.items()}
    ct_result.metrics["noise_volt"] = round(max(noise.values()), 4)
    with ct_result.sub_test("Open analog inputs", capture.analog_waves("Open analog inputs")):
        assert list(noise) == list(ANALOG) and max(noise.values()) < 1, noise


@pytest.mark.ct(
    test_id="CT-SALEAE-003",
    category="communication",
    fixture_id="FIXTURE-023",
    fixture_mode="mock",
    description="Decode a UART of 115200 baud on channel 0 of a Saleae",
    wiring="a UART that sends text to channel 0, and GND",
)
def test_saleae_decoder(fixture_023: Fixture023, ct_result: CTResultRecorder) -> None:
    rows = fixture_023.saleae.decode("Async Serial", {"Input Channel": 0, "Bit Rate (Bits/s)": 115200}, [0])
    values = bytes(int(row["data"], 16) for row in rows if row.get("data"))
    ct_result.metrics.update({"decoded_rows": len(rows), "errors": sum(bool(row.get("error")) for row in rows)})
    ct_result.statistics["text"] = values[:60].decode("ascii", errors="replace").strip()
    with ct_result.sub_test("Bytes are decoded"):
        assert values
    with ct_result.sub_test("No byte has an error"):
        assert ct_result.metrics["errors"] == 0
