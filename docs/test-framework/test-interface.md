# Test Interface

<br/>

!!! abstract "Test Interface"
    The connection to the **target board**: a test sends data through it and reads the answer.
    The same test works with an imitated board (`mock`) and a real one (`hil`). [Fixtures](fixtures.md) connect it.

```mermaid
flowchart LR
    TEST["Test case"] --> FIX["Fixture"]
    FIX --> IF["TEST INTERFACE <br/> USB-UART, USB, <br/> network, USB-JTAG"]
    IF <-->|write, read| DUT["TARGET BOARD <br/> mock or real"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class TEST,FIX entry
    class IF focus
    class DUT target
```

## Common Contract

<br/>

Every interface has the same methods, from `TestInterface` in `test_interfaces/base.py`. So a test does not know which one it uses.

| Method | Does |
|---|---|
| `connect()`, `disconnect()` | Open and close the connection. The fixture calls them |
| **`write(data)`** | Send bytes, and return how many |
| **`read(size=-1)`** | Return the received bytes |
| `execute(command)` | Send a text and read the answer |

## Available Interfaces

<br/>

| Interface | `mock` | `hil` with a real board |
|---|---|---|
| **USB-UART** | Answers with the same data, and has a bit timing | **Echo, ticks, and start** of a board, through an [FT2232H](../pytest_framework.md#usb-uart-of-the-target-board) |
| USB | Bulk transfers with packet sizes | Not yet: needs a board with USB |
| Network | Packets with address, port, and delay | Ready, but **not tried**: needs a board with Linux and SSH |
| **USB-JTAG** | Connection, transferred data, and chip number | **Chip number, processor, and RAM**, with an [FT2232H](../pytest_framework.md#usb-jtag-of-the-target-board) |

!!! info "A real target board today"
    Use the steps of a [pipeline](../tools/pipeline.md) for it: `--expect` and `--send` for the UART, `--ssh` for the network, and `--gdb` for JTAG. Look at a board yourself with [Serial and GDB](../tools/serial-and-gdb.md).

## Tests

<br/>

<!-- tests:OTHER -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-BRIDGE-001` | Forward USB data to UART and measure both links | `FIXTURE-007` | **Yes** | Not yet |
| `CT-ESP32-001` | Measure the free memory of the ESP32, and whether a test uses it up | `FIXTURE-020` | **Yes** | **Yes** |
| `CT-ESP32-002` | The radio of the ESP32 receives Wi-Fi networks, without joining one or showing its name | `FIXTURE-020` | **Yes** | **Yes** |
| `CT-ESP32-003` | Crash the firmware on purpose: the report names the function, and the board starts again | `FIXTURE-020` | **Yes** | Drives the reset line, and crashes the firmware |
| `CT-ESP32-004` | Let the firmware hang on purpose: the watchdog finds the function and restarts the board | `FIXTURE-020` | **Yes** | Drives the reset line, and stops the firmware |
| `CT-ESP32-005` | FreeRTOS measures the time of each task: the task work needs a quarter of one processor | `FIXTURE-020` | **Yes** | **Yes** |
| `CT-ESP32-006` | Send a command letter by letter with pauses, as from a computer that is very busy: the ESP32 must still run it | `FIXTURE-020` | **Yes** | **Yes** |
| `CT-GATEWAY-001` | Forward USB data to the network and check every packet | `FIXTURE-008` | **Yes** | Not yet |
| `CT-JTAG-001` | Read the chip number of the target board 10 times through JTAG | - | **Yes** | Drives TCK, TDI, and TMS of the JTAG channel |
| `CT-JTAG-002` | Stop the processor of the target board and let it continue, 5 times | - | **Yes** | Drives the JTAG channel, and stops the processor |
| `CT-JTAG-003` | Restart the target board and stop it at its first instruction, 5 times | - | **Yes** | Drives the JTAG channel, and restarts the board |
| `CT-JTAG-004` | Write patterns to free RAM of the target board and read them back | - | **Yes** | Drives the JTAG channel, and writes free RAM |
| `CT-NETWORK-001` | Send a network packet and read it back | - | **Yes** | Not yet |
| `CT-NETWORK-002` | Connect 5 times to the SSH port of the target board, and record the packets and the CPU time | `FIXTURE-014` | **Yes** | **Yes** |
| `CT-PROFILE-001` | Measure through JTAG where the firmware spends its time: a quarter in the function busy | `FIXTURE-018` | **Yes** | Drives the JTAG channel, and stops the processor for moments |
| `CT-PROFILE-002` | Find with perf the functions of the test that need the most CPU time | `FIXTURE-019` | **Yes** | **Yes** |
| `CT-PROFILE-003` | Measure with massif the memory of a C program that talks to the UART: one megabyte more is found | `FIXTURE-021` | **Yes** | **Yes** |
| `CT-PROFILE-004` | Measure the time and the memory of a C program that talks to the UART | `FIXTURE-021` | **Yes** | **Yes** |
| `CT-PROFILE-007` | Measure with iperf3 how fast TCP is inside the server | - | **Yes** | Not yet |
| `CT-PROFILE-008` | Measure with iperf3 how many packets of UDP are lost at 50 Mbit/s inside the server | - | **Yes** | Not yet |
| `CT-PROFILE-009` | Show with systemd-analyze which services were slow when the server started | - | **Yes** | Not yet |
| `CT-SOFTCORE-001` | Program the FPGA soft core and measure its UART console | `FIXTURE-009` | **Yes** | Not yet |
| `CT-SYSTEM-001` | Check every interface and instrument in one system test | `FIXTURE-010` | **Yes** | Not yet |
| `CT-TOOL-001` | Count with strace what the test asks the kernel for while it talks to the UART | `FIXTURE-019` | **Yes** | **Yes** |
| `CT-TOOL-002` | Measure with vmstat how busy the server is while the test talks to the UART | `FIXTURE-019` | **Yes** | **Yes** |
| `CT-TOOL-003` | A C program talks to the UART under memcheck: no memory error, and a leak made on purpose is found | `FIXTURE-021` | **Yes** | **Yes** |
| `CT-TOOL-004` | A C program with two threads talks to the UART under helgrind: a race made on purpose is found | `FIXTURE-021` | **Yes** | **Yes** |
| `CT-TOOL-005` | A C program crashes on purpose after it has used the UART, and gdb names the function | `FIXTURE-021` | **Yes** | **Yes** |
| `CT-TOOL-006` | Count with ltrace the library functions that a C program calls while it talks to the UART | `FIXTURE-021` | **Yes** | **Yes** |
| `CT-UART-001` | Data and bit timing of a UART | `FIXTURE-001` | **Yes** | Not yet |
| `CT-UART-002` | Send patterns to the target board through its UART and get the same back | - | **Yes** | **Yes** |
| `CT-UART-003` | The target board sends its tick once a second, and none is missing | - | **Yes** | **Yes** |
| `CT-UART-004` | Restart the target board through JTAG and wait for its first text on the UART, 3 times | `FIXTURE-018` | **Yes** | Drives the JTAG channel, and restarts the board |
| `CT-UART-005` | Send text through the UART, and check its bits and their time with the logic analyzer of a Digilent | `FIXTURE-031` | **Yes** | Not yet |
| `CT-USB-001` | Send USB data and read it back | `FIXTURE-002` | **Yes** | Not yet |

<!-- /tests:OTHER -->
