# Serial and GDB

<br/>

!!! abstract "Serial and GDB"
    Talk to a board over its **serial port** (pyserial), and flash, reset, and debug it with **OpenOCD** and **GDB**.
    The same tools work on real boards and on the [Virtual Board](virtual-board.md).

```mermaid
flowchart LR
    AGENT["AI Agent"] -->|write_uart <br/> read_uart_log| UART["Serial port"]
    AGENT -->|flash_firmware, reset_target <br/> read_register, run_gdb| GDB["OpenOCD <br/> with a debug probe"]
    UART -->|pyserial| BOARD["Board"]
    GDB -->|JTAG / SWD| BOARD

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT entry
    class UART,GDB result
    class BOARD focus
```

## Real Board Setup

<br/>

1. Install GDB and allow your account to open serial ports. Log in again afterwards.

    ```bash
    sudo apt install gdb-multiarch openocd
    sudo usermod -aG dialout "$USER"
    ```

2. Add the connections to `~/.config/lnxdev-mcp/devices.toml`. All of them are optional.

    ```toml
    [devices.board-a]
    description = "Example target board"
    serial = "/dev/ttyUSB0"
    baudrate = 115200
    openocd = "board-a.cfg"
    ```

3. For `openocd`, write the configuration of your probe and processor, see [OpenOCD](#openocd).

!!! note "Virtual boards need no settings"
    Their UART and GDB connections are built in.

## Which Adapter Is It

<br/>

`get_usb_adapters` lists the FTDI chips and other USB adapters of the server. It only reads what Linux already knows, so it **opens nothing** and does not disturb a running test.

| What it shows | Tells apart | Not enough when |
|---|---|---|
| **`id`**, for example `0403:6014` | Chips: FT232R, FT2232, FT4232H, FT232H | Two devices have the same chip: an Analog Discovery 2 and an FT232H adapter are both `0403:6014` |
| **`maker`**, `product` | A Digilent device from an FTDI adapter | Two adapters are of the same model |
| **`serial_number`** | Two adapters of the same model | It is missing or used twice, as with some cheap adapters; then `unique` is `false` |
| `ports` | The channels of one chip, in their order | - |

Copy the entry of `ports` to `serial` in `devices.toml`. If an adapter is not `unique`, a name in `/dev/serial/by-path/` stays the same as long as it is in the same USB socket.

!!! warning "Digilent devices also have an FTDI chip"
    Never use a device of the kind `digilent` as an FTDI adapter. It belongs to the [Equipment MCP](sub-mcp.md#equipment-mcp).

## Serial Port

<br/>

| Step | Behavior |
|---|---|
| `lock_device` | Opens the port and starts to log; fails if another program uses the port |
| `write_uart` | Sends the text as is, so end a command with `\n` or `\r` |
| `read_uart_log` | Returns the last 32 KiB; `wait_for` waits for a text such as a prompt |
| `unlock_device` | Closes the port and drops the log |

!!! example "Prompt"
    Lock board-a, send "version" over UART, and show the reply.

### Watch It Yourself

To see the output live in your own terminal, without an agent and without saving it, reserve the board and start the terminal of pyserial. Leave it with `Ctrl+]`.

```bash
lnxdev-main_mcp use board-a ~/.local/share/lnxdev-mcp/bin/python -m serial.tools.miniterm --rts 0 --dtr 0 /dev/ttyUSB1 115200
```

!!! note "Where UART output is saved"
    `read_uart_log` keeps it only in memory, until `unlock_device`. A pipeline saves it in `result/<job_id>/`, so do not run one on a board whose output must not be kept. Opening the port can reset boards such as the ESP32.

!!! info "Blog, in Korean: Serial port over USB"
    | Post | Topic |
    |---|---|
    | [Ubuntu에서 USB-Serial을 설정](https://ahyuo79.blogspot.com/2017/08/ubuntu-usb-serial.html) | USB serial adapters in Ubuntu, in a virtual machine |
    | [USB Driver의 기본구조 및 Linux 관련 Driver](https://ahyuo79.blogspot.com/2014/11/usb-driver.html) | USB drivers of Linux, such as CDC-ACM |

    All posts: [IF-USB-CDC](https://ahyuo79.blogspot.com/search/label/IF-USB-CDC) · [IF-USB-ACM](https://ahyuo79.blogspot.com/search/label/IF-USB-ACM)

## OpenOCD

<br/>

OpenOCD connects a debug probe, such as an ESP-Prog, J-Link, or ST-Link, with the JTAG or SWD pins of the board. The server **starts it for each job** and ends it afterwards, so you do not start anything yourself.

1. Save the configuration as `~/workspace/mcp/configs/board-a.cfg`, with the name of the board. OpenOCD has files for most probes and processors; this one is for an ST-Link and an STM32F4:

    ```tcl
    source [find interface/stlink.cfg]
    source [find target/stm32f4x.cfg]
    ```

2. Name it in `devices.toml` with `openocd = "board-a.cfg"`. If the probe is in a `pytest.test_equipments.<name>.toml`, add `equipments = ["ft2232"]`, so that both are locked together.

3. Lock the board, then try `read_register` with `pc`.

| Tool | What OpenOCD does |
|---|---|
| **`flash_firmware`**, `step flash` | Writes the ELF file, reads it back to check it, and starts it |
| `reset_target` | Resets the board and starts a new UART log |
| `read_register` | Pauses the processor for a moment, reads one register or address, and goes on |
| `get_crash_dump` | Explains a fault, only for a Cortex-M. A pipeline does this by itself after a failed test |
| `run_gdb` | GDB starts OpenOCD by itself; the firmware goes on when GDB leaves |

`Board-ESP32.cfg` for an ESP32 at an ESP-Prog is already there.

!!! warning "Name the USB ID of the probe"
    Some files of OpenOCD open several USB IDs. `interface/ftdi/esp_ftdi.cfg` also takes `0403:6014`, so without the ESP-Prog it would send JTAG signals to an **Analog Discovery 2**. So write the adapter into your own file with only `ftdi vid_pid 0x0403 0x6010`, as in `Board-ESP32.cfg`.

!!! tip "The JTAG scan chain fails"
    Check the power of the board first. The ESP-Prog opens without it, but every bit that it reads is 0.

!!! warning "Flash of an ESP32"
    OpenOCD 0.12 of Ubuntu can debug an ESP32, but it has no driver for its flash. The server uses the OpenOCD of Espressif for it, which `scripts/setup_esp_idf.sh` installs, see [ESP32 with ESP-IDF](esp32.md#tools).

!!! info "No open port"
    OpenOCD normally opens network ports that every account of the server can use. Here it opens none: commands go through a pipe.

!!! note "What was tested"
    With a **real ESP32** at an FT2232H: flash, reset, stop, read registers, a breakpoint with GDB, and `profile_firmware`; UART at 115200 also works. A board without power is reported as an error of the JTAG scan chain. Crash dumps and the flash of a **Cortex-M** were only tried with a program that plays OpenOCD, or a virtual board in its place.

!!! tip "A GDB server of your own"
    With `gdb = "localhost:3333"` instead of `openocd`, `run_gdb` uses a server that you have started. Flash and reset then need a command in a pipeline.

## GDB

<br/>

`run_gdb` attaches, runs a list of commands, removes its breakpoints, and lets the firmware continue.

!!! example "Prompt"
    On sim-1, stop hello.elf in the function print and show the backtrace and registers.

| Group | Allowed commands |
|---|---|
| Inspect | `backtrace`, `frame`, `up`, `down`, `info`, `list`, `disassemble`, `x`, `print`, `ptype`, `whatis` |
| Breakpoints | `break`, `tbreak`, `hbreak`, `watch`, `rwatch`, `awatch`, `delete` |
| Run | `continue`, `step`, `next`, `stepi`, `nexti`, `finish`, `until`, `advance` |

Other commands are refused, because GDB can also run programs and write files on the server.

!!! danger "GDB can change a device"
    The board stops while GDB is attached, and `print` can write to memory.
    On real hardware, agents must ask for approval first.

!!! success "Next"
    See where the time goes with [Profiler](../test-framework/profiler.md), or explain a fault with [Crash Analysis](crash-analysis.md).

!!! info "Blog, in Korean: OpenOCD and GDB"
    | Post | Topic |
    |---|---|
    | [FTDI기반의 OpenOCD 설정 (FT2232)](https://ahyuo79.blogspot.com/2020/02/openocd-ftdi-jtag.html) | OpenOCD with an FT2232 |
    | [ESP32 OpenOCD 와 GDB 사용](https://ahyuo79.blogspot.com/2021/04/esp32-openocd.html) | OpenOCD and GDB with an ESP32 |
    | [Raspberry-Pi3 관련프로젝트 및 OpenOCD 자료수집](https://ahyuo79.blogspot.com/2018/04/raspberry-pi3-test.html) | OpenOCD with a Raspberry Pi 3 |
    | [VS Code 설정 및 Debug](https://ahyuo79.blogspot.com/2020/06/vs-code-debug.html) | Debug in VS Code |

    All posts: [OpenOCD](https://ahyuo79.blogspot.com/search/label/OpenOCD) · [Debug-GDB](https://ahyuo79.blogspot.com/search/label/Debug-GDB) · [JTAG/SWD](https://ahyuo79.blogspot.com/search/label/JTAG%2FSWD)
