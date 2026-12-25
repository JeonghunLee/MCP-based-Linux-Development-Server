"""The chip number (IDCODE) of a real board, through the FT2232H. It reads nothing else and never resets the board."""

from __future__ import annotations

from test_equipments.ftdi.buses import JTAG
from test_equipments.ftdi.hil import HILFTDIController
from test_equipments.settings import instrument

_OUTPUTS = 0x0B  # TCK, TDI, and TMS. TDO stays an input.


def jtag_channel() -> str:
    """Return the letter of the channel that is wired only to JTAG. This is the permission to drive its three inputs."""
    name, entry = instrument("ftdi")
    found = [letter for letter, functions in entry.channels.items() if functions == ["jtag"]]
    if len(found) != 1:
        raise PermissionError(f'{name} needs one channel for JTAG alone, such as A = ["jtag"] in [equipment.{name}.channels].')
    return found[0]


class HILChipNumber:
    def __init__(self) -> None:
        self._ftdi = HILFTDIController()
        self._channel = ""

    def connect(self) -> None:
        letter = jtag_channel()
        self._ftdi.connect()
        self._channel = next(name for name in self._ftdi.channels if name.endswith(letter))
        if _OUTPUTS & self._ftdi._forbidden(self._channel):
            self._ftdi.disconnect()
            raise PermissionError("JTAG would drive a pin that is in input_only_pins")

    def disconnect(self) -> None:
        self._ftdi.disconnect()

    def read_idcodes(self, count: int) -> list[int]:
        """Read the number several times. All pins are inputs again afterwards."""
        with self._ftdi.session(self._channel) as session:
            jtag = JTAG(session)
            return [jtag.read_idcode() for _ in range(count)]
