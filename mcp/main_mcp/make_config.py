"""lnxdev-config: write the settings of connected USB devices into the TOML files in mcp/configs, and check the programs.

It only reads what Linux knows about the devices and does not open them. Entries that exist are never changed.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp import check_settings, checklist
from main_mcp.config import DEVICE_NAME, DeviceEntry, config_path, load_config, load_pipelines, load_pipelines_dir
from main_mcp.process_name import show_command
from sub_mcp.equipment.usb import CHIPS, FTDI_CHIPS, UsbAdapter, adapter_of, read_adapters


@dataclass
class Product:
    """A product with an FTDI chip. USB does not tell which one it is, so the user has to name it."""

    chip: str
    channels: dict[str, list[str]]
    input_only_pins: dict[str, str]


PRODUCTS = {
    "ESP-Prog": Product(
        "FT2232H",
        {"A": ["jtag"], "B": ["uart"]},
        {"ADBUS2": "The TDO buffer of the ESP-Prog drives this pin"},
    ),
}


def supported_list() -> str:
    """Return the text of mcp/configs/supported_list.txt."""
    lines = ["Supported boards, chips, and instruments", "", "Written by: lnxdev-config --supported", ""]
    lines += ["BOARDS", ""]
    lines += ["  Virtual board   target = \"qemu-mps2-an385\"   UART, GDB, flash, reset, profile", ""]
    lines += ["  Any real board  serial, gdb, ssh, power        UART, GDB, SSH, power supply", "",
              "  Board with a debug probe   openocd = \"board-a.cfg\"   flash, reset, registers, GDB; crash dump of a Cortex-M", ""]
    lines += ["PRODUCTS WITH AN FTDI CHIP   lnxdev-config --write --product ft2232=ESP-Prog", ""]
    for name, product in PRODUCTS.items():
        channels = ", ".join(f"{channel}: {' '.join(functions)}" for channel, functions in product.channels.items())
        lines.append(f"  {name:<9} {product.chip:<8} {channels}")
        lines += [f"  {'':<9} {'':<8} never an output: {pin} ({why})" for pin, why in product.input_only_pins.items()]
    lines += ["", "FTDI CHIPS", ""]
    for chip_id, (family, _) in CHIPS.items():
        for name in [family, *(["FT2232D"] if family == "FT2232H" else [])]:
            chip = FTDI_CHIPS[name]
            channels = ", ".join(f"{channel}: {' '.join(functions)}" for channel, functions in chip.channels.items())
            lines += [f"  {name:<9} 0403:{chip_id}   {channels}", f"  {'':<9} {'':<9}   {chip.limits}"]
            if not chip.is_instrument:
                lines.append(f"  {'':<9} {'':<9}   only the UART of a board: no entry as equipment")
    lines += ["", "  Today the server uses only their UART. SPI, I2C, and JTAG are what the chip can do.", ""]
    lines += ["INSTRUMENTS", ""]
    lines += ["  Digilent       digilent = \"auto\"               voltage and waveforms, for example Analog Discovery 2"]
    lines += ["  Power supply   scpi = \"psu.example:5025\"      voltage, current, on and off, with SCPI"]
    lines += ["  Saleae         logic2 = \"127.0.0.1:10430\"      digital and analog signals, for the tests CT-BENCH-*", ""]
    lines += ["TESTED WITH REAL HARDWARE", "", "  FT2232H (ESP-Prog)   recognized by Linux; loopback inside the chip on A and B at 1, 10, and 30 MHz"]
    lines += ["  ESP32 at an FT2232H  UART, flash, reset, registers, GDB, and profile through USB-UART and USB-JTAG"]
    lines += ["  Analog Discovery 2   the tests that only measure; nothing was connected to its pins"]
    lines += ["  ESP32-S3             as Wi-Fi sniffer", ""]
    lines += ["  All the rest was tested only with the virtual board and with simulated devices."]
    return "\n".join(lines) + "\n"


def table(name: str, values: dict[str, object], notes: str = "") -> str:
    """Return a TOML table. Texts and lists of texts look the same in JSON."""
    lines = [f"[{name}]"] + ([f"# {notes}"] if notes else [])
    return "\n".join(lines + [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in values.items()]) + "\n"


def is_known(adapter: UsbAdapter, devices: dict[str, DeviceEntry]) -> str:
    """Return the name of the entry for this adapter, or ""."""
    for name, entry in devices.items():
        same_kind = bool(entry.digilent) == (adapter.kind == "digilent")
        number = entry.digilent if entry.digilent not in (None, "auto") else entry.serial_number
        if same_kind and entry.usb_id == adapter.id and number in (None, adapter.serial_number):
            return name
        if entry.digilent and adapter.kind == "digilent" and entry.digilent in ("auto", adapter.serial_number):
            return name
    return ""


def free_name(first: str, used: set[str]) -> str:
    name, number = first, 2
    while name in used:
        name, number = f"{first}-{number}", number + 1
    used.add(name)
    return name


def equipment_entry(adapter: UsbAdapter, name: str, several: bool, product: str) -> tuple[str, str]:
    """Return the file and the text of the entry for an instrument."""
    values: dict[str, object] = {"description": adapter.product or adapter.chip or name}
    if adapter.kind == "digilent":
        values |= {"digilent": adapter.serial_number if several and adapter.serial_number else "auto", "usb_id": adapter.id}
        return "digilent", table(f"equipment.{name}", values)
    values = {"description": adapter.chip, "usb_id": adapter.id}
    if several and adapter.serial_number:
        values["serial_number"] = adapter.serial_number
    chip = FTDI_CHIPS[adapter.chip]
    channels, pins = chip.channels, {}
    if product:
        values["board"], channels, pins = product, PRODUCTS[product].channels, PRODUCTS[product].input_only_pins
    text = table(f"equipment.{name}", values, chip.limits) + "\n" + table(f"equipment.{name}.channels", dict(channels))
    if pins:
        text += "\n" + table(f"equipment.{name}.input_only_pins", dict(pins))
    return "ftdi", text


def board_entry(name: str, port: str, devices: dict[str, DeviceEntry], new: list[tuple[UsbAdapter, str]]) -> str:
    adapter = adapter_of(port)
    values: dict[str, object] = {"serial": port}
    if adapter:
        values["serial"] = next((known for known in adapter.ports if Path(known).resolve() == Path(port).resolve()), port)
        used = is_known(adapter, devices) or next((other for found, other in new if found == adapter), "")
        if used:
            values["equipments"] = [used]
    return table(f"devices.{name}", values)


def append(files: dict[Path, str]) -> None:
    """Add the texts to the files. If the result is not valid, everything stays as it was."""
    before = {path: path.read_text(encoding="utf-8") if path.exists() else None for path in files}
    try:
        for path, text in files.items():
            old = before[path]
            path.parent.mkdir(parents=True, exist_ok=True)
            _replace(path, f"{old.rstrip()}\n\n{text}" if old and old.strip() else text)
        load_config()
        load_pipelines()
    except BaseException:
        for path, old in before.items():
            path.unlink(missing_ok=True) if old is None else _replace(path, old)
        raise


def _replace(path: Path, text: str) -> None:
    """Write a file that only this account can read, without a moment in which it is incomplete."""
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
        file.write(text)
    os.replace(file.name, path)


def _pairs(values: list[str], form: str) -> dict[str, str]:
    if wrong := [value for value in values if not all(value.partition("="))]:
        raise ToolError(f"{wrong[0]!r} must look like {form}.")
    return dict(value.split("=", 1) for value in values)


def make(products: dict[str, str], boards: dict[str, str], write: bool) -> None:
    devices = load_config().devices
    folder = config_path().resolve().parent
    adapters, used, files = read_adapters(), set(devices), {}
    found_new: list[tuple[UsbAdapter, str]] = []

    print("Connected:" if adapters else "No USB adapter or instrument is connected to this computer.")
    for adapter in adapters:
        text = f"  {adapter.id}  {adapter.chip or adapter.product or adapter.kind}, {adapter.maker or 'unknown maker'}"
        if adapter.kind == "digilent":
            text = f"  {adapter.id}  {adapter.product or 'Digilent device'}"
        chip = FTDI_CHIPS.get(adapter.chip)
        if name := is_known(adapter, devices):
            print(f"{text}: already in the settings as {name}")
        elif adapter.kind == "digilent" or chip and chip.is_instrument:
            name = free_name("digilent" if adapter.kind == "digilent" else chip.name, used)
            found_new.append((adapter, name))
            print(f"{text}: new, {name}")
        else:
            print(f"{text}: only a UART. Use it for a board with --board board-a={adapter.ports[0] if adapter.ports else '/dev/ttyUSB0'}")

    new_names = {name for _, name in found_new}
    for name, product in products.items():
        if name not in new_names:
            raise ToolError(f"--product: {name} is not a new device. New: {', '.join(sorted(new_names)) or 'none'}.")
        chip = next(adapter.chip for adapter, other in found_new if other == name)
        if product not in PRODUCTS or PRODUCTS[product].chip != chip:
            fitting = [known for known, entry in PRODUCTS.items() if entry.chip == chip]
            raise ToolError(f"--product: {product} is not known for the chip {chip}. Known: {', '.join(fitting) or 'none'}.")
    for adapter, name in found_new:
        several = sum(other.id == adapter.id and other.kind == adapter.kind for other in adapters) > 1
        if several and not adapter.unique:
            raise ToolError(f"Several {adapter.id} are connected and {name} has no serial number of its own. Connect only one.")
        kind, text = equipment_entry(adapter, name, several, products.get(name, ""))
        path = folder / f"pytest.test_equipments.{kind}.toml"
        files[path] = files[path] + "\n" + text if path in files else text
    for name, port in boards.items():
        if not DEVICE_NAME.fullmatch(name) or name in used:
            raise ToolError(f"--board: {name} is already in the settings or not a valid name.")
        if not port.startswith("/") or not Path(port).exists():
            raise ToolError(f"--board: {port} does not exist.")
        text = board_entry(name, port, devices, found_new)
        path = folder / "devices.toml"
        files[path] = files[path] + "\n" + text if path in files else text

    if not files:
        print("\nNothing to add.")
        return
    if write:
        append(files)
    for path, text in files.items():
        print(f"\n{'Added to' if write else 'Would be added to'} {path}:\n\n{text}", end="")
    if not write:
        print("\nNothing was written. Run it again with --write.")


def show_server(publish: bool) -> int:
    from main_mcp.config import load_db_branch_config
    from main_mcp.saved_settings import own_pipelines
    from pipeline_runner import db_branch, server_info

    settings = load_db_branch_config()
    print(server_info.as_text(server_info.describe_server(settings.server, settings.former_names)))
    saved, private = own_pipelines()
    if names := sorted({name.split("/")[1] for name in saved}):
        print(f"\nOwn pipelines that are saved{'' if settings.publish_details else ' only with publish_details = true'}: {', '.join(names)}")
    if private:
        print(f"\nNot saved, because they contain an address, an account, or a password: {', '.join(private)}")
    if not publish:
        print("\nNothing was sent. Add --publish to send it to the DB Branch.")
        return 0
    problem = db_branch.publish_server()
    print(f"\nSent to the DB Branch. {problem or 'The site shows it in one or two minutes.'}")
    return 0


def only_ports(entries: dict) -> dict[str, str]:
    """Return the serial port of each instrument that is connected with exactly one."""
    chips = {adapter.id: adapter.ports for adapter in read_adapters() if len(adapter.ports) == 1}
    return {name: chips[entry["usb_id"]][0] for name, entry in entries.items() if entry.get("usb_id") in chips}


def take_example(name: str, write: bool) -> int:
    """Add the boards, instruments, and pipelines of an example that are not in the settings yet."""
    folder = config_path().resolve().parent
    examples = {path.name: path for path in sorted((folder / "examples").glob("*")) if path.is_dir()}
    if name not in examples:
        print("\n".join([f"Unknown example {name}." if name else "Examples, in " + str(folder / "examples") + ":", *(f"  {known}" for known in examples)]))
        return 1 if name else 0
    known, pipelines, files, lines = load_config().devices, load_pipelines_dir(), {}, []
    paths = [path for path in sorted(examples[name].rglob("*")) if path.is_file()]
    texts = {path.relative_to(examples[name]).as_posix(): path.read_text(encoding="utf-8") for path in paths}
    ports = only_ports(tomllib.loads("\n".join(text for file, text in texts.items() if file.startswith("pytest."))).get("equipment", {}))
    for file, text in texts.items():
        if file == "devices.toml" or file.startswith("pytest."):
            new = []
            for block in re.split(r"(?m)^(?=\[)", text)[1:]:  # a table with its comments
                [(_, entries)] = tomllib.loads(block).items()
                [(entry, values)] = entries.items()
                if entry in known:
                    lines += [f"  already there  {entry}"] if block.startswith((f"[devices.{entry}]", f"[equipment.{entry}]")) else []
                    continue
                if port := next((ports[other] for other in values.get("equipments", []) if other in ports), ""):
                    block = re.sub(r"(?m)^serial = .*$", lambda _: f"serial = {json.dumps(port)}", block)
                new.append(block)
            if new:
                files[folder / file] = "".join(new)
        elif file == "server.toml":
            lines.append(f"  not taken      server.toml: copy what you need from {examples[name] / file}")
        else:
            if file.startswith("pipelines/") and pipelines is None:
                raise ToolError("pipelines_dir is missing in server.toml, so the pipelines of the example have no place.")
            target = pipelines / file.removeprefix("pipelines/") if file.startswith("pipelines/") else folder / file
            if target.exists():
                lines.append(f"  already there  {target}")
            else:
                files[target] = text
    if write:
        append(files)
    print("\n".join([f"Example {name}:", "", *lines]))
    for path, text in files.items():
        print(f"\n{'Added to' if write else 'Would be added to'} {path}:\n\n{text}", end="")
    if check := [line for text in files.values() for line in text.splitlines() if re.match(r'\w+ = ".*(?:\.example\b|/dev/tty)', line)]:
        print("\n".join(["", "Set these to your own values:", *(f"  {line}" for line in check)]))
    print("\nNothing to add." if not files else "\nWritten. Look at it with: lnxdev-config --check" if write else "\nNothing was written. Run it again with --write.")
    return 0


def restore_settings(server: str, repository: str, write: bool) -> int:
    """Take the settings that a server has saved on its DB Branch, for example after a new installation."""
    from main_mcp.config import load_db_branch_config
    from main_mcp.saved_settings import restore
    from pipeline_runner.db_branch import read_saved_settings

    if not DEVICE_NAME.fullmatch(server):
        raise ToolError(f"--restore: {server} is not a valid name.")
    files = read_saved_settings(repository or load_db_branch_config().repository, server)
    ports = only_ports(tomllib.loads("\n".join(text for name, text in files.items() if name.startswith("pytest."))).get("equipment", {}))
    print("\n".join([f"Settings of {server}:", "", *restore(files, ports, write), ""]))
    print("Written. Look at it with: lnxdev-config --check" if write else "Nothing was written. Run it again with --write.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-config", description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the entries; without it, they are only shown")
    parser.add_argument("--product", action="append", default=[], metavar="NAME=PRODUCT",
                        help=f"what a new FTDI chip is built into, for example ft2232=ESP-Prog; known: {', '.join(PRODUCTS)}")  # fmt: skip
    parser.add_argument("--board", action="append", default=[], metavar="NAME=PORT",
                        help="add a board with its UART, for example board-a=/dev/ttyUSB0")  # fmt: skip
    parser.add_argument("--supported", action="store_true", help="show the supported boards, chips, and instruments")
    parser.add_argument("--server", action="store_true", help="show the description of this server for the page Remote Server")
    parser.add_argument("--publish", action="store_true", help="with --server: send it to the DB Branch, which can be public")
    parser.add_argument("--check", action="store_true", help="show the checklist: programs, permissions, and whether the devices in the settings are connected")
    parser.add_argument("--install", action="store_true", help="with --check: install the missing packages and the downloaded files, with sudo")
    parser.add_argument("--restore", metavar="SERVER", help="show the settings that this server has saved on its DB Branch; with --write, take them")
    parser.add_argument("--example", nargs="?", const="", metavar="NAME", help="show an example from mcp/configs/examples; with --write, add what is missing; without a name, list them")
    parser.add_argument("--repository", default="", metavar="OWNER/NAME", help="with --restore: where the DB Branches are, if server.toml does not say it yet")
    arguments = parser.parse_args()
    if arguments.repository and not (arguments.restore and re.fullmatch(r"[A-Za-z0-9][\w.-]*/[\w.-]+", arguments.repository)):
        parser.error("--repository needs --restore and must look like owner/name")
    if arguments.publish and not arguments.server:
        parser.error("--publish needs --server")
    if arguments.install and not arguments.check:
        parser.error("--install needs --check")
    show_command()
    if arguments.supported:
        print(supported_list(), end="")
        return 0
    try:
        if arguments.check:
            rows = checklist.checklist()
            print(checklist.as_text(rows))
            print(f"\n{check_settings.as_text(is_known)}")
            return checklist.install(rows) if arguments.install else 0
        if arguments.example is not None:
            return take_example(arguments.example, arguments.write)
        if arguments.restore:
            return restore_settings(arguments.restore, arguments.repository, arguments.write)
        if arguments.server:
            return show_server(arguments.publish)
        make(_pairs(arguments.product, "ft2232=ESP-Prog"), _pairs(arguments.board, "board-a=/dev/ttyUSB0"), arguments.write)
    except (ToolError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
