"""An imitated thermal camera of 160 x 120 pixels that looks at a board whose processor warms up."""

import math
import random

from sub_mcp.equipment.thermal import Area, ThermalImage

AMBIENT = 25.0
TIME_CONSTANT = 40.0  # seconds
NOISE = 0.05  # degree Celsius; typical is 0.05 or less for the noise of a camera
PARTS = {  # center x and y, size in pixels, and rise at full load
    "cpu": (60, 50, 12, 45.0),
    "power": (120, 80, 7, 28.0),
    "memory": (90, 45, 8, 14.0),
}


class MockThermalCamera:
    def __init__(self) -> None:
        self.connected = False
        self.areas = [Area(name, x - size, y - size, 2 * size, 2 * size) for name, (x, y, size, _) in PARTS.items()]
        self._seconds = 0.0
        self._random = random.Random(13)

    def connect(self) -> None:
        self.connected = True

    def disconnect(self) -> None:
        self.connected = False

    def wait(self, seconds: float) -> None:
        """Let the board work at full load for some time. The mock does not really wait."""
        self._seconds += seconds

    def capture(self) -> ThermalImage:
        if not self.connected:
            raise RuntimeError("The thermal camera is not connected")
        load = 1 - math.exp(-self._seconds / TIME_CONSTANT)
        return ThermalImage(tuple(tuple(self._pixel(x, y, load) for x in range(160)) for y in range(120)))

    def _pixel(self, x: int, y: int, load: float) -> float:
        rise = sum(
            most / (1 + (max(abs(x - left), abs(y - top)) / size) ** 4) for left, top, size, most in PARTS.values()
        )
        return round(AMBIENT + rise * load + self._random.gauss(0, NOISE), 2)
