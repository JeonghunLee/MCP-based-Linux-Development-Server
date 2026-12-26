import pytest

from conftest import CTResultRecorder
from fixtures.fixture_027_digilent_wave_scope import Fixture027, fixture_027
from test_equipments.digilent.captures import scope_waves


@pytest.mark.ct(
    test_id="CT-DIGILENT-007",
    category="functional",
    fixture_id="FIXTURE-027",
    fixture_mode="mock",
    description="Measure DC, AC RMS, and true RMS of a known signal with the voltmeter",
    picture="The known signal for the voltmeter: a sine wave of 1 V that is moved up by 0.5 V. So its middle must be at 0.5 V, not at 0 V.",
    outputs="W1",
    wiring="W1 to 1+, GND to 1-",
)
def test_digilent_voltmeter(fixture_027: Fixture027, ct_result: CTResultRecorder) -> None:
    fixture_027.digilent.start_wave(frequency=1_000, amplitude=1.0, offset=0.5)
    capture = fixture_027.digilent.capture_scope(samples=8_000)
    voltage = capture.voltage(0)
    ct_result.metrics.update({"dc_v": voltage.dc, "ac_rms_v": voltage.ac_rms, "true_rms_v": voltage.true_rms})
    ct_result.statistics.update({"wiring": "W1 to 1+, GND to 1-"})
    with ct_result.sub_test("DC", scope_waves(capture, "Voltmeter input: 1 kHz, 1 V, 0.5 V offset", (0,))):
        assert voltage.dc == pytest.approx(0.5, abs=0.05)
    with ct_result.sub_test("AC RMS"):
        assert voltage.ac_rms == pytest.approx(0.7071, rel=0.05)
    with ct_result.sub_test("True RMS"):
        assert voltage.true_rms == pytest.approx(0.866, rel=0.05)
