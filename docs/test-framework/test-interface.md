# Test Interface

<br/>

!!! abstract "Test Interface"
    The connection to the **target board**: a test sends data through it and reads the answer.
    The same test works with an imitated board (`mock`) and a real one (`hil`). [Fixtures](fixtures.md) connect it.

```mermaid
flowchart LR
    TEST["Test case"] --> FIX["Fixture"]
    FIX --> IF["TEST INTERFACE <br/> UART, USB, <br/> network, JTAG"]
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
| UART | Answers with the same data, and has a bit timing | Not yet as a fixture |
| USB | Bulk transfers with packet sizes | Not yet as a fixture |
| Network | Packets with address, port, and delay | Not yet as a fixture |
| **JTAG** | Connection, transferred data, and chip number | **Chip number**, with an [FT2232H](../pytest_framework.md#jtag-of-the-target-board) |

!!! info "A real target board today"
    Use the steps of a [pipeline](../tools/pipeline.md) for it: `--expect` and `--send` for the UART, `--ssh` for the network, and `--gdb` for JTAG. Look at a board yourself with [Serial and GDB](../tools/serial-and-gdb.md).

## Tests

<br/>

<!-- tests:OTHER -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-BRIDGE-001` | Forward USB data to UART and measure both links | `FIXTURE-007` | **Yes** | Not yet |
| `CT-FPGA-001` | Program the FPGA and check the JTAG data path | `FIXTURE-004` | **Yes** | Not yet |
| `CT-GATEWAY-001` | Forward USB data to the network and check every packet | `FIXTURE-008` | **Yes** | Not yet |
| `CT-JTAG-001` | Read the chip number of the target board 10 times through JTAG | `FIXTURE-015` | **Yes** | Drives TCK, TDI, and TMS of the JTAG channel |
| `CT-JTAG-002` | Stop the processor of the target board and let it continue, 5 times | `FIXTURE-016` | **Yes** | Drives the JTAG channel, and stops the processor |
| `CT-JTAG-003` | Restart the target board and stop it at its first instruction, 5 times | `FIXTURE-016` | **Yes** | Drives the JTAG channel, and restarts the board |
| `CT-JTAG-004` | Write patterns to free RAM of the target board and read them back | `FIXTURE-016` | **Yes** | Drives the JTAG channel, and writes free RAM |
| `CT-NETWORK-001` | Send a network packet and read it back | `FIXTURE-003` | **Yes** | Not yet |
| `CT-SOFTCORE-001` | Program the FPGA soft core and measure its UART console | `FIXTURE-009` | **Yes** | Not yet |
| `CT-SYSTEM-001` | Check every interface and instrument in one system test | `FIXTURE-010` | **Yes** | Not yet |
| `CT-UART-001` | Data and bit timing of a UART | `FIXTURE-001` | **Yes** | Not yet |
| `CT-USB-001` | Send USB data and read it back | `FIXTURE-002` | **Yes** | Not yet |

<!-- /tests:OTHER -->
