"""The second part of lnxdev-config --check: are the devices in the settings, connected, and are the pipelines right?

It opens no device and changes nothing.
"""

from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import DeviceEntry, load_config, load_pipelines
from main_mcp.mcp_status import is_board
from sub_mcp.equipment.usb import UsbAdapter, read_adapters

NEW, WRONG = "Not in the settings", "Wrong"


def in_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().lower()
    except OSError:
        return False


def settings_rows(is_known) -> list[tuple[str, str, str, str]]:
    """Return group, name, state, and description of each device, connection, and wrong pipeline."""
    from pipeline_runner.server_info import equipment_row, interface_rows

    entries = load_config().devices
    rows, states = [], {}
    for name, entry in entries.items():
        if not is_board(entry):
            _, what, _, usb_id, _, state = equipment_row(name, entry, "")
            states[name] = state
            rows.append(("Instruments in the settings", name, state, f"{what}, {usb_id}" if usb_id != "-" else what))
    for name, entry in entries.items():
        if is_board(entry):
            for interface, _, through, _, state in interface_rows(name, entry, states):
                rows.append(("Boards in the settings", name, state, f"{interface}, {through}"))
    rows += [("Connected, but new", adapter.id, NEW, _describe(adapter)) for adapter in read_adapters() if not _is_used(adapter, entries, is_known)]
    rows += [("Pipelines", name, WRONG, reason) for name, reason in load_pipelines()[1].items()]
    return rows


def _describe(adapter: UsbAdapter) -> str:
    return adapter.chip or adapter.product or adapter.kind


def _is_used(adapter: UsbAdapter, entries: dict[str, DeviceEntry], is_known) -> bool:
    """Return whether an instrument or the USB-UART of a board describes this adapter."""
    ports = {Path(port).resolve() for port in adapter.ports}
    return bool(is_known(adapter, entries)) or any(entry.serial and Path(entry.serial).resolve() in ports for entry in entries.values())


def as_text(is_known) -> str:
    try:
        rows = settings_rows(is_known)
    except ToolError as exc:
        return f"Settings\n  [ ] {exc}"
    lines, group = [], ""
    for title, name, state, what in rows:
        if title != group:
            group = title
            lines += ["", title]
        good = state.startswith("Connected") or state.startswith("No hardware")
        lines.append(f"  [{'x' if good else '-' if state == 'Not checked' else ' '}] {name:17} {state:20} {what}")
    if not rows:
        lines += ["", "Settings", "  No device is in the settings yet."]
    states = {state for _, _, state, _ in rows}
    if "Not connected" in states:
        lines += ["", "Not connected: check the cable and the power of the device."]
        if in_wsl():
            lines += ["  In WSL, a device has to be attached again after each restart. In Windows:", "  usbipd list", "  usbipd attach --wsl --busid <id>"]
    if NEW in states:
        lines += ["", 'Not in the settings: lnxdev-config shows the entry, and lnxdev-config --write adds it']
    if WRONG in states:
        lines += ["", "Wrong: correct the file of this pipeline in mcp/pipeline_runner."]
    return "\n".join(lines[1:])
