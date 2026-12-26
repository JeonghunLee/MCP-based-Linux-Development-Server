# Crash Analysis

<br/>

!!! abstract "Crash Analysis"
    `get_crash_dump` explains why firmware stopped: the **fault type**, its **cause**, and the **instruction** that failed.
    It works on the [Virtual Board](virtual-board.md), and on a real Cortex-M board with [OpenOCD](serial-and-gdb.md#openocd), which was not tried with real hardware yet. For an ESP32, see [Tests Inside the Firmware](esp32.md#tests-inside-the-firmware).

```mermaid
flowchart LR
    CRASH["Firmware fault"] --> DUMP["get_crash_dump"]
    DUMP --> PC["Failing pc"]
    PC -->|addr2line| SRC["Source line"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class CRASH entry
    class PC,SRC result
    class DUMP focus
```

## Try It

<br/>

`crash.elf` reads an unmapped address after its first `tick`.

!!! example "Prompt"
    Flash /home/me/workspace/project-main/crash.elf on sim-1 and explain why it crashes.

Then find the instruction in the source or symbol table, using the reported `pc`:

```bash
arm-none-eabi-addr2line -f -e ~/workspace/project-main/crash.elf 0x00000056
```

## Read the Result

<br/>

| Field | Meaning |
|---|---|
| **`summary`** | The fault and the address of the failing instruction |
| `fault_flags` | Causes reported by the processor, such as `PRECISERR` or `DIVBYZERO` |
| `fault_address` | The address whose access failed, if known |
| `fault_frame` | Registers at the moment of the fault |
| `registers` | Registers now, usually inside the fault handler |
| `stack` | 16 words from `sp` upwards |

!!! warning "When the result is incomplete"
    - **Lockup:** if the fault handler faults too, the virtual board stops and only the registers are available.
    - **Process stack:** for code such as RTOS tasks, the cause is reported but not the `pc`.

!!! success "Next"
    See every tool in [MCP Overview](overview.md).

!!! info "Blog, in Korean: Find the place of a crash"
    | Post | Topic |
    |---|---|
    | [ESP32 Backtrace 와 addr2line](https://ahyuo79.blogspot.com/2021/05/esp32-backtrace-addr2line.html) | From a backtrace of an ESP32 to the line of the source |
    | [GNU binutils 관련 정리](https://ahyuo79.blogspot.com/2014/12/readelf-s.html) | GNU binutils: `addr2line`, `readelf`, `objdump` |
    | [Linker script](https://ahyuo79.blogspot.com/2018/04/link-script.html) | Linker script: which address belongs to what |

    All posts: [Debug-Trace](https://ahyuo79.blogspot.com/search/label/Debug-Trace) · [Debug-Binutils](https://ahyuo79.blogspot.com/search/label/Debug-Binutils) · [Lang-LinkerScript](https://ahyuo79.blogspot.com/search/label/Lang-LinkerScript)
