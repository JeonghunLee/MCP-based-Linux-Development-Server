# ESP32 with ESP-IDF

<br/>

!!! abstract "ESP32 with ESP-IDF"
    Build our own firmware with ESP-IDF, run it on a **virtual ESP32** (`Sim-ESP32`) and on the **real board** (`Board-ESP32`), and test the board through **USB-JTAG** and **USB-UART**.
    [Boards](../target-board.md) · [Pipeline Runner](pipeline.md) · [Virtual Board](virtual-board.md)

!!! success "Works"
    Both pipelines passed on 2026-12-26, on the virtual and on the real ESP32. The [status](#status) shows each part.

```mermaid
flowchart LR
    SRC["ESP-IDF project"] -->|idf.py build| BIN["Firmware"]
    BIN --> SIM["Sim-ESP32 <br/> QEMU"]
    BIN -->|flash through USB-JTAG| REAL["Board-ESP32 <br/> real ESP32"]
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
    | **USB-JTAG** | JTAG through USB, here channel A of the FT2232H: four wires that control the processor from outside, stop it, read it, and write its flash |
    | **USB-UART** | The serial connection through USB, here channel B of the FT2232H: the firmware prints its log, and a test can send text to it |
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

| Part | Virtual: `Sim-ESP32` | Real: `Board-ESP32` |
|---|---|---|
| Build with ESP-IDF | **Passed** | **Passed** |
| Flash | **Passed** | **Passed**, through USB-JTAG |
| USB-UART: start, text, and echo | **Passed** | **Passed** |
| Breakpoint with GDB | **Passed** | **Passed** |
| `CT-JTAG-001` to `CT-JTAG-004` | Only as `mock` | **Passed** |
| [USB-UART tests](../pytest_framework.md#usb-uart-of-the-target-board) `CT-UART-002` to `004` | Only as `mock` | **Passed** |
| [Tests inside the firmware](#tests-inside-the-firmware) `CT-ESP32-001` to `006` | Only as `mock` | **Passed** |
| [Profiler](../test-framework/profiler.md#on-a-real-board) | `profile_firmware` | **Passed**: 21% to 24% measured, 25% expected |

## Run It

<br/>

1. Install ESP-IDF once on the server. It needs about 3 GB, a few minutes, and no `sudo`.

    ```bash
    bash scripts/setup_esp_idf.sh
    ```

2. Register the boards in `~/workspace/mcp/configs/devices.toml`. The examples are in [`devices.toml`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/blob/main/mcp/configs/devices.toml).

    ```toml
    [devices.Sim-ESP32]
    description = "QEMU ESP32"
    target = "qemu-esp32"
    ```

3. Run the pipelines.

    | Goal | Command |
    |---|---|
    | **Test without hardware** | `lnxdev-pipeline run Sim-ESP32` |
    | Test the real board, after the approval of the user | `lnxdev-pipeline run Board-ESP32 --approved` |
    | Only the JTAG tests, without a new firmware | `lnxdev-board-test run "CT-JTAG-*" --fixture-mode hil --approved` |

The first build takes about a minute.

## Names

<br/>

Everything that belongs to a board has the same name.

| | Virtual | Real |
|---|---|---|
| Board in `devices.toml` | `Sim-ESP32` | `Board-ESP32` |
| Pipeline | `lnxdev-pipeline run Sim-ESP32` | `lnxdev-pipeline run Board-ESP32` |
| OpenOCD | - | `mcp/configs/Board-ESP32.cfg` |
| Approval | Not needed | Needed before every job that flashes or resets |

## Tools

<br/>

They are in `~/workspace/mcp/tools/`, so nothing is installed into the system.

| Tool | Used for | Why this one |
|---|---|---|
| ESP-IDF v6.1.1 | `idf.py build` | Has the compiler for the ESP32 |
| `qemu-system-xtensa` of Espressif | `Sim-ESP32` | The QEMU of Ubuntu has no ESP32 |
| `openocd-esp32` of Espressif | Flash and debug `Board-ESP32` | The OpenOCD 0.12 of Ubuntu can stop an ESP32, but cannot write its flash |
| `xtensa-esp32-elf-gdb` | Breakpoints and variables | Part of ESP-IDF |

!!! info "Blog, in Korean: ESP32 and ESP-IDF"
    | Post | Topic |
    |---|---|
    | [ESP32 관련구성 및 VSCode](https://ahyuo79.blogspot.com/2021/03/esp32-vscode.html) | ESP32 boards and ESP-IDF |
    | [Cmake 와 Kconfig](https://ahyuo79.blogspot.com/2022/10/cmake-kconfig.html) | CMake and Kconfig, as ESP-IDF uses them |
    | [ESP32 와 FreeRTOS](https://ahyuo79.blogspot.com/2021/10/esp32-freertos.html) | FreeRTOS on an ESP32 |

    All posts: [MCU-ESP32](https://ahyuo79.blogspot.com/search/label/MCU-ESP32) · [MCU-ESP32S3](https://ahyuo79.blogspot.com/search/label/MCU-ESP32S3) · [MCU-ESP32-Env](https://ahyuo79.blogspot.com/search/label/MCU-ESP32-Env)

## Pipelines

<br/>

| Stage | `Sim-ESP32` | `Board-ESP32` |
|---|---|---|
| CI | Build | Build |
| CD | Make the flash image, start QEMU | Write the flash through JTAG and check it |
| CT | The firmware starts and prints its text on the UART | The same text on the UART, then the JTAG tests |

!!! example "Screen: all steps on the real board"
    The last part of the report of `lnxdev-pipeline run Board-ESP32`. The colors were added for this page.

    ![Nine steps from build to after-debug, all passed, with their seconds](../imgs/esp32_pipeline.png)

    | Step | What it proves |
    |---|---|
    | **`build.build`** | The source can be built |
    | **`deploy.flash`** | The firmware is in the flash, and was compared after writing |
    | `test.boot`, `test.tick` | The firmware starts, and keeps running |
    | `test.echo` | The board also receives: it sends back the character `#` |
    | `test.breakpoint` | GDB can stop the firmware in the function `tick` |
    | `test.jtag` | The four JTAG tests below |
    | `test.hot-spots` | The [Profiler](../test-framework/profiler.md#on-a-real-board) can measure the firmware |
    | **`test.after-debug`** | The board still works after all of this |

    `0` seconds means that the text was already there. The first step that fails is where you look for the cause.

### Quick Check

`Board-ESP32-Check` is only CT: it tests the board without building and **without writing the flash**. One run takes about 10 seconds, so it can repeat often.

```bash
lnxdev-pipeline run Board-ESP32-Check --approved                             # once
lnxdev-pipeline run Board-ESP32-Check --approved --repeat 20 --interval 5    # to find a rare failure
```

| Step | Pause before | What it proves |
|---|---|---|
| **`test.alive`** | - | The firmware runs |
| `test.echo` | 1 s | USB-UART works in both directions |
| `test.memory` | 1 s | The firmware answers a command with its free memory |
| `test.jtag` | 2 s | USB-JTAG reads the chip number, stops and continues the processor, and writes the RAM: `CT-JTAG-001`, `002`, and `004` |
| **`test.after-jtag`** | 2 s | The firmware goes on afterwards |

!!! note "Before the first run"
    The board needs our test firmware. Run the pipeline `Board-ESP32` once.

## JTAG Tests

<br/>

Only the first test leaves the board alone. The others stop or restart the processor, so use them only on a board that is free for tests.

| Test ID | Checks | Changes the board |
|---|---|---|
| **`CT-JTAG-001`** | The chip number is always the same | No |
| `CT-JTAG-002` | Stop and continue the processor | Stops it for a moment |
| `CT-JTAG-003` | After a reset, the firmware starts at its beginning | Restarts it |
| `CT-JTAG-004` | A value written to the RAM is read back | Writes the RAM |

Two more checks are steps of the pipeline `Board-ESP32`, because they need the firmware that was just built: a **breakpoint** in `tick()`, and the **content of the flash**, which is compared after writing.

!!! bug "Found by these tests"
    `CT-JTAG-001` failed each time directly after OpenOCD had used the adapter: one old byte was left in the FT2232H. The test now discards it first.

!!! info "Blog, in Korean: JTAG with an ESP32"
    | Post | Topic |
    |---|---|
    | [ESP32 OpenOCD 와 GDB 사용](https://ahyuo79.blogspot.com/2021/04/esp32-openocd.html) | OpenOCD and GDB |
    | [ESP32 OpenOCD 설정 과 VS Code 설정](https://ahyuo79.blogspot.com/2021/08/esp32-openocd-gdb-on-window.html) | OpenOCD on Windows, and VS Code |
    | [ESP32 OpenOCD 및 Python 관리](https://ahyuo79.blogspot.com/2021/05/esp32-openocd-python.html) | OpenOCD, `gdbgui`, and versions of Python |

    All posts: [OpenOCD](https://ahyuo79.blogspot.com/search/label/OpenOCD) · [MCU-ESP32-Env](https://ahyuo79.blogspot.com/search/label/MCU-ESP32-Env)

## Tests Inside the Firmware

<br/>

Some things only the chip itself can test. So the test starts them with a text on the UART, such as `!test wifi`, and reads the result. They need no wires except those of USB-JTAG and USB-UART.

```bash
lnxdev-board-test run "CT-ESP32-*" --fixture-mode hil --approved
```

| Test ID | Checks | Result on 2026-12-26 |
|---|---|---|
| `CT-ESP32-001` | Free memory, and that nothing is lost in 10 requests | 266 kB free, 0 lost |
| **`CT-ESP32-002`** | The radio receives Wi-Fi networks | 5 to 7 networks |
| [`CT-SNIFFER-*`](../test-framework/test-equipment.md#wi-fi-sniffer) | `!test radio`: the board sends 200 frames, and a second device listens | All 200 were sent |
| **`CT-ESP32-003`** | After a crash, the report names the function | `crash_here`, called by `run_test` |
| `CT-ESP32-005` | FreeRTOS measures the time of each task: `work` needs a quarter of one processor | `work` 25.0%, `IDLE0` 99.9%, `IDLE1` 74.5% |
| `CT-ESP32-006` | A command that arrives letter by letter, as from a very busy computer, still runs | 0 of 10 runs failed, with 5, 30, and 100 ms between two letters |
| `CT-ESP32-004` | When the firmware hangs, the watchdog restarts the board and the report names the function | `hang_here`, called by `run_test` |

!!! info "Wi-Fi without a password"
    The board only listens. It joins no network, and the result has only the number of networks and the strength of the strongest one, not the names.

!!! warning "OpenOCD switches the watchdogs off"
    After a debug session, a hanging ESP32 stays silent for ever. A reset by OpenOCD does not help, so these tests restart the board with the reset line of its adapter first.

!!! danger "The first flash deletes the firmware on the board"
    It cannot be restored afterwards. So flash a board only when its firmware is not needed any more.

!!! note "USB-JTAG and USB-UART at the same time"
    The FT2232H has two channels: **USB-JTAG** on channel A and the **USB-UART** on channel B. So a test can stop the processor and read the log in the same run.

!!! success "Next"
    Repeat a test and compare speeds in [Speed of the Repetition](../pytest_framework.md#speed-of-the-repetition).

!!! info "Blog, in Korean: Memory, crash, and Wi-Fi of an ESP32"
    | Post | Topic |
    |---|---|
    | [ESP32 의 Memory 구성-1 (Address Map)](https://ahyuo79.blogspot.com/2021/12/esp32-memory.html) | Memory 1: address map |
    | [ESP32 의 Memory 구성-2 (Internal Memory)](https://ahyuo79.blogspot.com/2022/01/esp32-memory-2-internal-memory.html) | Memory 2: internal memory |
    | [ESP32 의 Memory 구성-3 (External Memory-1)](https://ahyuo79.blogspot.com/2022/02/esp32-memory-3-external-memory-1.html) | Memory 3: external memory |
    | [ESP32 의 Memory 구성-4 (External Memory-2)](https://ahyuo79.blogspot.com/2022/02/esp32-memory-4-external-memory-2.html) | Memory 4: external memory, continued |
    | [ESP32 의 Memory 구성-5 (Software 분석 )](https://ahyuo79.blogspot.com/2022/04/esp32-memory-5-software.html) | Memory 5: the software side |
    | [ESP32 Backtrace 와 addr2line](https://ahyuo79.blogspot.com/2021/05/esp32-backtrace-addr2line.html) | Backtrace after a crash |
    | [ESP32 WIFI 관련자료 정리](https://ahyuo79.blogspot.com/2022/02/esp32-wifi.html) | Wi-Fi of an ESP32, and its problems |

    All posts: [MCU-ESP32-MEM](https://ahyuo79.blogspot.com/search/label/MCU-ESP32-MEM) · [MCU-ESP32-WIFI](https://ahyuo79.blogspot.com/search/label/MCU-ESP32-WIFI)
