"""Decode the fault state of a Cortex-M3."""

from collections.abc import Callable
from dataclasses import dataclass

CFSR, HFSR, MMFAR, BFAR = 0xE000ED28, 0xE000ED2C, 0xE000ED34, 0xE000ED38

EXCEPTIONS = {2: "NMI", 3: "HardFault", 4: "MemManage", 5: "BusFault", 6: "UsageFault"}
FAULTS = (3, 4, 5, 6)

CFSR_FLAGS = {
    0: "IACCVIOL: instruction access violation",
    1: "DACCVIOL: data access violation",
    3: "MUNSTKERR: MemManage fault on exception return",
    4: "MSTKERR: MemManage fault on exception entry",
    8: "IBUSERR: instruction bus error",
    9: "PRECISERR: precise data bus error",
    10: "IMPRECISERR: imprecise data bus error",
    11: "UNSTKERR: BusFault on exception return",
    12: "STKERR: BusFault on exception entry",
    16: "UNDEFINSTR: undefined instruction",
    17: "INVSTATE: invalid state, such as a jump to an address without the Thumb bit",
    18: "INVPC: invalid exception return",
    19: "NOCP: coprocessor access",
    24: "UNALIGNED: unaligned access",
    25: "DIVBYZERO: division by zero",
}
HFSR_FLAGS = {1: "VECTTBL: vector table read error", 30: "FORCED: escalated from another fault"}
MMARVALID, BFARVALID, INVSTATE = 1 << 7, 1 << 15, 1 << 17

FRAME = ("r0", "r1", "r2", "r3", "r12", "lr", "pc", "xpsr")
STACK_WORDS = 16
CODE_START, CODE_END = 0x40, 0x20000000


@dataclass
class CrashDump:
    crashed: bool
    running: bool  # False after a lockup, which ends the virtual board
    summary: str
    fault_flags: list[str]
    fault_address: str | None  # the address whose access failed
    fault_frame: dict[str, str] | None  # registers at the fault; pc is the faulting instruction
    registers: dict[str, str]  # registers now, usually inside the fault handler
    stack: list[str]  # words from sp upwards


def to_hex(value: int) -> str:
    return f"0x{value:08x}"


def _find_frame(stack: list[int], lr: int, cfsr: int) -> dict[str, int] | None:
    """Find the registers that the processor pushed on the main stack at the fault.

    They are at sp, or a few words above it if the handler pushed registers of its own.
    """
    for offset in range(len(stack) - len(FRAME) + 1):
        frame = dict(zip(FRAME, stack[offset:]))
        pc, xpsr = frame["pc"], frame["xpsr"]
        if xpsr & 0x00F00000 or pc & 1:
            continue  # reserved bits are set, or not an instruction address
        if lr == 0xFFFFFFF9 and xpsr & 0x1FF:
            continue  # the fault came from thread mode, where the exception number is 0
        if xpsr & 1 << 24 and CODE_START <= pc < CODE_END:
            return frame
        if offset == 0 and cfsr & INVSTATE and not xpsr & 1 << 24:
            return frame  # the jump that lost the Thumb bit can lead anywhere
    return None


def decode(registers: dict[str, int], read_words: Callable[[int, int], list[int]]) -> CrashDump:
    """Describe the state of a paused processor. read_words may return fewer words than requested."""
    cfsr, hfsr = read_words(CFSR, 2)
    exception = registers["xpsr"] & 0x1FF
    crashed = exception in FAULTS
    stack = read_words(registers["sp"], STACK_WORDS)

    address = None
    if cfsr & BFARVALID:
        [address] = read_words(BFAR, 1)
    elif cfsr & MMARVALID:
        [address] = read_words(MMFAR, 1)

    frame = None
    if not crashed:
        name = EXCEPTIONS.get(exception, f"exception {exception}")
        summary = f"No fault is active. The processor is in {name if exception else 'thread mode'}."
    elif registers["lr"] == 0xFFFFFFFD:
        summary = f"{EXCEPTIONS[exception]}. The fault frame is on the process stack, which cannot be read."
    elif frame := _find_frame(stack, registers["lr"], cfsr):
        summary = f"{EXCEPTIONS[exception]} at pc {to_hex(frame['pc'])}."
    else:
        summary = f"{EXCEPTIONS[exception]}. The fault frame was not found near sp."

    return CrashDump(
        crashed=crashed,
        running=True,
        summary=summary,
        fault_flags=[text for bit, text in CFSR_FLAGS.items() if cfsr >> bit & 1]
        + [text for bit, text in HFSR_FLAGS.items() if hfsr >> bit & 1],
        fault_address=None if address is None else to_hex(address),
        fault_frame=frame and {name: to_hex(value) for name, value in frame.items()},
        registers={name: to_hex(value) for name, value in registers.items()},
        stack=[to_hex(word) for word in stack],
    )
