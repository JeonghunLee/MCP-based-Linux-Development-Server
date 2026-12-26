"""In which functions the firmware of a real board spends its time, sampled through JTAG."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from test_equipments.settings import board_with


def firmware_of(board: str) -> Path:
    """Return the firmware of the pipeline that has the name of the board."""
    from main_mcp.config import load_pipelines

    pipeline = load_pipelines()[0].get(board)
    if not pipeline or not pipeline.firmware:
        raise RuntimeError(f"No pipeline {board} with a firmware, so the names of the functions are unknown.")
    firmware = Path(pipeline.directory) / pipeline.firmware
    if not firmware.is_file():
        raise RuntimeError(f"The firmware is not built. Run: lnxdev-pipeline run {board} --approved")
    return firmware


class FirmwareProfiler:
    def __init__(self) -> None:
        self._name, self._entry = board_with("openocd")

    def connect(self) -> None:
        self._firmware = firmware_of(self._name)

    def disconnect(self) -> None:
        pass

    def profile(self, seconds: float) -> dict[str, Counter[str]]:
        """Return how often each function was running, for each processor."""
        from sub_mcp.debug.openocd import profile

        return profile(self._entry.openocd, self._firmware, seconds)


class MockFirmwareProfiler:
    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def profile(self, seconds: float) -> dict[str, Counter[str]]:
        return {"cpu0": Counter({"esp_cpu_wait_for_intr": 99, "tick": 1}), "cpu1": Counter({"esp_cpu_wait_for_intr": 75, "busy": 25})}
