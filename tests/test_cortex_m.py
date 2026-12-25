"""Fault decoding for states that the example firmware does not reach."""

from linux_dev_mcp.sub_mcp.debug.cortex_m import BFAR, CFSR, MMFAR, decode

SP = 0x2000FF00
FRAME = [0, 1, 2, 3, 12, 0x153, 0x234, 0x21000000]  # r0-r3, r12, lr, pc, xpsr


def crash(stack, cfsr, lr=0xFFFFFFF9, exception=3):
    memory = {CFSR: [cfsr, 1 << 30], BFAR: [0x90000000], MMFAR: [0x10], SP: stack}
    registers = {"sp": SP, "lr": lr, "pc": 0x100, "xpsr": 0x01000000 | exception}
    return decode(registers, lambda address, count: memory[address][:count])


def test_finds_the_frame_above_registers_pushed_by_the_handler():
    for pushed in ([], [0x2000FF80], [0x2000FF80, 0xFFFFFFF9]):
        dump = crash(pushed + FRAME + [0x234, 0x01000000], cfsr=1 << 25)
        assert dump.fault_frame["pc"] == "0x00000234"
        assert dump.fault_flags[0].startswith("DIVBYZERO")
        assert dump.fault_address is None


def test_jump_without_the_thumb_bit():
    dump = crash([0, 1, 2, 3, 12, 0x153, 0x20000000, 0x20000000], cfsr=1 << 17)
    assert dump.fault_frame["pc"] == "0x20000000"


def test_reports_no_pc_when_it_is_unknown():
    assert crash([0] * 16, cfsr=1 << 25).fault_frame is None
    assert crash([], cfsr=1 << 25).fault_frame is None

    dump = crash(FRAME, cfsr=1 << 25, lr=0xFFFFFFFD)
    assert dump.fault_frame is None
    assert "process stack" in dump.summary


def test_fault_address_follows_the_valid_bits():
    assert crash(FRAME, cfsr=1 << 1).fault_address is None
    assert crash(FRAME, cfsr=1 << 1 | 1 << 7, exception=4).fault_address == "0x00000010"
    assert crash(FRAME, cfsr=1 << 9 | 1 << 15, exception=5).fault_address == "0x90000000"
