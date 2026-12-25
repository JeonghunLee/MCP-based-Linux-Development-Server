class MockChipNumber:
    """A board that always answers with the chip number of an Arm Cortex-M debug port."""

    def __init__(self) -> None:
        self.connected = False

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def read_idcodes(self, count: int) -> list[int]:
        if not self.connected:
            raise RuntimeError("JTAG is not connected")
        return [0x4BA00477] * count
