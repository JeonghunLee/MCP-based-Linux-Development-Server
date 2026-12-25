"""The Main MCP as a real process that is killed and started again, as the watchdog does it."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from main_mcp.config import ToolError
from main_mcp.locks import DeviceBusy, LockManager, main_client
from main_mcp.main_mcp import STATE


@pytest.fixture
def service(tmp_path, monkeypatch):
    """Return a function that starts the Main MCP in its own directory, and stop it at the end."""
    directory = tmp_path / "run"
    directory.mkdir()
    config = tmp_path / "devices.toml"
    config.write_text(f'lock_dir = "{directory}"\n[devices.board-a]\n[devices.board-b]\n')
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    started = []

    def start(**environment):
        command = [sys.executable, "-m", "main_mcp.main_mcp", "serve"]
        process = subprocess.Popen(command, stdout=subprocess.PIPE, text=True, env={**os.environ, **environment})
        started.append(process)
        assert "is running" in process.stdout.readline()
        return process

    yield start
    for process in started:
        process.kill()
        process.communicate()


def other_process(*arguments, **options):
    return subprocess.Popen([sys.executable, "-m", "main_mcp.main_mcp", *arguments], text=True, stdin=-1, stdout=-1, **options)


def claims():
    return {claim.resource: claim for claim in main_client().status()}


def eventually(check, seconds=10):
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline
        time.sleep(0.05)


def test_restart_keeps_what_is_in_use(service, tmp_path):
    first = service()
    released = []
    mine = LockManager(released.append)
    mine.acquire("board-a", "claude", "test", 600)
    with other_process("use", "board-b", "sh", "-c", "echo; cat") as other:
        other.stdout.readline()
        first.kill()
        first.wait()
        mine.release("board-a")  # works also while the Main MCP is down
        assert released == ["board-a"]

        service()
        eventually(lambda: set(claims()) == {"board-b"})
        with pytest.raises(DeviceBusy, match="locked by terminal"):
            mine.acquire("board-b", "claude", "test", 600)
        other.communicate("")
    mine.acquire("board-b", "claude", "test", 600)


def test_process_that_dies_while_the_main_mcp_is_down(service):
    first = service()
    with other_process("use", "board-a", "sh", "-c", "echo; exec sleep 60") as other:
        other.stdout.readline()
        first.kill()
        first.wait()
        [saved] = json.loads((main_client()._path.parent.parent / STATE).read_text())
        assert saved["pid"] == other.pid
        os.kill(other.pid, signal.SIGSTOP)  # alive, but cannot connect again
        service()
        assert set(claims()) == {"board-a"}  # so it still has the board
        os.kill(other.pid, signal.SIGKILL)
        other.wait()
        eventually(lambda: not claims())
        subprocess.run(["pkill", "-KILL", "-P", str(other.pid)])


def test_only_one_main_mcp(service, tmp_path):
    service()
    second = other_process("serve", stderr=subprocess.PIPE)
    _, message = second.communicate(timeout=10)
    assert second.returncode == 1 and "already running" in message
    assert claims() == {}


def test_without_the_main_mcp_nothing_starts(service, monkeypatch):
    monkeypatch.setattr("main_mcp.locks.CONNECT_SECONDS", 0.2)
    monkeypatch.setattr("main_mcp.locks.MainClient._ask.__defaults__", (0.2,))
    with pytest.raises(ToolError, match="systemctl --user start lnxdev-main_mcp"):
        LockManager(lambda _: None).acquire("board-a", "claude", "test", 60)


def test_bad_messages_do_not_stop_it(service, tmp_path):
    service()
    for message in (b"x\n", b"[]\n", b'{"action": "claim"}\n', b'{"action": "hello", "client": "x", "claims": [{}]}\n'):
        with socket.socket(socket.AF_UNIX) as connection:
            connection.connect(str(tmp_path / "run" / "main_mcp" / "main.sock"))
            connection.sendall(message)
            assert not json.loads(connection.makefile().readline())["ok"]
    assert claims() == {}


def test_signs_of_life_for_the_watchdog(service, tmp_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as systemd:
        systemd.bind(str(tmp_path / "notify"))
        systemd.settimeout(10)
        service(NOTIFY_SOCKET=str(tmp_path / "notify"))
        assert {systemd.recv(100), systemd.recv(100)} == {b"READY=1", b"WATCHDOG=1"}


def test_state_that_cannot_be_read(service, tmp_path):
    (tmp_path / "run" / STATE).parent.mkdir()
    (tmp_path / "run" / STATE).write_text("{")
    service()
    assert claims() == {}


def test_names_in_the_process_list(service, tmp_path):
    assert Path(f"/proc/{service().pid}/cmdline").read_bytes().rstrip(b"\0") == b"lnxdev-main_mcp"
    code = (
        "import sys; from pathlib import Path; from main_mcp.process_name import *\n"
        "sys.argv = [sys.argv[1], '/x/main.sock', *sys.argv[2:]] if 'sub_mcp' in sys.argv[1] else sys.argv[1:]\n"
        "show_sub_mcp() if 'sub_mcp' in sys.argv[0] else show_command()\n"
        "print(Path('/proc/self/cmdline').read_text().rstrip('\\0'))"
    )
    old_name = tmp_path / "linux-dev-pipeline"
    old_name.symlink_to("/x/bin/lnxdev-pipeline")
    for arguments, name in (
        (["/x/sub_mcp/equipment/equipment_mcp.py", "digilent"], "lnxdev-sub_mcp_equipment digilent"),
        (["/x/sub_mcp/local_llm/llm_mcp.py"], "lnxdev-sub_mcp_local_llm"),
        (["/x/bin/lnxdev-pipeline", "run", "hello"], "lnxdev-pipeline run hello"),
        ([str(old_name), "run", "hello"], "lnxdev-pipeline run hello"),
    ):
        command = [sys.executable, "-c", code, *arguments]
        assert subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip() == name
