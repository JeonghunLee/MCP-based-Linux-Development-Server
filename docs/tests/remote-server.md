# Remote Server

<br/>

!!! abstract "Remote Server"
    The Linux server that ran the tests: its operating system, the installed programs, and the interfaces and equipment that are connected to it.
    Go Back to the [Test Results](index.md) · [Test Interface](../test-framework/test-interface.md) · [Test Equipment](../test-framework/test-equipment.md)

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Remote Server** | The Linux computer with the boards. You and the AI agents work on it from another PC |
    | **Interface** | The connection to the Target Board: UART, JTAG, USB, or network |
    | **Equipment** | An instrument that measures or controls the board, such as an oscilloscope |
    | **WSL** | Linux inside Windows. USB devices have to be attached to it first |
    | `mock`, `hil` | Without, or with real hardware |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **A result belongs to its server** | A test can fail only because a program is missing or has another version |
    | **You see what can be tested** | Without an SDK, an instrument is connected but cannot measure |
    | Another server can be set up in the same way | Compare the versions first |

## Servers

<br/>

| Server | Runs on | Target Board | Equipment | State |
|---|---|---|---|---|
| **[Server-JH](#server-jh)** | Ubuntu 24.04 in WSL | ESP32, virtual Cortex-M3 | FT2232H, Analog Discovery 2 | Active |

!!! note "Earlier name"
    Results before 2026-12-26 09:18 show this server as `server-a`.

## Server-JH

<br/>

As of **2026-12-26**.

### Operating System

| Item | Value |
|---|---|
| **OS** | Ubuntu 24.04.3 LTS, 64 bit (x86_64) |
| Kernel | 6.6.87.2-microsoft-standard-WSL2 |
| Runs in | WSL 2 on a Windows PC, with `systemd` |
| Processor | Intel Core i7-9750H, 12 threads |
| Memory | 15 GiB for Linux |
| Disk | 1007 GB, 939 GB free |

### MCP Server

| Item | Value | State |
|---|---|---|
| **Main MCP** | Service `lnxdev-main_mcp`, starts by itself | **Running** |
| Installed source | Commit `506ebdc` | Installed |
| GitHub issues | `lnxdev-mcp-issues`, every 10 minutes | **On**, also with `hil` |
| GitHub MCP | 2.4.2 | Installed |
| Local LLM | Ollama 0.40.26 with `qwen3.5:4b` | Installed |
| Python packages | `mcp` 2.4.1, `pytest` 9.2.0, `pyserial` 3.5, `pyusb` 1.3.1 | Installed |

### Installed Programs

| Used for | Program | Version | State |
|---|---|---|---|
| **Build** | `gcc` | 13.3.0 | Installed |
| | `make` | 4.3 | Installed |
| | `cmake` | 3.28.3 | Installed |
| | `arm-none-eabi-as` | 2.42 | Installed |
| | `arm-none-eabi-gcc` | - | Not installed |
| | ESP-IDF | - | [Planned](../tools/esp32.md) |
| **Virtual board** | `qemu-system-arm` | 8.2.2 | Installed |
| **Debug** | `gdb`, `gdb-multiarch` | 15.1 | Installed |
| | `openocd` | 0.12.0 | Installed in `mcp/tools`; cannot write the flash of an ESP32 |
| **Profile** | `valgrind` | 3.22.0 | Installed |
| | `strace` | 6.8 | Installed |
| | `perf` | - | **Does not work:** none for the WSL kernel |
| | `ltrace`, `trace-cmd` | - | Not installed |
| **Network** | `ssh` | OpenSSH 9.6p1 | Installed |
| | `ethtool` | 6.7 | Installed |
| | `tcpdump`, `tshark`, `iperf3` | - | Not installed |
| **Signals** | `sigrok-cli`, `gtkwave` | - | Not installed |
| | WaveForms SDK | - | Not installed |
| **Base** | `python3` | 3.12.3 | Installed |
| | `git` | 2.43.0 | Installed |

### Installed Interfaces

| Interface | Connected through | To | Settings | `hil` test |
|---|---|---|---|---|
| **JTAG** | FT2232H, channel A | ESP32 | 1000 kHz | **Yes:** `CT-JTAG-001` reads the chip number |
| UART | FT2232H, channel B | ESP32 | 115200 baud | Not used on this board |
| USB | USB of the server | FT2232H, Analog Discovery 2 | - | Only for the instruments; no board has a USB test |
| Network | Ethernet of WSL | - | - | No board is connected |
| Virtual UART and GDB | QEMU | `sim-1`, a Cortex-M3 board | - | No hardware needed |

### Installed Equipment

| Equipment | Name | USB ID | Can do | State |
|---|---|---|---|---|
| **FT2232H** on an ESP-Prog | `ft2232` | `0403:6010` | SPI, I2C, JTAG, GPIO, UART | **Ready.** Tests that drive pins are off, because the ESP32 is connected |
| Analog Discovery 2 | `digilent` | `0403:6014` | Oscilloscope, logic analyzer, generators, supplies | Connected, but **cannot measure:** the WaveForms SDK is not installed |
| Power supply | - | - | Voltage and current of the board | Not connected |
| Saleae | - | - | Logic analyzer | Not connected |
| Thermal camera | - | - | Temperatures | Not connected |

!!! warning "After a restart of the PC"
    WSL loses its USB devices. Attach both again on Windows, otherwise every `hil` test fails:

    ```powershell
    usbipd list
    usbipd attach --wsl --busid <id>
    ```

## Check It Yourself

<br/>

This page is written by hand. These commands show the state of now.

| Shows | Command on the server |
|---|---|
| **State of all Sub MCPs and instruments** | `lnxdev-main_mcp status` |
| Connected adapters and boards | `lnxdev-config` |
| USB devices | `lsusb` |
| System | `lsb_release -d; uname -r` |

!!! danger "This page is public"
    Never add host names, IP addresses, account names, or serial numbers.
