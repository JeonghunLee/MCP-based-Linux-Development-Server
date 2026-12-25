"""Flash, reset, and read the virtual board through the MCP server."""

import asyncio
import os
import shutil
import signal
import subprocess
from pathlib import Path

import pytest

TOOLS = ("qemu-system-arm", "arm-none-eabi-as", "arm-none-eabi-ld", "make", "gdb-multiarch")
MISSING = [tool for tool in TOOLS if not shutil.which(tool)]

# CI installs the tools, so a missing tool there is a failure instead of a skip.
pytestmark = pytest.mark.skipif(bool(MISSING) and "CI" not in os.environ, reason=f"not installed: {MISSING}")


@pytest.fixture(scope="module")
def firmware(tmp_path_factory):
    source = Path(__file__).parents[2] / "examples" / "firmware"
    build = tmp_path_factory.mktemp("firmware")
    subprocess.run(["make", "-B", "-C", build, "-f", source / "Makefile", f"VPATH={source}"], check=True)
    return str(build / "hello.elf")


@pytest.fixture(scope="module")
def crash_firmware(firmware):
    """Return the crashing example and the address of the instruction that faults."""
    path = Path(firmware).with_name("crash.elf")
    symbols = subprocess.run(["arm-none-eabi-nm", path], check=True, capture_output=True, text=True).stdout
    [address] = [line.split()[0] for line in symbols.splitlines() if line.endswith(" crash")]
    return str(path), f"0x{address}"


async def call(client, tool, device="sim-1", **kwargs):
    return await client.call_tool(tool, {"device": device, **kwargs})


async def ok(client, tool, **kwargs):
    result = await call(client, tool, **kwargs)
    assert not result.is_error, result.content
    return result.structured_content


async def error(client, tool, **kwargs):
    result = await call(client, tool, **kwargs)
    assert result.is_error
    return result.content[0].text


def qemu_processes(main_mcp):
    """Return the PIDs of the server that holds the lock, and of the QEMU processes of its Target Board MCP."""
    [server] = [claim["pid"] for claim in main_mcp.registry.status()["claims"] if claim["resource"] == "sim-1"]
    board = main_mcp.sub_mcps.boards["sim-1"].process._process.pid
    children = [
        int(pid) for task in Path(f"/proc/{board}/task").iterdir() for pid in (task / "children").read_text().split()
    ]
    return server, [pid for pid in children if Path(f"/proc/{pid}/comm").read_text().startswith("qemu")]


def is_running(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except OSError:
        return False


async def wait_until_stopped(pid):
    async with asyncio.timeout(10):
        while is_running(pid):
            await asyncio.sleep(0.05)


def test_flash_read_and_reset(connect, firmware):
    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            assert "Call flash_firmware first" in await error(codex, "reset_target")

            await ok(codex, "flash_firmware", firmware=firmware)
            log = await ok(codex, "read_uart_log", wait_for="tick\ntick\n")
            assert log["text"].startswith("boot\ntick\ntick\n")
            assert log["running"] and not log["truncated"]

            for _ in range(3):
                await ok(codex, "reset_target")
                log = await ok(codex, "read_uart_log", wait_for="tick\n")
                assert log["text"].startswith("boot\ntick\n")
                assert log["text"].count("boot") == 1

            log = await ok(codex, "read_uart_log", wait_for="never printed", timeout_seconds=0.2)
            assert "never printed" not in log["text"]

    asyncio.run(scenario())


def test_requires_the_lock(connect, firmware):
    async def scenario():
        async with connect("codex") as codex, connect("claude") as claude:
            assert "Call lock_device first" in await error(codex, "flash_firmware", firmware=firmware)
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)
            for tool in ("reset_target", "read_uart_log"):
                assert "Call lock_device first" in await error(claude, tool)

    asyncio.run(scenario())


def test_board_stops_with_the_lock(connect, firmware, main_mcp):
    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)
            _, [first] = qemu_processes(main_mcp)
            await ok(codex, "flash_firmware", firmware=firmware)
            _, [second] = qemu_processes(main_mcp)
            assert not is_running(first)

            await ok(codex, "unlock_device")
            assert not is_running(second)

            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)
            _, [third] = qemu_processes(main_mcp)
            await asyncio.sleep(11)  # longer than an idle tool thread lives
            assert is_running(third)
            await ok(codex, "lock_device", purpose="test", timeout_seconds=1)
            await wait_until_stopped(third)

    asyncio.run(scenario())


def test_board_stops_when_the_server_is_killed(connect, firmware, main_mcp):
    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)
            server, [qemu] = qemu_processes(main_mcp)
            os.kill(server, signal.SIGKILL)
            await wait_until_stopped(qemu)

    asyncio.run(scenario())


