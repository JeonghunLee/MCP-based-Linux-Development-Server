"""Tell apart the USB adapters of the server, such as FTDI chips, without opening them.

Linux has read their descriptions already when they were connected. Reading these files does not disturb a program
that uses the device.
"""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

SYSFS = Path("/sys/bus/usb/devices")
BY_ID = Path("/dev/serial/by-id")
FTDI = "0403"
# Name, and whether the chip can also do SPI, I2C, and JTAG. FTDI sells the chips with these numbers, but the maker of
# an adapter can change them. The FT2232D has the number of the FT2232H, but another version of the device.
CHIPS = {
    "6001": ("FT232R", False),
    "6010": ("FT2232H", True),
    "6011": ("FT4232H", True),
    "6014": ("FT232H", True),
    "6015": ("FT-X", False),
}
OLD_FT2232 = "0500"  # bcdDevice of the FT2232D; that of the FT2232H is 0700
_MPSSE = ["uart", "spi", "i2c", "jtag"]  # one of them at a time


@dataclass(frozen=True)
class FtdiChip:
    """What a chip can do, from the data sheets of FTDI."""

    name: str  # in the settings
    channels: dict[str, list[str]]
    limits: str

    @property
    def is_instrument(self) -> bool:
        """A chip that can only do UART is just the serial port of a board."""
        return any(len(functions) > 1 for functions in self.channels.values())


FTDI_CHIPS = {
    "FT232R": FtdiChip("ft232r", {"A": ["uart"]}, "UART up to 3 Mbaud"),
    "FT-X": FtdiChip("ft-x", {"A": ["uart"]}, "UART up to 3 Mbaud"),
    "FT2232D": FtdiChip("ft2232d", {"A": _MPSSE, "B": ["uart"]}, "UART up to 3 Mbaud, clock of SPI and JTAG up to 6 MHz"),
    "FT2232H": FtdiChip("ft2232", {"A": _MPSSE, "B": _MPSSE}, "UART up to 12 Mbaud, clock of SPI and JTAG up to 30 MHz"),
    "FT4232H": FtdiChip(
        "ft4232", {"A": _MPSSE, "B": _MPSSE, "C": ["uart"], "D": ["uart"]},
        "UART up to 12 Mbaud, clock of SPI and JTAG up to 30 MHz",
    ),
    "FT232H": FtdiChip("ft232h", {"A": _MPSSE}, "UART up to 12 Mbaud, clock of SPI and JTAG up to 30 MHz"),
}  # fmt: skip


@dataclass
class UsbAdapter:
    kind: str  # "digilent", "ftdi", or "serial" for a UART adapter of another maker
    id: str  # vendor and product, for example 0403:6014; different devices can have the same one
    chip: str  # of FTDI, or ""
    maker: str
    product: str
    serial_number: str
    unique: bool  # False if the serial number is missing or another adapter with the same id has it too
    spi_i2c: bool  # the chip can do it; it does not mean that something is connected
    ports: list[str]  # for serial in devices.toml, one for each UART channel


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""  # not every device has every text, and it can be unplugged meanwhile


def _ports(device: Path) -> list[str]:
    """Return the serial ports, with the name that stays the same after a restart if there is one."""
    names = {link.resolve().name: str(link) for link in sorted(BY_ID.glob("*"))} if BY_ID.is_dir() else {}
    found = [tty for interface in device.glob(f"{device.name}:*") for tty in interface.glob("ttyUSB*")]
    found += [tty for interface in device.glob(f"{device.name}:*") for tty in interface.glob("tty/ttyACM*")]
    # The interface at the end, for example 1-2:1.0, is the channel of the chip.
    found.sort(key=lambda tty: (int(re.search(r"\.(\d+)$", _interface(tty, device))[1]), tty.name))
    return [names.get(tty.name, f"/dev/{tty.name}") for tty in found]


def _interface(tty: Path, device: Path) -> str:
    return tty.relative_to(device).parts[0]


def read_adapters() -> list[UsbAdapter]:
    adapters = []
    for device in sorted(SYSFS.glob("*")):
        if ":" in device.name or not (vendor := _read(device / "idVendor").lower()):
            continue  # an interface, not a device
        product_id, maker = _read(device / "idProduct").lower(), _read(device / "manufacturer")
        product, ports = _read(device / "product"), _ports(device)
        # Digilent uses FTDI chips with the numbers of FTDI, so only the texts tell them apart.
        digilent = "digilent" in f"{maker} {product}".lower()
        if not digilent and vendor != FTDI and not ports:
            continue  # a keyboard, a hub, ...
        chip, spi_i2c = CHIPS.get(product_id, ("", False)) if vendor == FTDI else ("", False)
        if chip == "FT2232H" and _read(device / "bcdDevice") == OLD_FT2232:
            chip = "FT2232D"
        adapters.append(
            UsbAdapter(
                kind="digilent" if digilent else "ftdi" if vendor == FTDI else "serial",
                id=f"{vendor}:{product_id}",
                chip=chip,
                maker=maker,
                product=product,
                serial_number=_read(device / "serial"),
                unique=True,
                spi_i2c=spi_i2c,
                ports=ports,
            )
        )
    known = Counter((adapter.id, adapter.serial_number) for adapter in adapters)
    for adapter in adapters:
        adapter.unique = bool(adapter.serial_number) and known[adapter.id, adapter.serial_number] == 1
    return adapters


def digilent_addresses() -> set[tuple[int, int]]:
    """Return the bus and the address of each Digilent device, so that nobody opens it as an FT232H."""
    return {
        (int(_read(path / "busnum")), int(_read(path / "devnum"))) for path in SYSFS.glob("*")
        if _read(path / "busnum") and "digilent" in (_read(path / "manufacturer") + _read(path / "product")).lower()
    }  # fmt: skip


def digilent_error(number: str) -> str:
    """Return why a Digilent device cannot be used, or "". number is "auto" or a serial number."""
    numbers = [adapter.serial_number for adapter in read_adapters() if adapter.kind == "digilent"]
    if not numbers:
        return "No Digilent device is connected to the server."
    if number == "auto":
        return "" if len(numbers) == 1 else f"{len(numbers)} Digilent devices are connected. Set the serial number."
    return "" if number in numbers else "The Digilent device with this serial number is not connected."


def adapter_of(port: str) -> UsbAdapter | None:
    """Return the adapter that a serial port belongs to. The port can be a link, such as those in /dev/serial/by-id."""
    path = Path(port).resolve()
    return next((adapter for adapter in read_adapters() if path in [Path(name).resolve() for name in adapter.ports]), None)


def usb_error(usb_id: str, number: str | None = None) -> str:
    """Return why no device with this USB ID can be used, or "". It reads only what Linux knows about it.

    A Digilent device is not counted: the Analog Discovery 2 has an FTDI chip with the USB ID of an FT232H adapter.
    """
    vendor, product = usb_id.split(":")
    devices = [path for path in SYSFS.glob("*") if ":" not in path.name]
    found = [path for path in devices if _read(path / "idVendor") == vendor and _read(path / "idProduct") == product]
    found = [path for path in found if "digilent" not in (_read(path / "manufacturer") + _read(path / "product")).lower()]
    if not found:
        return f"No device with the USB ID {usb_id} is connected to the server."
    if number is None:
        return "" if len(found) == 1 else f"{len(found)} devices have the USB ID {usb_id}. Set serial_number."
    return "" if number in map(_read, (path / "serial" for path in found)) else "The device with this serial_number is not connected."
