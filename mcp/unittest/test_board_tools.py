"""The parts of mcp/pytest for real boards: UART, network, test tools, and profiler, without a real board."""

import os
import pty
import shutil
import socket
import threading
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from sub_mcp.debug import openocd

SOURCE = Path(__file__).parents[1] / "pytest"


@pytest.fixture(autouse=True)
def board_parts(monkeypatch):
    monkeypatch.syspath_prepend(str(SOURCE))


@pytest.fixture
def uart(monkeypatch):
    """A board that sends back what it gets, with a tick in the middle that arrives in two halves."""
    from test_interfaces.uart.hil import hil_board_uart

    board, port = pty.openpty()
    entry = SimpleNamespace(serial=os.ttyname(port), baudrate=115200)
    monkeypatch.setattr(hil_board_uart, "board_with", lambda connection: ("board-a", entry))
    interface = hil_board_uart.HILBoardUART()
    interface.connect()
    yield interface, board
    interface.disconnect()
    os.close(board)
    os.close(port)


def test_a_tick_is_not_part_of_the_answer(uart):
    interface, board = uart

    def answer():
        data = os.read(board, 100)
        os.write(board, data[:3] + b"tick 7\r\n" + data[3:-1])
        time.sleep(0.05)
        os.write(board, b"tic")  # more bytes than the answer needs, but it is not complete
        time.sleep(0.05)
        os.write(board, b"k 8\r\n" + data[-1:])

    thread = threading.Thread(target=answer)
    thread.start()
    interface.write(b"abcdef")
    assert interface.read(6) == b"abcdef"
    thread.join()


def test_missing_text_and_short_answer(uart):
    interface, board = uart
    os.write(board, b"rst:0x1\r\nboot\r\ntick 1\r\n")
    assert interface.wait_for(b"boot\r\n", 2).startswith(b"rst")
    assert interface.wait_for(b"tick 1\r\n", 2) == b"tick 1\r\n"
    os.write(board, b"panic")
    with pytest.raises(TimeoutError, match="panic"):
        interface.wait_for(b"boot", 0.3)
    assert interface.read(20, 0.1) == b"panic"


def test_network_of_a_board(monkeypatch):
    from test_interfaces.network.hil import hil_board_network

    with socket.create_server(("127.0.0.1", 0)) as server:
        monkeypatch.setattr(hil_board_network, "address_of_board", lambda: server.getsockname())
        network = hil_board_network.HILBoardNetwork()
        network.connect()
        with server.accept()[0] as connection:
            connection.sendall(b"SSH-2.0-test\r\n")
            assert network.read().startswith(b"SSH-")
        network.disconnect()
    assert len(network.latencies_ms) == 1


@pytest.mark.skipif(not shutil.which("strace"), reason="needs strace")
def test_strace_counts_only_while_it_records():
    from test_tools import Recorder

    strace = Recorder("strace")
    strace.connect()
    with open(os.devnull, "wb", buffering=0) as file:
        for _ in range(25):
            file.write(b"x")
    lines = strace.stop()
    strace.disconnect()
    assert any(line.split()[-1] == "write" and int(line.split()[3]) == 25 for line in lines), lines


@pytest.mark.skipif(not shutil.which("vmstat"), reason="needs vmstat")
def test_vmstat_and_a_missing_tool(monkeypatch):
    from test_tools import Recorder, recorder

    vmstat = Recorder("vmstat")
    vmstat.connect()
    time.sleep(1.5)
    assert vmstat.stop()[0].startswith("Processor: ")
    vmstat.disconnect()
    monkeypatch.setattr(recorder.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="sudo apt install tcpdump"):
        Recorder("tcpdump").connect()


def test_backtrace_is_that_of_the_processor_with_the_error():
    from test_tools import MockBacktrace

    output = b"Backtrace: 0x400d1100:0x3ffb0000 0x400d2000:0x3ffb0020\r\n\r\nBacktrace: 0x400d1000:0x3ffb0000\r\n"
    assert MockBacktrace().functions(output) == ["hang_here", "run_test"]
    assert MockBacktrace().functions(b"boot") == []


@pytest.mark.skipif(not all(map(shutil.which, ("gcc", "valgrind", "gdb"))), reason="needs gcc, valgrind, and gdb")
def test_tools_find_the_mistakes_of_the_client():
    from test_tools import BoardClient

    board, port = pty.openpty()
    running = threading.Event()

    def echo():
        while not running.is_set():
            try:
                os.write(board, os.read(board, 100))
            except OSError:  # no program has the port open
                time.sleep(0.01)

    threading.Thread(target=echo, daemon=True).start()
    client = BoardClient(os.ttyname(port))
    client.connect()
    try:
        assert client.run("memcheck").code == 0
        leak = client.run("memcheck", "leak")
        assert leak.code == 99 and "definitely lost" in leak.lines[0]
        assert client.run("helgrind").code == 0
        assert client.run("helgrind", "race").code == 99
        lines = client.run("gdb", "crash").lines
        assert "crash_client" in next(line for line in lines if line.startswith("#0")), lines  # not the other thread
    finally:
        client.disconnect()
        running.set()
        os.write(port, b"end")
        os.close(port)


class FakeOpenOcd:
    def __init__(self, config):
        self.commands = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    paused = openocd.OpenOcd.paused

    def run(self, command, timeout_seconds=10):
        self.commands.append(command)
        answers = {"[target current] curstate": "running", "target names": "cpu0\ncpu1"}
        return answers.get(command) or ("pc (/32): 0x00000100\n" if command == "targets cpu0; reg pc" else "pc (/32): 0x00000204\n")

    def words(self, address, count):
        return []


def test_profile_of_a_real_board(monkeypatch, tmp_path):
    monkeypatch.setattr(openocd, "OpenOcd", FakeOpenOcd)
    monkeypatch.setattr(openocd, "read_elf", lambda firmware: b"")
    monkeypatch.setattr(openocd, "Functions", lambda data: SimpleNamespace(name_at=lambda address: {0x100: "idle", 0x204: "busy"}[address]))
    monkeypatch.setattr(openocd, "is_esp32", lambda firmware: False)
    samples = openocd.profile("board.cfg", tmp_path / "app.elf", 0.2)
    assert samples["cpu0"].keys() == {"idle"} and samples["cpu1"].keys() == {"busy"}
    assert isinstance(samples["cpu0"], Counter) and samples["cpu0"].total() == samples["cpu1"].total() > 1
    monkeypatch.setattr(openocd, "is_esp32", lambda firmware: True)
    with pytest.raises(ToolError, match="does not tell which firmware"):
        openocd.profile("board.cfg", tmp_path / "app.elf", 0.2)
