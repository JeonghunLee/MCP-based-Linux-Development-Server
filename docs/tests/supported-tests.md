# Supported Tests

<br/>

!!! abstract "Supported Tests"
    All tests of the boards. A command, an AI agent, or a GitHub issue runs them by their **Test ID**, without hardware (`mock`) or with it (`hil`).
    [Repeat tests with GitHub issues](../tools/repeat-tests.md) · [Test Results](index.md)

## Run a Test

<br/>

A board test is a single job of the [Target Board MCP](../tools/sub-mcp.md#target-board-mcp). It builds and flashes nothing, so it can repeat a test often:

```bash
linux-dev-board-test list                                              # all tests and your own groups
linux-dev-board-test run CT-UART-001 --repeat 10                       # one test, 10 times, mock
linux-dev-board-test run "CT-FTDI-*"                                   # one group
linux-dev-board-test run smoke                                         # your own group in mcp/pytest/tests.toml
linux-dev-board-test run CT-FTDI-001 --fixture-mode hil --approved --repeat 100
```

An AI agent does the same with `run_test` and reads the result with `get_test_result`.

### Test or Pipeline

| | Board test | [Pipeline](../tools/pipeline.md) |
|---|---|---|
| **What** | One test or a group | At least two steps in order, such as build, flash, and test |
| Repeat | `--repeat` | `--repeat`, as an option |
| Belongs to | Target Board MCP | Pipeline Runner |
| Status of the Sub MCP | `busy` | `pipeline` |

### Mock and HIL

With `hil`, the tests first run once in `mock`, so a test that is broken itself never reaches the hardware.

| Mode | Hardware | Approval |
|---|---|---|
| **`mock`** | None: the program imitates the instrument | Not needed |
| **`hil`** | The real instrument. The run locks it, so nobody else can use it meanwhile | Ask the user, then `--approved` |

```mermaid
flowchart LR
    ID["Test ID <br/> CT-FTDI-001"] --> CASE["Test case"]
    CASE --> FIX["Fixture <br/> FIXTURE-012"]
    FIX -->|mock| MOCK["Imitated <br/> FT2232H"]
    FIX -->|hil| HIL["Real FT2232H <br/> locked"]
    MOCK --> RES["Result <br/> JSON and SVG"]
    HIL --> RES

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class ID,CASE entry
    class MOCK,HIL,RES result
    class FIX focus
```

## Protect the Hardware

<br/>

Some tests drive pins or supplies. That can damage a board that is connected.

| In the tables below | In `hil` mode |
|---|---|
| **Yes** | Runs at any time; every pin stays an input |
| Drives ... | Only with `allow_outputs = true` in `pytest.test_equipments.<name>.toml`. A group leaves it out otherwise |
| Needs wires | Only alone, not in a group, because the wires have to be connected first |

A test that is left out is listed in the report as `NOT RUN`, with the reason. Pins in `input_only_pins` are never driven, whatever the test asks for.

!!! warning "Before `allow_outputs = true`"
    Disconnect the board, or check that nothing else drives the pins. Set it to `false` again after the test.

## Look at the Waveforms

<br/>

Tests with an oscilloscope or a logic analyzer save two files for each waveform in `run-001/test/`:

| File | Shows | Open it with |
|---|---|---|
| `CT-DIGILENT-004-1.svg` | The important part, also in the published result | A browser |
| **`CT-DIGILENT-004-1.vcd`** | All samples, to zoom and to measure times | **GTKWave** |

```bash
sudo apt install gtkwave
gtkwave ~/workspace/result/<job_id>/run-001/test/CT-DIGILENT-004-1.vcd
```

Double-click a signal to show it. For voltages, select `Data Format`, then `Analog` and `Step` in its context menu.

## All Tests

<br/>

<!-- tests -->

### CT-FTDI-*

FT2232H adapter, such as an ESP-Prog: the chip, SPI, I2C, JTAG, GPIO, and UART.

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-FTDI-001` | Check both FT2232H channels with the loopback inside the chip | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-002` | Check that the MPSSE engine of both channels answers invalid commands | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-003` | Loop back transfers around the USB packet limits | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-004` | Loop back fixed and random bit patterns | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-005` | Loop back 1 to 8 single bits | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-006` | Measure the MPSSE shift clock from the transfer time | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-007` | Loop back data from 10 kHz to the 30 MHz maximum clock | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-008` | Measure the loopback throughput at the maximum clock | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-009` | Measure the round trip time of one byte | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-010` | Use channels A and B at the same time with different data | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-011` | Open and close each channel 10 times | `FIXTURE-012` | **Yes** | **Yes** |
| `CT-FTDI-012` | Drive the free GPIO pins of both channels and read them back | `FIXTURE-012` | **Yes** | Drives All pins of both channels, except those in input_only_pins |
| `CT-FTDI-013` | Transfer SPI data at four clocks with the loopback inside the chip | `FIXTURE-012` | **Yes** | Drives ADBUS0, 1, and 3, and BDBUS0, 1, and 3 |
| `CT-FTDI-014` | Check the I2C lines and scan the bus for devices | `FIXTURE-012` | **Yes** | Drives ADBUS0 and ADBUS1 |
| `CT-FTDI-015` | Shift JTAG data through the TAP states with the loopback inside the chip | `FIXTURE-012` | **Yes** | Drives ADBUS0, 1, and 3, and BDBUS0, 1, and 3 |
| `CT-FTDI-016` | Send UART data from TXD to RXD at five baud rates | `FIXTURE-012` | **Yes** | Needs wires: BDBUS0 (TXD) to BDBUS1 (RXD) |

### CT-DIGILENT-*

Analog Discovery 2: oscilloscope, logic analyzer, generators, and supplies.

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-DIGILENT-001` | Read the USB supply and temperature of the Digilent device | `FIXTURE-011` | **Yes** | **Yes** |
| `CT-DIGILENT-002` | Capture both oscilloscope channels with open inputs | `FIXTURE-011` | **Yes** | **Yes** |
| `CT-DIGILENT-003` | Capture the 16 digital inputs with the logic analyzer | `FIXTURE-011` | **Yes** | **Yes** |
| `CT-DIGILENT-004` | Drive DIO 0 with the pattern generator and read it with the logic analyzer | `FIXTURE-011` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-005` | Generate a sine wave on W1 and measure it on oscilloscope channel 1 | `FIXTURE-011` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-006` | Set the V+ supply and measure it on oscilloscope channel 2 | `FIXTURE-011` | **Yes** | Needs wires: V+ to 2+, GND to 2- |
| `CT-DIGILENT-007` | Measure DC, AC RMS, and true RMS of a known signal with the voltmeter | `FIXTURE-011` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-008` | Check the level and distortion of a sine wave with the spectrum analyzer | `FIXTURE-011` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-009` | Start the oscilloscope capture on a rising edge at 0.5 V | `FIXTURE-011` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-010` | Send UART data from DIO 1 and receive it on DIO 2 | `FIXTURE-011` | **Yes** | Needs wires: DIO 1 to DIO 2 |
| `CT-DIGILENT-011` | Measure a 1 kOhm resistor with the impedance analyzer | `FIXTURE-011` | **Yes** | Needs wires: 1 kOhm resistors on W1, 1+, and 2+ |
| `CT-DIGILENT-012` | Drive an 8-pin pattern on DIO 8 to 15 and check every pin | `FIXTURE-011` | **Yes** | Drives DIO 8 to 15 |
| `CT-DIGILENT-013` | Generate sine, square, and triangle waves on W1 and check their RMS values | `FIXTURE-011` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-014` | Generate two sine waves with a 90 degree phase and measure both channels | `FIXTURE-011` | **Yes** | Needs wires: W1 to 1+, W2 to 2+, GND to 1- and 2- |
| `CT-DIGILENT-015` | Sweep W1 from 100 Hz to 100 kHz and check a flat response with the network analyzer | `FIXTURE-011` | **Yes** | Needs wires: W1 to 1+ and 2+, GND to 1- and 2- |
| `CT-DIGILENT-016` | Send SPI data at 1 MHz and read it back on MISO | `FIXTURE-011` | **Yes** | Needs wires: DIO 1 to DIO 2 |
| `CT-DIGILENT-017` | Check that the I2C bus is idle and scan it for devices | `FIXTURE-011` | **Yes** | Needs wires: DIO 5 and 6 with pull-up resistors |
| `CT-DIGILENT-018` | Set the V- supply to -3.3 V and measure it on oscilloscope channel 2 | `FIXTURE-011` | **Yes** | Needs wires: V- to 2+, GND to 2- |
| `CT-DIGILENT-019` | Read the channels and buffer sizes of the Digilent device | `FIXTURE-011` | **Yes** | **Yes** |
| `CT-DIGILENT-020` | Drive each digital pin and read the level of all pins back | `FIXTURE-011` | **Yes** | Drives DIO 0 to 15 |
| `CT-DIGILENT-021` | Generate four duty cycles and measure them on the same pins | `FIXTURE-011` | **Yes** | Drives DIO 0 to 3 |
| `CT-DIGILENT-022` | Generate two signals with a 90 degree phase and measure the shift | `FIXTURE-011` | **Yes** | Drives DIO 0 and 1 |
| `CT-DIGILENT-023` | Generate 1 MHz and sample it at 100 MHz | `FIXTURE-011` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-024` | Generate 100 Hz and sample it at 50 kHz | `FIXTURE-011` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-025` | Measure one 100 kHz pattern at four logic sample rates | `FIXTURE-011` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-026` | Trigger the logic analyzer on a rising edge of DIO 0 | `FIXTURE-011` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-027` | Capture both open oscilloscope channels at four sample rates | `FIXTURE-011` | **Yes** | **Yes** |
| `CT-DIGILENT-028` | Compare the resolution of the 5 V and 50 V oscilloscope ranges | `FIXTURE-011` | **Yes** | **Yes** |

### CT-BENCH-*

Bench of a board: power supply, start time, digital and analog signals with a Saleae, and multimeters.

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-BENCH-001` | Voltage and current of the board after power on, and none after power off | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-002` | Edges and frequency of the digital signals of the board | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-003` | Time from power on to the first edge, in five starts | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-004` | Lowest and highest voltage of the analog signals | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-005` | Values of other instruments, such as a multimeter | `FIXTURE-005` | **Yes** | Drives the power supply of the board |

### CT-THERMAL-*

Thermal camera on the target board: parts, hot spots, rise, and final temperature.

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-THERMAL-001` | Take a thermal image of the board and check its range | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-002` | Check the temperature of each part of the board under load | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-003` | Find the places that are much warmer than the board | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-004` | Compare the board before and under load, and find what warms up | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-005` | Predict the final temperature of the processor from its warm-up | `FIXTURE-013` | **Yes** | Not yet |

### Interfaces and fixtures

Combinations of interfaces and instruments.

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-BRIDGE-001` | Forward USB data to UART and measure both links | `FIXTURE-007` | **Yes** | Not yet |
| `CT-FPGA-001` | Program the FPGA and check the JTAG data path | `FIXTURE-004` | **Yes** | Not yet |
| `CT-GATEWAY-001` | Forward USB data to the network and check every packet | `FIXTURE-008` | **Yes** | Not yet |
| `CT-NETWORK-001` | Send a network packet and read it back | `FIXTURE-003` | **Yes** | Not yet |
| `CT-SOFTCORE-001` | Program the FPGA soft core and measure its UART console | `FIXTURE-009` | **Yes** | Not yet |
| `CT-SYSTEM-001` | Check every interface and instrument in one system test | `FIXTURE-010` | **Yes** | Not yet |
| `CT-UART-001` | Data and bit timing of a UART | `FIXTURE-001` | **Yes** | Not yet |
| `CT-USB-001` | Send USB data and read it back | `FIXTURE-002` | **Yes** | Not yet |

<!-- /tests -->

!!! tip "Add a test"
    Put it into `mcp/pytest/test_cases/`, then run `python scripts/list_tests.py`. It updates this page and the form **Test Request**; a test checks that nothing is missing.
