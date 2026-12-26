"""lnxdev-config --check: the checklist of programs and permissions."""

import sys
from types import SimpleNamespace

import pytest

from main_mcp import checklist, make_config
from main_mcp.checklist import MISSING, NO_PERMISSION, NOT_NEEDED, NOT_POSSIBLE, OK, Item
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
        Item("Tools", "never", "not in this kernel", how="never shown", find=lambda: False, possible=lambda: False),
    ])  # fmt: skip


def command(monkeypatch, capsys, *arguments):
    monkeypatch.setattr(sys, "argv", ["lnxdev-config", *arguments])
    code = make_config.main()
    return code, capsys.readouterr().out


def test_states_and_steps(items, monkeypatch, capsys):
    assert [row.state for row in checklist.checklist()] == [OK, MISSING, MISSING, NO_PERMISSION, NOT_NEEDED, NOT_POSSIBLE]
    code, output = command(monkeypatch, capsys, "--check")
    assert code == 0 and "3 of 6 are ready" in output
    assert "[x] good" in output and "[ ] gone" in output and "[-] unused" in output
    assert "gone-package" in output and "do this" in output and "allow this" in output
    assert "[-] never" in output and "never shown" not in output


def test_install_only_missing_packages(items, monkeypatch, capsys):
    started = []
    monkeypatch.setattr(checklist.shutil, "which", lambda name: name)
    monkeypatch.setattr(checklist.subprocess, "run", lambda command: started.append(command) or SimpleNamespace(returncode=0))
    assert command(monkeypatch, capsys, "--check", "--install")[0] == 0
    [arguments] = started
    assert arguments[-4:] == ["apt-get", "install", "-y", "gone-package"]  # and no permission


def test_every_tool_of_the_steps_is_in_the_list():
    packages = {item.package for item in checklist.ITEMS}
    assert set(profiler.PACKAGES.values()) <= packages
    assert all(item.package or item.how or item.permission for item in checklist.ITEMS)