def test_read_register(connect, firmware):
    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)
            await ok(codex, "read_uart_log", wait_for="tick")

            async def read(register):
                return (await ok(codex, "read_register", register=register))["result"]

            assert await read("r4") == "0x40004000"  # UART0, set by the firmware
            assert await read("SP") == "0x20010000"
            assert await read("0x40004010") == "0x00000010"  # BAUDDIV, set by the firmware
            assert await read("0x0") == "0x20010000"  # first vector

            for register in ("r16", "0x40004001", "0x100000000", "0x0; quit", "-4"):
                assert "neither a core register" in await error(codex, "read_register", register=register)
            assert "Nothing is mapped" in await error(codex, "read_register", register="0x90000000")

            dump = await ok(codex, "get_crash_dump")
            assert not dump["crashed"] and dump["running"] and dump["fault_flags"] == []

            # The board still runs after being paused.
            await ok(codex, "reset_target")
            await ok(codex, "read_uart_log", wait_for="tick\ntick\n")

    asyncio.run(scenario())


def test_crash_dump(connect, crash_firmware):
    path, pc = crash_firmware

    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=path)
            assert (await ok(codex, "read_uart_log", wait_for="tick\n"))["text"] == "boot\ntick\n"

            async with asyncio.timeout(10):
                while not (dump := await ok(codex, "get_crash_dump"))["crashed"]:
                    await asyncio.sleep(0.05)
            assert dump["running"]
            assert dump["summary"] == f"HardFault at pc {pc}."
            assert dump["fault_address"] == "0x90000000"
            assert [flag.split(":")[0] for flag in dump["fault_flags"]] == ["PRECISERR", "FORCED"]
            assert dump["fault_frame"]["pc"] == pc
            assert dump["registers"]["r7"] == "0x90000000"

    asyncio.run(scenario())


def test_write_uart(connect, firmware):
    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)
            await ok(codex, "read_uart_log", wait_for="boot")
            await ok(codex, "write_uart", text="#%")
            log = (await ok(codex, "read_uart_log", wait_for="%"))["text"]
            assert "#" in log and "%" in log

    asyncio.run(scenario())


def test_gdb(connect, firmware):
    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)

            async def gdb(*commands, **kwargs):
                return await ok(codex, "run_gdb", firmware=firmware, commands=list(commands), **kwargs)

            result = await gdb("break print", "continue", "info registers pc", "x/s $r0")
            assert not result["timed_out"]
            assert "Breakpoint 1, print ()" in result["output"]
            assert 'tick\\n"' in result["output"]

            # The board runs on, without the breakpoint.
            await ok(codex, "reset_target")
            await ok(codex, "read_uart_log", wait_for="tick\ntick\n")

            result = await gdb("continue", "info registers pc", timeout_seconds=1)
            assert result["timed_out"]
            assert "SIGINT" in result["output"] and "pc " in result["output"]
            await ok(codex, "reset_target")
            await ok(codex, "read_uart_log", wait_for="tick\ntick\n")

    asyncio.run(scenario())


def test_profile_firmware(connect, firmware):
    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=firmware)
            [top, *_] = (await ok(codex, "profile_firmware", seconds=1))["result"]
            assert top["function"] == "delay"
            assert top["percent"] > 80

    asyncio.run(scenario())


def test_reports_crashed_firmware(connect, firmware, tmp_path):
    crashing = tmp_path / "crashing.elf"
    data = Path(firmware).read_bytes()
    vectors = (0x20010000).to_bytes(4, "little")
    start = data.index(vectors)
    crashing.write_bytes(data[: start + 4] + bytes(60) + data[start + 64 :])  # clear every vector

    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            await ok(codex, "flash_firmware", firmware=str(crashing))
            log = await ok(codex, "read_uart_log", wait_for="boot")
            assert log == {"text": "", "truncated": False, "running": False}
            assert "Lockup" in await error(codex, "reset_target")
            dump = await ok(codex, "get_crash_dump")
            assert dump["crashed"] and not dump["running"]
            assert "Lockup" in dump["summary"]
            assert len(dump["registers"]) == 17

            await ok(codex, "flash_firmware", firmware=firmware)
            assert (await ok(codex, "read_uart_log", wait_for="tick"))["running"]

    asyncio.run(scenario())


def test_rejects_bad_firmware_and_devices_without_a_target(connect, firmware, tmp_path):
    text = tmp_path / "firmware.txt"
    text.write_text("not firmware")
    data = Path(firmware).read_bytes()
    truncated = {}
    for size in (30, 60, data.index(b"boot\n")):
        truncated[size] = tmp_path / f"truncated-{size}.elf"
        truncated[size].write_bytes(data[:size])
    unlinked = Path(firmware).with_name("hello.o")

    async def scenario():
        async with connect("codex") as codex:
            await ok(codex, "lock_device", purpose="test")
            assert "absolute path" in await error(codex, "flash_firmware", firmware="hello.elf")
            assert "No firmware file" in await error(codex, "flash_firmware", firmware="/nonexistent.elf")
            assert "not an ELF file" in await error(codex, "flash_firmware", firmware=str(text))
            assert "not a 32-bit" in await error(codex, "flash_firmware", firmware="/bin/sh")
            for path in truncated.values():
                assert "is truncated" in await error(codex, "flash_firmware", firmware=str(path))
            assert "nothing to load" in await error(codex, "flash_firmware", firmware=str(unlinked))
            await ok(codex, "lock_device", device="board-a", purpose="test")
            assert "neither target nor openocd" in await error(codex, "flash_firmware", device="board-a", firmware=firmware)

    asyncio.run(scenario())
