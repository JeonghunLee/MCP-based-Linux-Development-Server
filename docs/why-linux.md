# Why Linux

<br/>

!!! abstract "Why Linux"
    Many tools that find the cause of a failure exist only on Linux, or work there without a window and without extra drivers. This page shows what each system **cannot** do, so that you do not search for a mistake that is none.
    **WSL is enough to begin.** For USB recording and exact times, use a computer with only Linux.

```mermaid
flowchart LR
    WIN["WINDOWS <br/> tools with a window, <br/> closed kernel"] -->|better| WSL["WSL <br/> Linux tools, <br/> USB through Windows"]
    WSL -->|best| LIN["ONLY LINUX <br/> everything"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class WIN entry
    class WSL focus
    class LIN result
```

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **WSL** | Linux inside of Windows. It has a real Linux kernel, but a special one from Microsoft |
    | **Kernel** | The part of a system that controls the hardware |
    | **`usbipd`** | The program that gives a USB device from Windows to WSL, over a network connection inside the PC |

!!! question "Why is this important"
    If a tool is not possible on a system, no installation helps. Who does not know this loses hours, or blames the board.

## Comparison

<br/>

| What you need | Windows | WSL | Only Linux |
|---|---|---|---|
| Wrong use of memory: `memcheck`, `helgrind` | **No** | Yes | Yes |
| Calls of a program: `strace`, `ltrace` | **No** | Yes | Yes |
| Tests without a window, over SSH | Hard | Yes | Yes |
| FPGA and PCB tools in a test | Some | Yes | Yes |
| UART, JTAG, FTDI, Digilent | Yes | Yes, through `usbipd` | Yes |
| Full speed of USB | Yes | **No** | Yes |
| Record USB: `usbmon` | With an extra driver | **No** | Yes |
| Keeps its devices after a restart | Yes | **No** | Yes |

## Limits of Windows

<br/>

[AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/) runs its tests with real hardware on Windows. This server exists for what is hard or not possible there:

| Weak point of Windows | On this server | State |
|---|---|---|
| Each tool and driver is used in its own way | **One simple way with MCP**: the AI agent asks, the server does it on the board, and the result comes back as text | **Works** |
| **No `valgrind`**: wrong use of memory is found late | `memcheck` and `helgrind` around any step or test | **Works** |
| Many tools only have a window, which a test cannot use | `strace`, `ltrace`, `perf`, and `gdb` write text, which goes into the report | **Works** |
| **The kernel is closed** | `ftrace` shows what happens inside it | **Planned** |
| USB is recorded with USBPcap, an extra driver that can disturb others | `usbmon` belongs to the kernel | Implemented, not tried with a real device yet; not possible in WSL |
| Network packets need an extra driver | `tcpdump` starts and stops with the test | Implemented, not tried with a real board yet |
| Somebody is logged in and works on the same PC | A server without a screen: services, SSH, and locks for each device | **Works** |
| The tools for a Linux board run only on Linux | The same tools on the server and, with SSH, on the board | Implemented, not tried with a real board yet |

