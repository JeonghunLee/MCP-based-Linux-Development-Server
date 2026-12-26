from statistics import mean

import pytest

from sub_mcp.equipment.capture_svg import line_chart
from test_equipments.wifi_sniffer.frames import HEADER, frames_of, pcap

from conftest import CTResultRecorder
from fixtures.fixture_026_wifi_sniffer import Fixture026, fixture_026


@pytest.mark.ct(
    test_id="CT-SNIFFER-001",
    category="communication",
    fixture_id="FIXTURE-026",
    fixture_mode="mock",
    description="Receive Wi-Fi frames through USB: complete, in the order of time, and only of the chosen channel",
)
def test_frames(fixture_026: Fixture026, ct_result: CTResultRecorder) -> None:
    sniffer = fixture_026.sniffer
    frames = fixture_026.listen()
    skipped = sniffer.reader.skipped
    frames += fixture_026.listen()
    ct_result.statistics.update({"frames": len(frames), "skipped_at_the_start_bytes": skipped})
    with ct_result.sub_test("Frames arrive"):
        assert frames
    with ct_result.sub_test("Nothing is damaged after the start"):
        assert sniffer.reader.skipped == skipped
    with ct_result.sub_test("The time never goes back"):
        assert all(first.seconds <= second.seconds for first, second in zip(frames, frames[1:]))
    with ct_result.sub_test("Only the chosen channel"):
        assert {frame.channel for frame in frames} == {sniffer.channel}


@pytest.mark.ct(
    test_id="CT-SNIFFER-002",
    category="functional",
    fixture_id="FIXTURE-026",
    fixture_mode="mock",
    description="Hear the target board, and measure how strong its signal is",
    picture="The signal of the board over time. Closer to 0 is stronger: -50 dBm is good, and below -80 dBm frames get lost. A sudden step means that the board, its antenna, or something between them has moved.",
)
def test_signal(fixture_026: Fixture026, ct_result: CTResultRecorder) -> None:
    sniffer = fixture_026.sniffer
    frames = frames_of(fixture_026.listen(), sniffer.board)
    with ct_result.sub_test("The board is heard"):
        assert len(frames) > 1
    signals = [frame.signal for frame in frames]
    ct_result.statistics.update({"frames": len(frames), "signal_dbm": mean(signals), "weakest_dbm": min(signals)})
    times = [frame.seconds - frames[0].seconds for frame in frames]
    picture = line_chart("Signal of the board", "Time (s)", "Signal (dBm)", [("Board", times, signals)])
    with ct_result.sub_test("The signal is strong enough", picture):
        assert mean(signals) > -80


@pytest.mark.ct(
    test_id="CT-SNIFFER-003",
    category="functional",
    fixture_id="FIXTURE-026",
    fixture_mode="mock",
    description="The target board sends a frame again when nobody answers, and never one that is for everyone",
)
def test_repeated_frames(fixture_026: Fixture026, ct_result: CTResultRecorder) -> None:
    frames = frames_of(fixture_026.listen(), fixture_026.sniffer.board)
    groups = {"to_everyone": [], "without_answer": []}
    for frame in frames:
        groups["to_everyone" if frame.to_everyone else "without_answer"].append(frame.repeated)
    with ct_result.sub_test("Both kinds are heard"):
        assert all(groups.values())
    shares = {f"{name}_repeated_percent": 100 * sum(repeated) / len(repeated) for name, repeated in groups.items()}
    ct_result.statistics.update({name: len(repeated) for name, repeated in groups.items()} | shares)
    with ct_result.sub_test("A frame to everyone is not repeated"):
        assert not any(groups["to_everyone"])
    with ct_result.sub_test("A frame without an answer is repeated"):
        assert any(groups["without_answer"])


@pytest.mark.ct(
    test_id="CT-SNIFFER-004",
    category="functional",
    fixture_id="FIXTURE-026",
    fixture_mode="mock",
    description="A recording has only the frames of the target board, without content and without other addresses",
)
def test_recording(fixture_026: Fixture026, ct_result: CTResultRecorder) -> None:
    sniffer = fixture_026.sniffer
    everything = fixture_026.listen()
    others = {frame.sender for frame in everything} - {sniffer.board, b""}
    receivers = {frame.content[4:10] for frame in everything if not frame.content[4] & 1} - {sniffer.board}
    kept = frames_of(everything, sniffer.board)
    recording = pcap(kept)
    ct_result.statistics.update({"heard": len(everything), "recorded": len(kept)})
    with ct_result.sub_test("The board is recorded"):
        assert kept and len(recording) == 24 + len(kept) * (16 + HEADER)
    with ct_result.sub_test("No other address is recorded"):
        assert not any(address in recording for address in others | receivers)
