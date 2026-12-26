from .mock_uart import MockUARTInterface


class MockBoardUART(MockUARTInterface):
    """A board that ticks once a second, without waiting for it, and sends back what it gets."""

    def __init__(self) -> None:
        super().__init__(baudrate=115_200)

    def read(self, size: int = -1, timeout_seconds: float = 0) -> bytes:
        return super().read(size)

    def ticks(self, count: int) -> list[tuple[int, float]]:
        return [(number, float(number)) for number in range(1, count + 1)]

    def wait_for(self, text: bytes, timeout_seconds: float) -> bytes:
        return text
