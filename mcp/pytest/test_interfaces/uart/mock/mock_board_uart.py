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

    def restart(self) -> None:
        self._rx.clear()

    def test(self, name: str, until: bytes, timeout_seconds: float, pause: float = 0) -> bytes:
        return {
            "memory": b"memory free=280000 lowest=270000 largest=110000 stack=4000\r\n",
            "tasks": b"tasks count=5 main=1 echo=2 work=250 IDLE0=990 IDLE1=748\r\n",
            "wifi": b"wifi error=0 networks=3 strongest=-50\r\n",
            "crash": b"Guru Meditation Error: Core  0 panic'ed (StoreProhibited). Exception was unhandled.\r\n"
            b"Backtrace: 0x400d1000:0x3ffb0000 0x400d2000:0x3ffb0020\r\nreset reason=4\r\nboot\r\n",
            "hang": b"Guru Meditation Error: Core  0 panic'ed (Interrupt wdt timeout on CPU0).\r\n"
            b"Backtrace: 0x400d1100:0x3ffb0000 0x400d2000:0x3ffb0020\r\nreset reason=5\r\nboot\r\n",
        }[name]
