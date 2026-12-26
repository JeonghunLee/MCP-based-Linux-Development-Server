from .mock_network import MockNetworkInterface


class MockBoardNetwork(MockNetworkInterface):
    """A board whose SSH port greets each connection."""

    def __init__(self) -> None:
        super().__init__(port=22)
        self.latencies_ms: list[float] = []

    def connect(self) -> None:
        super().connect()
        self.latencies_ms.append(self.latency_ms)
        self._rx.extend(b"SSH-2.0-mock\r\n")
