"""Runs inside the simulator: plays the synchronous FIFO of an FT2232H, and saves the bytes that the FPGA sends."""

import json
import os
import random
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge
from cocotb.utils import get_sim_time

CLOCK_PS = 16_666  # 60 MHz
IDLE_CLOCKS = 20_000  # nothing more will come


@cocotb.test()
async def run(dut):
    order = json.loads(os.environ["SIMULATION"])
    to_fpga, wanted, pauses = list(bytes.fromhex(order["send"])), order["receive"], order["pauses"]
    chance, received, contention = random.Random(1), [], 0
    dut.rst_n.value, dut.mode.value, dut.rxf_n.value, dut.txe_n.value = 0, order["mode"], 1, 1
    dut.data_in.value = "ZZZZZZZZ"
    cocotb.start_soon(Clock(dut.clk, CLOCK_PS, unit="ps", period_high=CLOCK_PS // 2).start())
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)
    rxf_n = txe_n = 1
    start = end = get_sim_time("ns")
    quiet = 0
    while len(received) < wanted and quiet < IDLE_CLOCKS:
        await RisingEdge(dut.clk)
        # Values read here are those before the edge, as a real chip sees them.
        reading, writing, driving = (int(pin.value) == 0 for pin in (dut.rd_n, dut.wr_n, dut.oe_n))
        contention += driving and writing
        quiet += 1
        if reading and not rxf_n:
            to_fpga.pop(0)
            quiet = 0
        if writing and not txe_n:
            received.append(int(dut.data_out.value))
            end, quiet = get_sim_time("ns"), 0
        rxf_n = int(not to_fpga or (pauses and chance.random() < 0.2))
        txe_n = int(bool(pauses) and chance.random() < 0.2)
        dut.rxf_n.value, dut.txe_n.value = rxf_n, txe_n
        dut.data_in.value = to_fpga[0] if driving and to_fpga else "ZZZZZZZZ"
    await ClockCycles(dut.clk, 3)
    answer = {"received": bytes(received).hex(), "ns": end - start, "contention": contention, "not_taken": len(to_fpga)}
    Path(os.environ["SIMULATION_ANSWER"]).write_text(json.dumps(answer))
