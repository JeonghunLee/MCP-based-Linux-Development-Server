"""Real boards through OpenOCD: with a program that plays OpenOCD and a crashed Cortex-M, and with the real OpenOCD without hardware."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from main_mcp.config import ToolError, load_config
from sub_mcp.debug import openocd
from test_pipeline import FIRMWARE, needs_board

# A processor in a HardFault: the stack has the frame of the fault at 0x20000100.
FAKE = """#!{python}
import json, os, pathlib, re, sys
folder, arguments = pathlib.Path({folder!r}), sys.argv[1:]
with (folder / "openocd.log").open("a") as log:
    log.write("start " + " ".join(arguments) + "\\n")
if "gdb_port pipe" in arguments:  # a virtual board answers GDB in its place
    os.execvp("qemu-system-arm", ["qemu-system-arm", "-machine", "mps2-an385", "-nodefaults", "-display", "none",
                                  "-kernel", str(folder / "hello.elf"), "-gdb", "stdio"])
state = {{"now": "running"}}
registers = {{"r%d" % n: n for n in range(13)}} | {{"sp": 0x20000100, "lr": 0xFFFFFFF9, "pc": 0x08000200, "xPSR": 0x01000003}}
frame = [1, 2, 3, 4, 12, 0x08000101, 0x08000124, 0x01000000]
memory = {{0x20000100 + 4 * n: word for n, word in enumerate(frame + [0] * 8)}}
memory |= {{0xE000ED28: 0x8200, 0xE000ED2C: 0x40000000, 0xE000ED38: 0x40021018}}

def run(command):
    if command.startswith("program") and "bad.elf" in command:
        raise ValueError("** Verify Failed **")
    if command == "[target current] curstate":
        return state["now"]
    if command == "[target current] cget -type":
        return "cortex_m"
    if command in ("halt", "reset halt"):
        state["now"] = "halted"
    if command in ("resume", "reset run"):
        state["now"] = "running"
    if command == "reg":
        return "===== arm v7m registers\\n" + "".join(f"({{n}}) {{name}} (/32): 0x{{value:08x}}\\n" for n, (name, value) in enumerate(registers.items()))
    if command.startswith("mdw"):
        _, address, count = command.split()
        words = [memory[int(address, 16) + 4 * n] for n in range(int(count))]
        return "".join("0x%08x: %s \\n" % (int(address, 16) + 4 * n, " ".join("%08x" % word for word in words[n:n + 8])) for n in range(0, len(words), 8))
    return ""

sys.stdout.write("Open On-Chip Debugger")
data = sys.stdin.buffer
while True:
    request = b""
    while not request.endswith(b"\\x1a"):
        byte = data.read(1)
        if not byte:
            sys.exit()
        request += byte
    text = request[:-1].decode()
    if text == "shutdown":
        (folder / "openocd.log").open("a").write("end " + state["now"] + "\\n")
        sys.exit()
    command, mark = re.fullmatch(r'set ldm_code \\[catch \\{{capture \\{{(.*)\\}}\\}} ldm_text\\]; return "(ldm-\\w+)\\$ldm_code\\$ldm_text"', text).groups()
    (folder / "openocd.log").open("a").write(command + "\\n")
    try:
        answer = "0" + run(command)
    except (ValueError, KeyError) as exc:
        pathlib.Path(re.search(r"log_output \\{{(.*?)\\}}", " ".join(arguments))[1]).write_text(f"Info : x\\nError: {{exc}}\\n")
        answer = "1"
    sys.stdout.write(mark + answer + "\\x1a")
    sys.stdout.flush()
