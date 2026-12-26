"""Runs inside the simulator: gives the PWM a clock of 50 MHz, a reset, and one duty after another."""

import json
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

RESET_CLOCKS = 5


@cocotb.test()
async def run(dut):
    order = json.loads(os.environ["SIMULATION"])
    dut.rst_n.value, dut.duty.value = 0, order["duties"][0]
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    await ClockCycles(dut.clk, RESET_CLOCKS)
    dut.rst_n.value = 1
    for duty in order["duties"]:
        dut.duty.value = duty
        await ClockCycles(dut.clk, 100 * order["periods"])