!!! danger "usbipd and USBPcap on the same PC"
    To record USB, Wireshark installs the driver USBPcap on Windows. `usbipd` reports that the two do not work together, and one PC has stopped with a **blue screen** twice. See [Equipment MCP](tools/sub-mcp.md#equipment-mcp).

    | When | Error of Windows | What was running |
    |---|---|---|
    | 2026-12-25 | `0x139`, damaged data in the kernel | Around a `usbipd detach` |
    | 2026-12-26 | `0x10D`, a driver used the Windows driver framework wrongly | A test through JTAG in WSL had just begun, and Windows read the flash of another board |

    Which driver it was is not proven. A blue screen ends every test, and unsaved work is lost. Do not use both programs on one PC, or use a computer with only Linux.

## Limits of WSL

<br/>

WSL is Linux, but Windows still owns the hardware. The same installation works on a computer with only Linux, without these limits.

!!! danger "USB cannot be recorded: `usbmon` is not possible"
    The kernel of WSL is built without it (`CONFIG_USB_MON is not set`). The checklist shows `not possible`.

!!! danger "No Wi-Fi: the wireless card stays with Windows"
    WSL sees only a virtual network card, so programs such as `iw` and `airmon-ng` find nothing, and Wi-Fi cannot be recorded. Use a separate device through USB, such as the [Wi-Fi sniffer](test-framework/test-equipment.md#wi-fi-sniffer).

!!! danger "USB is slower"
    Every transfer goes through `usbipd`. With an FT2232H, `CT-FTDI-008` reached about 300 KiB/s in WSL, and about 2000 KiB/s on Windows with another driver. Never compare the speed of different servers.

!!! danger "USB devices are gone after a restart"
    After a restart of the PC or of WSL, or when you unplug the cable, give the device to WSL again in PowerShell: `usbipd attach --wsl --busid <id>`. Until then, the tests do not find it. This looks like a broken cable.

!!! danger "Windows cannot use the device meanwhile"
    A device belongs to WSL **or** to Windows. Close programs such as WaveForms in Windows before you attach it.

!!! danger "Exact times are not reliable"
    WSL runs in a virtual machine, and USB takes a detour. Let an instrument such as a [logic analyzer](test-framework/test-equipment.md) measure the time, not the server.

!!! danger "The clock of WSL can be 3 % too slow"
    To correct its time, WSL lets its clock run slower or faster for a while, for example after a restart of the PC. On 2026-12-26, `CT-UART-003` measured 0.97 seconds for each exact second of the ESP32, and failed in 9 of 10 runs. The board was right.

    | Clock in Python | Value for one second |
    |---|---|
    | `time.monotonic()`, `time.perf_counter()` | 0.97: WSL corrects them |
    | **`time.clock_gettime(time.CLOCK_MONOTONIC_RAW)`** | **1.00**: nobody corrects it |

    The tests of the UART measure with the second one. Do the same in a test of your own that compares a time with the board.

!!! danger "`wsl --shutdown` stops everything"
    It also ends the Main MCP, running tests, and the connections to the boards. Look at `lnxdev-main_mcp status` first.

!!! danger "`perf` complains about the kernel"
    Ubuntu has no `perf` for the kernel of WSL: `perf not found for kernel ...-microsoft`. This server finds one that works by itself. If you type `perf` yourself, you see this message.

!!! danger "The server cannot imitate a USB device, and has no SPI of its own"
    The kernel of WSL is built without USB gadgets and without SPI (`CONFIG_USB_GADGET`, `CONFIG_SPI`). For SPI, use an adapter with an [FTDI chip](test-framework/test-equipment.md#ftdi).

!!! info "Blog, in Korean: WSL"
    | Post | Topic |
    |---|---|
    | [Window 11 WSL1/2 설치 및 활용](https://ahyuo79.blogspot.com/2022/09/window-11-wsl.html) | Install and use WSL 1 and 2 on Windows 11 |
    | [VS Code 와 Remote X11 연결](https://ahyuo79.blogspot.com/2020/06/remote-x11.html) | Show windows of WSL programs with an X server |
    | [VS Code Extension](https://ahyuo79.blogspot.com/2020/04/vs-code-extension.html) | VS Code with WSL and Remote Development |

    All posts: [Window-WSL](https://ahyuo79.blogspot.com/search/label/Window-WSL)

### Commands That Only WSL Needs

On a computer with only Linux, you plug in the cable and nothing else. In WSL, each of these commands is typed on **Windows**, in PowerShell.

!!! danger "WSL: every new USB device needs an administrator once"
    Windows gives no device to WSL by itself. Open PowerShell **as administrator**, find the number of the device, and share it:

    ```powershell
    usbipd list
    usbipd bind --busid <id>
    ```

    If USBPcap is installed, `usbipd` asks for `bind --force` instead. An AI agent or a script without these rights cannot do this step.

!!! danger "WSL: attach the device again after each restart"
    This needs no administrator. It is also needed after you unplug the cable, or use **another USB port**:

    ```powershell
    usbipd attach --wsl --busid <id>
    ```

!!! danger "WSL: the USB connection can break, even while flashing"
    `lsusb` no longer shows the board, but Windows still does. This happened three times on 2026-12-26 with the FT2232H, once in the middle of flashing: the board then sent nothing.

    | Step | What to do |
    |---|---|
    | 1 | `usbipd list` in Windows: the board is `Shared` instead of `Attached` |
    | 2 | `usbipd attach --wsl --busid <id>`, and check it with `lsusb` |
    | 3 | Flash again, if it broke while flashing. JTAG also works with damaged firmware |

    A Linux computer uses the USB port directly, without this connection.

!!! danger "WSL: a device can leave every few seconds"
    On 2026-12-26 the FT2232H disappeared again and again, also while **no test used it**. The tests failed with `No such file or directory: /dev/serial/by-id/...`, although the board and the test were fine.

    | Where to look | What it showed |
    |---|---|
    | Event Viewer of Windows, `Application` | `usbipd`: `released device`, a few seconds after `claimed device` |
    | `dmesg` in WSL | `vhci_hcd: connection closed`, then `USB disconnect` |

    `usbipd attach --auto-attach` only attaches the device again, and it is gone in the middle of the next test. Stop the tests that need the device, unplug its cable and plug it in again: this helped. The cause is not known. The errors of `VBoxUSBMon` in the log `System` also appear when a device is attached and works. Results from this time say nothing about the board.

!!! danger "WSL: a board with two USB ports is two devices"
    Each port has its own number, and needs both commands. An ESP32-S3 can also get a new USB ID after new firmware, and then counts as a new device.

!!! danger "WSL: save your work before `usbipd detach`"
    With USBPcap on the same PC, a **blue screen** has happened around this command. Restart WSL or unplug the cable only when no test is running.

!!! danger "WSL: `wsl --shutdown` is needed after a change of `.wslconfig`"
    For example for the network of the [local LLM](tools/local-llm.md). It stops every test and server in WSL.

## Problems of Single Programs

<br/>

These are the same on every Linux:

!!! danger "KiCad of Ubuntu 24.04 is too old"
    It is version 7, which cannot check the rules without a window. [Install Tools](install-tools.md) uses the repository of KiCad.

!!! danger "Gerbv reports success for a broken file"
    It ends with 0 even if a file is missing. The [tests](test-framework/test-tools.md#gerbv) read its messages instead.

!!! danger "WaveForms does not install on a server without a desktop"
    Two folders for a menu are missing. `Setup: Install Missing Tools` creates them first; see [Download the Digilent packages](tools/sub-mcp.md#download-the-digilent-packages).

!!! danger "Some permissions end with a restart"
    Those for `perf` and `usbmon` are gone after a restart. The [checklist](install-tools.md#permissions) then shows `NO PERMISSION`.

!!! success "Next"
    [Install and Connect](mcp-server.md) the server, then [install the tools](install-tools.md).
