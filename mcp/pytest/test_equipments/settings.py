"""Reads the instruments of this server from pytest.test_equipments.<name>.toml, so that no test has its numbers."""

import os

from main_mcp.config import DeviceEntry, load_config
from sub_mcp.equipment.usb import CHIPS, FTDI

SNIFFER = "303a:4001"  # an ESP32-S3 that sends the frames through its own USB port
MPSSE = {f"{FTDI}:{product}" for product, (_, spi_i2c) in CHIPS.items() if spi_i2c}  # FT2232H, FT4232H, and FT232H


def instrument(kind: str) -> tuple[str, DeviceEntry]:
    """Return the name and the settings of an instrument: "ftdi" for a chip with MPSSE, "digilent", "saleae", or "wifi_sniffer".

    If there are several, it is the one that [uses_hil] in tests.toml names for this test, which is also locked.
    """
    found = {
        name: entry for name, entry in load_config().devices.items()
        if (entry.digilent if kind == "digilent" else entry.logic2 if kind == "saleae" else entry.usb_id == SNIFFER if kind == "wifi_sniffer" else entry.usb_id in MPSSE and not entry.digilent)
    }  # fmt: skip
    if len(found) > 1:
        used = os.environ.get("EQUIPMENTS", "").split(",")
        found = {name: entry for name, entry in found.items() if name in used} or found
    if len(found) != 1:
        raise RuntimeError(f"pytest.test_equipments.{kind}.toml needs exactly one instrument for these tests, not {len(found)}. With several, name one in [uses_hil] of tests.toml.")
    return next(iter(found.items()))


def board_with(connection: str, kind: str = "ftdi") -> tuple[str, DeviceEntry]:
    """Return the one board that is connected through an instrument and has "serial" or "openocd" in devices.toml."""
    name, _ = instrument(kind)
    found = {device: entry for device, entry in load_config().devices.items() if getattr(entry, connection) and name in entry.equipments}
    if len(found) != 1:
        raise PermissionError(
            f'These tests need one board with {connection} and equipments = ["{name}"] in devices.toml. Found: {", ".join(found) or "none"}.'
        )
    return next(iter(found.items()))


def require_outputs(kind: str, function: str) -> None:
    """Refuse to drive a pin or a supply, unless the settings of the instrument allow it."""
    name, entry = instrument(kind)
    if not entry.allow_outputs:
        raise PermissionError(f"{function} drives pins of {name}. Check the wiring, then set allow_outputs = true for it.")
