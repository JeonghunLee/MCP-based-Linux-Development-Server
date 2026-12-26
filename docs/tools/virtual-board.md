# Virtual Board

<br/>

!!! abstract "Virtual Board"
    Flash, reset, and debug firmware **without hardware** on a Cortex-M3 board (`mps2-an385`) emulated by QEMU.
    When firmware fails, continue with [Crash Analysis](crash-analysis.md). For a virtual ESP32, see [ESP32](esp32.md).

```mermaid
flowchart LR
    SRC["hello.s"] -->|make| ELF["hello.elf"]
    ELF -->|flash_firmware| QEMU["QEMU <br/> Cortex-M3"]
    QEMU -->|read_uart_log| LOG["boot <br/> tick <br/> tick"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class SRC entry
    class ELF,LOG result
    class QEMU focus
```

## Setup

<br/>

1. Install QEMU, the ARM assembler, and GDB.

    ```bash
    sudo apt install qemu-system-arm binutils-arm-none-eabi gdb-multiarch make
    ```

2. Build the example firmware. The installation has copied it to `project-main`, if there was no project yet.

    ```bash
    make -C ~/workspace/project-main
    ```

3. Add a virtual board to `~/.config/lnxdev-mcp/devices.toml`.

    ```toml
    [devices.sim-1]
    description = "QEMU Cortex-M3 board"
    target = "qemu-mps2-an385"
    ```

## Run Firmware

<br/>

Ask the agent, for example:

!!! example "Prompt"
    Lock sim-1, flash /home/me/workspace/project-main/hello.elf, and show the UART log until "tick" appears.

| Behavior | Detail |
|---|---|
| Firmware file | An absolute path to a 32-bit ARM ELF file on the Linux development server |
| UART log | Keeps the last 32 KiB and starts again at every flash or reset |
| UART input | `hello.elf` echoes what `write_uart` sends |
| End of the lock | Stops the board; its firmware and log are gone |

!!! note "Limits of emulation"
    QEMU does not reproduce exact timing, power behavior, or board-specific peripherals.

!!! success "Next"
    Debug with [Serial and GDB](serial-and-gdb.md), or find out why firmware fails with [Crash Analysis](crash-analysis.md).
