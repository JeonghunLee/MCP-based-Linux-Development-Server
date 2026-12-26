"""Reads the instruments of this server from pytest.test_equipments.<name>.toml, so that no test has its numbers."""

from main_mcp.config import DeviceEntry, load_config

FT2232H = "0403:6010"


def instrument(kind: str) -> tuple[str, DeviceEntry]:
    """Return the name and the settings of the only instrument of a kind: "ftdi" for an FT2232H, or "digilent"."""
    found = {
        name: entry for name, entry in load_config().devices.items()
        if (entry.digilent if kind == "digilent" else entry.usb_id == FT2232H and not entry.digilent)
    }  # fmt: skip
    if len(found) != 1:
        raise RuntimeError(f"pytest.test_equipments.{kind}.toml needs exactly one instrument for these tests, not {len(found)}.")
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
