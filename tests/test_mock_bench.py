"""The whole way with a virtual board as DUT and a simulated instrument: build, flash, UART, measure. No hardware."""

import asyncio
import os
import shutil
from pathlib import Path

import pytest

from test_equipment import bench, library, ok, refused  # noqa: F401

TOOLS = ("gcc", "make", "qemu-system-arm", "arm-none-eabi-as", "arm-none-eabi-ld")
MISSING = [tool for tool in TOOLS if not shutil.which(tool)]
pytestmark = pytest.mark.skipif(bool(MISSING) and "CI" not in os.environ, reason=f"not installed: {MISSING}")


@pytest.fixture
def project(bench):  # noqa: F811
    folder, _ = bench
    source = folder / "firmware"
    shutil.copytree(Path(__file__).parent.parent / "examples" / "firmware", source)
    with (folder / "devices.toml").open("a") as config:
        config.write(
            f'[pipelines.dut]\ndirectory = "{source}"\ndevice = "sim-1"\nfirmware = "hello.elf"\n'
            'build = { firmware = { command = ["make", "-B"] } }\ntest = { boot = { expect = "tick" } }\n'
        )
    return folder


def test_build_flash_and_measure(connect, project, main_mcp):
    async def scenario():
        async with connect("claude") as claude, connect("codex") as codex:
            build = await ok(claude, "build_project", pipeline="dut", wait_seconds=20)
            assert build["report"]["passed"], build

            for device in ("sim-1", "scope"):
                await ok(claude, "lock_device", device=device, purpose="mock bench")
            await ok(claude, "flash_firmware", device="sim-1", firmware=str(project / "firmware" / "hello.elf"))
            # The board and the instrument work at the same time, each in its own process.
            uart, waveform = await asyncio.gather(
                ok(claude, "read_uart_log", device="sim-1", wait_for="tick", timeout_seconds=10),
                ok(claude, "capture_waveform", device="scope", channels=[2]),
            )
            assert "tick" in uart["text"] and waveform["channels"][0]["frequency_hz"] == 1000
            boards = main_mcp.sub_mcps.boards
            assert len({boards[name].process._process.pid for name in ("sim-1", "scope")}) == 2

            status = {entry["name"]: entry["status"] for entry in (await ok(codex, "get_mcp_status"))["result"]}
            assert status["Target Board MCP sim-1"] == status["Equipment MCP scope"] == "busy"
            assert "locked by" in await refused(codex, "lock_device", device="scope", purpose="test")

            # An instrument that fails does not disturb the board.
            (project / "broken").touch()
            assert "device lost" in await refused(claude, "measure_voltage", device="scope")
            assert (await ok(claude, "read_uart_log", device="sim-1"))["running"]

            run = await ok(claude, "run_pipeline", pipeline="dut", wait_seconds=20)
            assert run["passed"], run
            for device in ("sim-1", "scope"):
                await ok(claude, "unlock_device", device=device)
            assert not main_mcp.sub_mcps.boards

    asyncio.run(scenario())
    [report] = (project / "result").glob("*-dut/report.json")
    assert '"board": "MOCK sim-1"' in report.read_text()
