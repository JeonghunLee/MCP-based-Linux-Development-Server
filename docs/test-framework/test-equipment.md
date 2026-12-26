# Test Equipment

<br/>

!!! abstract "Test Equipment"
    Instruments that **measure** the target board or **control** it, such as its power.
    They are registered in `~/workspace/mcp/configs/pytest.test_equipments.<name>.toml`. A run with `hil` locks them itself.

```mermaid
flowchart LR
    IF["Test Interface <br/> sends data"] --> DUT["TARGET BOARD"]
    PS["Power supply"] -->|controls| DUT
    DUT --> EQ["TEST EQUIPMENT <br/> Saleae, Digilent, <br/> thermal camera"]
    EQ --> RES["Values and <br/> pictures"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class IF,PS entry
    class DUT target
    class EQ focus
    class RES result
```

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Oscilloscope** | Shows a voltage over time |
    | **Logic analyzer** | Shows only high or low, but of many pins at the same time |
    | **Pattern generator**, **waveform generator** | Make a digital or an analog signal |
    | **Loopback** | The data goes back to its sender. Inside the chip, no pin and no wire takes part |
    | **MPSSE** | The part of an FTDI chip that speaks SPI, I2C, and JTAG |
    | **DIO 0**, **W1**, **1+**, **V+** | Pins of the Analog Discovery 2: digital pin, generator, input of the oscilloscope, supply |
    | **ADBUS0**, **BDBUS0** | First pin of channel A and of channel B of the FT2232H |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **An instrument can be wrong as well** | Test it first. Then a failed test of the board is a problem of the board |
    | **An output can destroy something** | Two outputs on one wire work against each other |
    | **A picture shows more than `failed`** | A missing edge and a slow edge have different causes |

## Available Equipment

<br/>

