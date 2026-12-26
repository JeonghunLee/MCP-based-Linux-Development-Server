"""lnxdev-config --check: the checklist of programs and permissions."""

import sys
from types import SimpleNamespace

import pytest

from main_mcp import check_settings, checklist, make_config
from main_mcp.checklist import MISSING, NO_PERMISSION, NOT_NEEDED, NOT_POSSIBLE, OK, Item
from main_mcp.config import DeviceEntry
from pipeline_runner import server_info
from sub_mcp.equipment.usb import UsbAdapter
from sub_mcp.profiling import profiler


@pytest.fixture
def items(monkeypatch):
    found = Item("Base", "good", "works", "good", find=lambda: True)
    monkeypatch.setattr(checklist, "ITEMS", [
        found,
        Item("Base", "gone", "is missing", "gone-package", find=lambda: False),
        Item("Tools", "other", "is not a package", how="do this", find=lambda: False),
        Item("Tools", "closed", "needs a permission", "closed", find=lambda: True, allowed=lambda: False, permission="allow this"),
        Item("Tools", "unused", "no device uses it", find=lambda: False, needed=lambda: False),
        Item("Tools", "board", "from another place", "board-package", repository="ppa:board", find=lambda: False),
        Item("Tools", "vendor", "only for people", file="vendor.tool_*amd64.deb", download="https://vendor.example/", find=lambda: False),
        Item("Tools", "never", "not in this kernel", how="never shown", find=lambda: False, possible=lambda: False),
    ])  # fmt: skip


def command(monkeypatch, capsys, *arguments):
    monkeypatch.setattr(check_settings, "settings_rows", lambda is_known: [])
    monkeypatch.setattr(sys, "argv", ["lnxdev-config", *arguments])
    code = make_config.main()
    return code, capsys.readouterr().out


def test_states_and_steps(items, monkeypatch, capsys):
    monkeypatch.setattr(checklist, "downloaded", lambda item: None)
    states = [OK, MISSING, MISSING, NO_PERMISSION, NOT_NEEDED, MISSING, MISSING, NOT_POSSIBLE]
    assert [row.state for row in checklist.checklist()] == states
    code, output = command(monkeypatch, capsys, "--check")
    assert code == 0 and "3 of 8 are ready" in output
    assert "[x] good" in output and "[ ] gone" in output and "[-] unused" in output
    automatic, rest = output.split("Automatic:")[1].split("Download by hand")
    by_hand, rest = rest.split("With a way of its own:")
    own, permissions = rest.split("Permissions")
    assert "gone-package board-package" in automatic and "https://vendor.example/" in by_hand
    assert "do this" in own and "allow this" in permissions
    assert "[-] never" in output and "never shown" not in output


def test_install_only_missing_packages(items, monkeypatch, capsys):
    started = []
    monkeypatch.setattr(checklist.shutil, "which", lambda name: name)
    monkeypatch.setattr(checklist.subprocess, "run", lambda command: started.append(command) or SimpleNamespace(returncode=0))
    monkeypatch.setattr(checklist, "downloaded", lambda item: None)
    code, output = command(monkeypatch, capsys, "--check", "--install")
    assert code == 0 and "Not downloaded yet: vendor" in output
    assert [arguments[-3:] for arguments in started[:1]] == [["add-apt-repository", "-y", "ppa:board"]]
    assert started[-1][-4:] == ["-y", "--no-install-recommends", "gone-package", "board-package"]  # and no permission


@pytest.mark.parametrize("package", ["vendor.tool", "something.else"])
def test_install_a_downloaded_file(items, monkeypatch, capsys, tmp_path, package):
    (tmp_path / "Downloads").mkdir()
    for name in ("vendor.tool_1.0_amd64.deb", "vendor.tool_1.0_arm64.deb", "other_1.0_amd64.deb"):
        (tmp_path / "Downloads" / name).touch()
    monkeypatch.setattr(checklist.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(checklist.shutil, "which", lambda name: name)
    started = []
    monkeypatch.setattr(
        checklist.subprocess, "run", lambda command, **_: started.append(command) or SimpleNamespace(returncode=0, stdout=f"{package}\n")
    )
    code, output = command(monkeypatch, capsys, "--check", "--install")
    if package == "vendor.tool":
        assert code == 0 and started[-1][-1] == str(tmp_path / "Downloads" / "vendor.tool_1.0_amd64.deb")
    else:  # a file with the right name, but another content, is never installed as root
        assert code and len(started) == 1 and started[0][0] == "dpkg-deb"


def test_every_tool_of_the_steps_is_in_the_list():
    packages = {item.package for item in checklist.ITEMS}
    assert set(profiler.PACKAGES.values()) <= packages
    assert all(item.package or item.how or item.permission or (item.download and item.file) for item in checklist.ITEMS)


def adapter(usb_id, chip="", ports=()):
    return UsbAdapter("ftdi" if chip else "serial", usb_id, chip, "maker", "product", "", False, False, list(ports))


@pytest.mark.parametrize("wsl", [True, False])
def test_settings(monkeypatch, tmp_path, wsl):
    port = tmp_path / "usb-port"
    port.touch()
    devices = {
        "ft2232": DeviceEntry("FT2232H", None, None, 0, None, usb_id="0403:6010"),
        "gone": DeviceEntry("Sniffer", None, None, 0, None, usb_id="303a:4001"),
        "board-a": DeviceEntry("Board", None, str(port), 115200, None),
        "sim-1": DeviceEntry("Virtual", "qemu-mps2-an385", None, 0, None),
    }
    connected = [adapter("0403:6010", "FT2232H"), adapter("10c4:ea60", ports=[str(port)]), adapter("1a86:7523")]
    monkeypatch.setattr(check_settings, "load_config", lambda: SimpleNamespace(devices=devices))
    monkeypatch.setattr(check_settings, "load_pipelines", lambda: ({}, {"broken": "no steps"}))
    monkeypatch.setattr(check_settings, "read_adapters", lambda: connected)
    monkeypatch.setattr(check_settings, "in_wsl", lambda: wsl)
    monkeypatch.setattr(server_info, "usb_error", lambda usb_id, number: "" if usb_id == "0403:6010" else "missing")
    text = check_settings.as_text(make_config.is_known)
    lines = {line.split("] ")[1].split()[0]: line for line in text.splitlines() if line.startswith("  [")}
    assert "[x] ft2232" in lines["ft2232"] and "[ ] gone" in lines["gone"] and "Not connected" in lines["gone"]
    assert "[x] board-a" in lines["board-a"] and "USB-UART" in lines["board-a"] and "[x] sim-1" in lines["sim-1"]
    assert "Not in the settings" in lines["1a86:7523"] and "10c4:ea60" not in lines  # the board uses this one
    assert "no steps" in lines["broken"] and ("usbipd attach" in text) == wsl
