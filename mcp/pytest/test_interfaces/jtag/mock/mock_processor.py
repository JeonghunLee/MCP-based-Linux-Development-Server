class MockProcessor:
    """An ESP32 that stops, starts, and keeps what is written to its RAM."""

    reset_address = 0x40000400
    free_ram = 0x50000000

    def __init__(self) -> None:
        self.connected = False
        self._state, self._pc, self._ram = "running", 0x400D0000, {}

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def state(self) -> str:
        if not self.connected:
            raise RuntimeError("JTAG is not connected")
        return self._state

    def halt(self) -> None:
        self._state = "halted"

    def resume(self) -> None:
        self._state, self._pc = "running", self._pc + 4

    def reset_and_halt(self) -> None:
        self._state, self._pc = "halted", self.reset_address

    def program_counter(self) -> int:
        return self._pc

    def write_words(self, address: int, words: list[int]) -> None:
        self._ram |= {address + 4 * number: word for number, word in enumerate(words)}

    def read_words(self, address: int, count: int) -> list[int]:
        return [self._ram.get(address + 4 * number, 0) for number in range(count)]