| Equipment | Measures or controls | Tests | `mock` | `hil` |
|---|---|---|---|---|
| **[FT2232H](#ft2232h)** | SPI, I2C, JTAG, GPIO, and UART with one adapter | `CT-FTDI-*` | **Yes** | **Yes** |
| **[Digilent](#digilent)** | Oscilloscope, logic analyzer, generators, supplies | `CT-DIGILENT-*` | **Yes** | **Yes**, needs the WaveForms SDK |
| **[Bench](#bench)**: power supply, Saleae, multimeter | Power, start time, and signals of a board | `CT-BENCH-*` | **Yes** | **Yes**, not tried with real instruments yet |
| [Thermal Camera](#thermal-camera) | Temperatures of the board | `CT-THERMAL-*` | **Yes** | Not yet; images from a file with `lnxdev-thermal` |
| FPGA | Loading an image | `CT-FPGA-001` | **Yes** | Not yet |
| [FPGA simulation](#fpga-simulation) | Waveforms of the FPGA logic, without a board | - | **Planned** | - |
| [FPGA data link](#fpga-data-link) | Fast data between the server and an FPGA or CPLD | - | - | **Planned** |
| [Wireshark](test-tools.md#packet-analysis) | What is in the packets of the network and USB; one of the Test Tools | - | **Planned** | **Planned** |


## Use It

<br/>

Before a test with real hardware, and after it.

### Protect the Hardware

Some tests drive pins or supplies. That can damage a board that is connected.

| In the tables of the tests | In `hil` mode |
|---|---|
| **Yes** | Runs at any time; every pin stays an input |
| Drives ... | Only with `allow_outputs = true` in `pytest.test_equipments.<name>.toml`. A group leaves it out otherwise |
| Needs wires | Only alone, not in a group, because the wires have to be connected first |

A test that is left out is listed in the report as `NOT RUN`, with the reason. Pins in `input_only_pins` are never driven, whatever the test asks for.

!!! warning "Before `allow_outputs = true`"
    Disconnect the board, or check that nothing else drives the pins. Set it to `false` again after the test.

### Look at the Waveforms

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

!!! example "Screen: a waveform"
    The picture of `CT-DIGILENT-004` with `mock`: the signal is **simulated**, but a real device gives the same kind of picture.

    ![Square wave of 10 kHz on DIO 0, with equally long high and low parts](../imgs/digilent_pattern.svg)

    | On the screen | Meaning |
    |---|---|
    | **Name** at the signal | The pin that was measured |
    | **High and low parts** | Equally long, so the duty is 50% |
    | **Time axis** | One period takes 0.1 ms at 10 kHz |

    If the periods are different, look at the clock of the sender. If the line stays high or low, look at the wire first.

## Tests

<br/>

All tests of each instrument.

### FT2232H

An adapter with two channels, for example on an ESP-Prog. Most tests use the loopback **inside the chip**, so they also run while a board is connected.

| Function | Tests | What it proves |
|---|---|---|
| Loopback, sizes, patterns, single bits | `CT-FTDI-001`, `003`, `004`, `005` | USB and the chip lose no data |
| Answer of the MPSSE, opening again | `CT-FTDI-002`, `011` | The adapter can be used many times |
| Clock from 10 kHz to 30 MHz | `CT-FTDI-006`, `007` | The speed of a connection is right |
| Throughput and round trip | `CT-FTDI-008`, `009` | How long a test needs at least |
| Both channels at once | `CT-FTDI-010` | JTAG and UART do not disturb each other |
| GPIO, SPI, I2C, JTAG, UART | `CT-FTDI-012` to `016` | The buses. These tests drive pins |

!!! success "Measured on Server-JH, 2026-12-26"
    | Test | Result |
    |---|---|
    | `CT-FTDI-008` | Channel A 293 KiB/s, channel B 326 KiB/s |
    | `CT-FTDI-009` | One byte there and back: usually 1.0 ms, at most 1.5 ms |

    USB goes from Windows to WSL over a network connection there. The same tests on Windows, in [AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/test-framework/test-equipment.html#ftdi), reached 1724 and 2122 KiB/s with another driver. So do not compare the speed of different servers.

#### Pins

Each channel has one function at a time.

| Pin | GPIO | SPI | I2C | JTAG | UART |
|---|---|---|---|---|---|
| `ADBUS0` | Bit 0 | SCK | SCL | TCK | TXD |
| `ADBUS1` | Bit 1 | MOSI | SDA | TDI | RXD |
| `ADBUS2` | Bit 2 | MISO | - | TDO | - |
| `ADBUS3` | Bit 3 | CS | - | TMS | - |

Channel B has the same functions on `BDBUS`.

#### ESP-Prog

An adapter of Espressif for the ESP32, with an FT2232H. A buffer between the chip and the JTAG connector gives each JTAG pin only one direction.

| Pin | Connected to | Can be an output |
|---|---|---|
| `ADBUS0`, `ADBUS1`, `ADBUS3` | TCK, TDI, and TMS, through the buffer | Yes |
| **`ADBUS2`** | **TDO: the buffer drives this pin** | **No**, so it is in `input_only_pins` |
| `BDBUS0`, `BDBUS1` | TXD and RXD: pins 5 and 3 of the Program connector | Yes |
| `BDBUS2`, `BDBUS4` | Reset and start mode of the ESP32 | Only without an ESP32 |

[Circuit of the ESP-Prog](https://dl.espressif.com/dl/schematics/SCH_ESP32-PROG_V2.1_20190709.pdf)

!!! danger "Never connect TCK to TDI"
    Both are outputs of the buffer, so a wire between them is a short circuit. For `CT-FTDI-016`, use only pins 3 and 5 of the Program connector, and **remove the wire afterwards**: `CT-FTDI-012` drives both of these pins.

!!! warning "3.3 V only"
    Never connect an RS-232 port, which has up to 15 V. I2C also needs pull-up resistors.

!!! info "Read more"
    Blog, in Korean: [OpenOCD with an FT2232](https://ahyuo79.blogspot.com/2020/02/openocd-ftdi-jtag.html) · [OpenOCD and GDB with an ESP32](https://ahyuo79.blogspot.com/2021/04/esp32-openocd.html)

<!-- tests:FTDI -->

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

<!-- /tests:FTDI -->

### Digilent

The Analog Discovery 2. Its real tests need Adept and WaveForms of Digilent on the server, see [Equipment MCP](../tools/sub-mcp.md#equipment-mcp).

| Start with | Tests | Needs |
|---|---|---|
| **1. Only measure** | `CT-DIGILENT-001`, `002`, `003`, `019`, `027`, `028` | Nothing: leave all inputs open |
| **2. Drive and read the same pin** | `CT-DIGILENT-004`, `012`, `020` to `026` | `allow_outputs = true`, and nothing connected to the DIO pins |
| **3. With wires** | `CT-DIGILENT-005` to `011`, `013` to `018` | `allow_outputs = true`, and the wires below |

!!! tip "Change only one wire"
    Keep `W1` on `1+`, `GND` on `1-` and `2-`, and `DIO 1` on `DIO 2`. Then move only the wire on `2+`:

    | Wire on `2+` | Tests |
    |---|---|
    | `V+` | `CT-DIGILENT-005` to `010`, `013`, `016` |
    | `V-` | `CT-DIGILENT-018` |
    | `W2` | `CT-DIGILENT-014` |
    | `W1` | `CT-DIGILENT-015` |

    `CT-DIGILENT-011` needs two resistors of 1 kOhm: `W1` and `1+`, first resistor, `2+`, second resistor, `GND`. Remove `V+` from `2+` first. `CT-DIGILENT-017` needs 4.7 kOhm from `DIO 5` and from `DIO 6` to `V+`.

!!! note "It also has an FTDI chip"
    Its USB ID is `0403:6014`, and that of the FT2232H is `0403:6010`. The tests open only the right one. Close the program WaveForms first, because only one program can use the device.

!!! info "Read more"
    Blog, in Korean: [Functions of the Analog Discovery 2](https://ahyuo79.blogspot.com/2022/07/analog-discovery-2.html) · [Oscilloscope](https://ahyuo79.blogspot.com/2023/01/analog-discovery2-scope.html) · [Logic analyzers](https://ahyuo79.blogspot.com/2020/02/logic-analyzer.html)

<!-- tests:DIGILENT -->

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

<!-- /tests:DIGILENT -->

### Bench

A target board with its power supply and instruments. The limits come from the board in `devices.toml`, see [Limits of a Board](../tools/sub-mcp.md#bench-limits-of-a-board).

<!-- tests:BENCH -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-BENCH-001` | Voltage and current of the board after power on, and none after power off | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-002` | Edges and frequency of the digital signals of the board | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-003` | Time from power on to the first edge, in five starts | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-004` | Lowest and highest voltage of the analog signals | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-005` | Values of other instruments, such as a multimeter | `FIXTURE-005` | **Yes** | Drives the power supply of the board |

<!-- /tests:BENCH -->

### Thermal Camera

How hot the parts of the target board get, see [Thermal Images](../tools/sub-mcp.md#thermal-images-of-the-target-board).

<!-- tests:THERMAL -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-THERMAL-001` | Take a thermal image of the board and check its range | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-002` | Check the temperature of each part of the board under load | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-003` | Find the places that are much warmer than the board | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-004` | Compare the board before and under load, and find what warms up | `FIXTURE-013` | **Yes** | Not yet |
| `CT-THERMAL-005` | Predict the final temperature of the processor from its warm-up | `FIXTURE-013` | **Yes** | Not yet |

<!-- /tests:THERMAL -->

## Planned

<br/>

These parts are not implemented yet. They come from the plans of [AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/test-framework/test-equipment.html).

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **FPGA**, **CPLD** | Chips whose logic you program yourself |
    | **RTL** | The source of this logic, in Verilog or VHDL |
    | **Bitstream** | The built logic, which is loaded into the FPGA |
    | **VCD** | A file with all signals over time. GTKWave shows it |
    | **FIFO** | A queue: what goes in first comes out first |

### FPGA Simulation

!!! question "Why is this important"
    A simulation shows **every** signal inside the logic, and needs no board. On a real FPGA you see only its pins. So a mistake is found before a bitstream is built, which can take long.

```mermaid
flowchart LR
    RTL["RTL source"] --> SIM["SIMULATION <br/> cocotb with Icarus <br/> or Verilator"]
    SIM --> VCD["Waveform <br/> .vcd"]
    VCD --> PY["Python checks <br/> edges and times"]
    PY --> RES["Passed or failed"]
    VCD -.->|after a failure| GTK["GTKWave <br/> you look at it"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class RTL entry
    class SIM focus
    class VCD,PY mcp
    class RES,GTK result
```

| Mode | Runs on | Checked with |
|---|---|---|
| `mock` | The simulation | The `.vcd` file |
| `hil` | An FPGA board, loaded through JTAG | UART, FTDI, and the instruments |

| Program | Used for |
|---|---|
| [cocotb](https://www.cocotb.org/) | Tests of the RTL, written in Python |
| Icarus Verilog or Verilator | Runs the simulation |
| [vcdvcd](https://github.com/cirosantilli/vcdvcd) | Reads the edges and times from the `.vcd` file |
| [GTKWave](https://gtkwave.github.io/gtkwave/) | Shows the waveform, see [Look at the Waveforms](#look-at-the-waveforms) |
| [openFPGALoader](https://github.com/trabucayre/openFPGALoader) | Loads the bitstream through the FT2232H |

It will use `FIXTURE-004`, which has JTAG and the FPGA already.

!!! note "Python decides, GTKWave only shows"
    GTKWave needs a screen and cannot tell whether a signal is right. So a test never waits for it.

### FPGA Data Link

The FT2232H can also send eight bits at the same time to an FPGA or CPLD. That is much faster than SPI or UART.

| Mode | Channels | Highest speed |
|---|---|---|
| Asynchronous FIFO | A and B | About 8 MB/s |
| Synchronous FIFO | Only A; B cannot be used meanwhile | About 40 MB/s, with a clock of 60 MHz from the FT2232H |

| Test | Logic in the FPGA | Shows |
|---|---|---|
| Loopback | Sends every byte back | Wrong bytes, speed |
| Test pattern | A counter | Lost bytes |
| Test vectors | Uses the bytes as inputs, and returns its outputs | Whether the logic is right |
| Capture | Records signals inside the FPGA | A waveform of the real chip |

| Pins of the synchronous FIFO | Use |
|---|---|
| `ADBUS0` to `7` | Data |
| `ACBUS0`, `ACBUS1` | Data is there; there is space for more |
| `ACBUS2`, `ACBUS3`, `ACBUS6` | Read, write, and direction, from the FPGA |
| `ACBUS5` | Clock of 60 MHz to the FPGA |

!!! danger "The FIFO mode stays in the adapter"
    It is written into the memory (EEPROM) of the adapter. Until it is changed back, this channel is no UART any more, so the console of a board does not work. Save the old content first, and use an adapter of its own.

It needs an FPGA or CPLD board, because there must be logic on the other side.