"""


@pytest.fixture
def probe(tmp_path, connect, monkeypatch):
    """Give board-c an OpenOCD configuration, and return its log."""
    program = tmp_path / "tools" / "openocd"
    program.parent.mkdir()
    program.write_text(FAKE.format(python=sys.executable, folder=str(tmp_path)))
    program.chmod(0o755)
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "board-c.cfg").write_text("")
    config = tmp_path / "devices.toml"
    config.write_text(f'{config.read_text()}\n[devices.board-c]\nopenocd = "board-c.cfg"\n[folders]\nmcp = "{tmp_path}"\n')
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    for name in ("good.elf", "bad.elf"):
        (tmp_path / name).write_bytes(b"\x7fELF" + bytes(60))

    def _log():
        path = tmp_path / "openocd.log"
        lines = path.read_text().splitlines() if path.exists() else []
        path.write_text("")
        return [line for line in lines if line != "version"]

    return _log


async def call(client, tool, **arguments):
    result = await client.call_tool(tool, arguments)
    text = "".join(getattr(item, "text", "") for item in result.content)
    return result.is_error, text


def test_flash_reset_registers_and_crash_of_a_real_board(connect, probe, tmp_path):
    async def scenario():
        async with connect("claude") as claude:
            [device] = [entry for entry in json.loads("[" + ",".join(
                item.text for item in (await claude.call_tool("get_devices", {})).content) + "]") if entry["name"] == "board-c"]  # fmt: skip
            assert (device["target"], device["gdb"]) == ("openocd", True)
            assert (await call(claude, "flash_firmware", device="board-c", firmware=str(tmp_path / "good.elf")))[0]  # not locked
            assert not probe()
            await call(claude, "lock_device", device="board-c", purpose="test")

            failed, text = await call(claude, "flash_firmware", device="board-c", firmware=str(tmp_path / "good.elf"))
            assert not failed, text
            start, *commands, end = probe()
            assert commands == [f"program {{{tmp_path}/good.elf}} verify", "reset run"] and end == "end running"
            assert "tcl_port pipe" in start and "gdb_port disabled" in start and "telnet_port disabled" in start

            failed, text = await call(claude, "flash_firmware", device="board-c", firmware=str(tmp_path / "bad.elf"))
            assert failed and "Verify Failed" in text and "reset run" not in probe()

            assert not (await call(claude, "reset_target", device="board-c"))[0]
            assert probe()[1:-1] == ["reset halt", "reset run"]

            assert (await call(claude, "read_register", device="board-c", register="pc"))[1] == "0x08000200"
            assert probe()[-1] == "end running"  # it goes on afterwards
            assert (await call(claude, "read_register", device="board-c", register="0xE000ED38"))[1] == "0x40021018"
            failed, text = await call(claude, "read_register", device="board-c", register="0x10000000")
            assert failed and "Nothing can be read" in text and probe()[-1] == "end running"

            dump = json.loads((await call(claude, "get_crash_dump", device="board-c"))[1])
            assert dump["summary"] == "HardFault at pc 0x08000124." and dump["fault_address"] == "0x40021018"
            assert any("precise data bus error" in flag for flag in dump["fault_flags"])
            await call(claude, "unlock_device", device="board-c")

    asyncio.run(scenario())


@needs_board
def test_gdb_starts_openocd_itself(connect, probe, tmp_path):
    for name in ("Makefile", "hello.s"):
        shutil.copy(FIRMWARE / name, tmp_path)
    subprocess.run(["make", "hello.elf"], cwd=tmp_path, check=True, capture_output=True)

    async def scenario():
        async with connect("claude") as claude:
            await call(claude, "lock_device", device="board-c", purpose="test")
            failed, text = await call(claude, "run_gdb", device="board-c", firmware=str(tmp_path / "hello.elf"),
                                      commands=["break print", "continue", "bt"])  # fmt: skip
            assert not failed and "print" in json.loads(text)["output"], text

    asyncio.run(scenario())
    [start] = [line for line in probe() if line.startswith("start")]
    assert "gdb_port pipe" in start and "tcl_port disabled" in start and "gdb-detach {resume}" in start


@pytest.mark.parametrize(
    ("entry", "reason"),
    [
        ('openocd = "a.cfg"\ngdb = "localhost:3333"', "Remove target and gdb"),
        ('openocd = "a.cfg; shutdown"', "must be a file such as"),
        ('openocd = "a.cfg"', "needs an absolute path"),
    ],
)
def test_settings(tmp_path, monkeypatch, entry, reason):
    config = tmp_path / "devices.toml"
    config.write_text(f"[devices.board]\n{entry}\n")
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(config))
    with pytest.raises(ToolError, match=reason):
        load_config()


needs_openocd = pytest.mark.skipif(not shutil.which("openocd") and "CI" not in os.environ, reason="needs openocd")


@needs_openocd
def test_esp32_cfg_never_opens_an_analog_discovery():
    config = Path(__file__).parents[1] / "configs" / "esp32.cfg"
    # Without "init", OpenOCD only reads the file and opens nothing.
    command = ["openocd", "-c", "gdb_port disabled", "-f", str(config), "-c", "echo [target names]", "-c", "shutdown"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=20)
    assert "esp32.cpu0 esp32.cpu1" in result.stdout + result.stderr, result.stderr
    ids = [line for line in config.read_text().splitlines() if line.startswith("ftdi vid_pid")]
    assert ids == ["ftdi vid_pid 0x0403 0x6010"]


@needs_openocd
def test_the_real_openocd_without_hardware(tmp_path, monkeypatch):
    monkeypatch.setenv("LINUX_DEV_MCP_CONFIG", str(tmp_path / "missing.toml"))
    config = tmp_path / "board.cfg"
    config.write_text(
        "adapter driver dummy\nadapter speed 1000\ntransport select jtag\n"
        "jtag newtap chip cpu -irlen 4 -expected-id 0\ntarget create chip.cpu testee -chain-position chip.cpu\n"
    )
    with openocd.OpenOcd(str(config)) as board:
        assert "testee" in board.run("targets") and not board.is_cortex_m()
        # Not halt, resume, or memory: they crash OpenOCD itself with a "testee". The played OpenOCD above covers them.
        with pytest.raises(ToolError, match="could not do 'nonsense'.*invalid command"):
            board.run("nonsense")
    with pytest.raises(ToolError, match="Only faults of a Cortex-M"):
        openocd.crash_dump(str(config))
    config.write_text("adapter driver ftdi\nftdi vid_pid 0x0001 0x0001\nadapter speed 1000\n")
    with pytest.raises(ToolError, match="OpenOCD has ended.*Error"):
        openocd.OpenOcd(str(config))
    with pytest.raises(ToolError, match="does not exist"):
        openocd.OpenOcd(str(tmp_path / "other.cfg"))
