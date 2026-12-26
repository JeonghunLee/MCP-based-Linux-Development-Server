from __future__ import annotations

from collections.abc import Callable, Sequence

from ..captures import SaleaeCapture


class MockLogic2:
    """A Saleae without signals, and a UART that sends "tick" when a protocol is decoded."""

    seconds = 0.5

    def connect(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def capture(self, digital: Sequence[int], analog: Sequence[int], during: Callable[[], None] = lambda: None) -> SaleaeCapture:
        during()
        times = [number / 1000 for number in range(500)]
        noise = [0.01 * (number % 3 - 1) for number in range(500)]
        return SaleaeCapture(self.seconds, {channel: [(0.0, 0)] for channel in digital}, {channel: (times, noise) for channel in analog})

    def decode(self, analyzer: str, settings: dict[str, object], digital: Sequence[int]) -> list[dict[str, str]]:
        return [{"type": "data", "data": f"0x{value:02X}"} for value in b"tick\r\n"]
