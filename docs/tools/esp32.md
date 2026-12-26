# ESP32 with ESP-IDF

<br/>

!!! abstract "ESP32 with ESP-IDF"
    Build our own firmware with ESP-IDF, run it on a **virtual ESP32** (`sim-esp32`) and on the **real board** (`board-esp32`), and test the board through **JTAG**.
    [Boards](../target-board.md) · [Pipeline Runner](pipeline.md) · [Virtual Board](virtual-board.md)

!!! warning "Planned"
    Nothing on this page is implemented yet, except reading the JTAG chip number (`CT-JTAG-001`). The [status](#status) shows what is ready.

```mermaid
flowchart LR
    SRC["ESP-IDF project"] -->|idf.py build| BIN["Firmware"]
    BIN --> SIM["sim-esp32 <br/> QEMU"]
    BIN -->|flash through JTAG| REAL["board-esp32 <br/> real ESP32"]
    SIM --> REP["Report"]
    REAL -->|JTAG tests| REP

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class SRC entry
    class BIN,REP result
    class SIM,REAL focus
```

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **ESP-IDF** | The official development kit for the ESP32: compiler, libraries, and `idf.py` |
    | **JTAG** | Four wires that control the processor from outside: stop it, read it, and write its flash |
    | **OpenOCD** | The program on the server that speaks JTAG through the FTDI adapter |
    | **QEMU** | A program that imitates the ESP32, so that firmware runs without a board |
    | **Flash** | The memory that keeps the firmware without power |

!!! question "Why is this important"
    | Reason | |
    |---|---|
    | **Our own firmware** | We know what it must do, so a test can tell right from wrong |
    | **The virtual board first** | A mistake in the firmware is found without touching the board, and needs no approval |
    | **JTAG** | It works even when the firmware hangs and prints nothing |

## Status

<br/>

| Order | Part | Status |
|---|---|---|
| 1 | Read the JTAG chip number: `CT-JTAG-001` | **Ready** |
| 2 | ESP-IDF, QEMU, and OpenOCD for the ESP32 on the server | Planned |
| 3 | Pipeline `sim-esp32`: build, then test on the virtual ESP32 | Planned |
| 4 | Pipeline `board-esp32`: build, flash, then test on the real board | Planned |
| 5 | More JTAG tests: `CT-JTAG-002` and later | Planned |

## Names

<br/>

Everything that belongs to a board has the same name.

| | Virtual | Real |
|---|---|---|
| Board in `devices.toml` | `sim-esp32` | `board-esp32` |
| Pipeline | `lnxdev-pipeline run sim-esp32` | `lnxdev-pipeline run board-esp32` |
| OpenOCD | - | `mcp/configs/board-esp32.cfg` |
| Approval | Not needed | Needed before every job that flashes or resets |

## Tools

<br/>

They are in `~/workspace/mcp/tools/`, so nothing is installed into the system.

| Tool | Used for | Why this one |
|---|---|---|
| ESP-IDF v6.1.1 | `idf.py build` | Has the compiler for the ESP32 |
| `qemu-system-xtensa` of Espressif | `sim-esp32` | The QEMU of Ubuntu has no ESP32 |
| `openocd-esp32` of Espressif | Flash and debug `board-esp32` | The OpenOCD 0.12 of Ubuntu can stop an ESP32, but cannot write its flash |
| `xtensa-esp32-elf-gdb` | Breakpoints and variables | Part of ESP-IDF |

## Pipelines

<br/>

| Stage | `sim-esp32` | `board-esp32` |
|---|---|---|
| CI | Build | Build |
| CD | Make the flash image, start QEMU | Write the flash through JTAG and check it |
| CT | The firmware starts and prints its text | The JTAG tests |

## JTAG Tests

<br/>

Only the first test works with any firmware. The others stop or restart the processor, so they need our own firmware.

| Test ID | Checks | Changes the board |
|---|---|---|
| **`CT-JTAG-001`** | The chip number is always the same | No |
| `CT-JTAG-002` | Stop and continue the processor | Stops it for a moment |
| `CT-JTAG-003` | After a reset, the firmware starts at its beginning | Restarts it |
| `CT-JTAG-004` | A value written to the RAM is read back | Writes the RAM |
| `CT-JTAG-005` | A breakpoint in our firmware is reached | Stops it for a moment |
| `CT-JTAG-006` | The flash has exactly the firmware that was built | Reads the flash |

!!! danger "The first flash deletes the old firmware for good"
    The board has a firmware that is not ours. It is erased, never read or copied, and cannot be restored.

!!! note "No serial log"
    The results on `board-esp32` come through JTAG. Its UART is not used.

!!! success "Next"
    Repeat a test and compare speeds in [Speed of the Repetition](../pytest_framework.md#speed-of-the-repetition).
