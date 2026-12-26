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

## Overview

<br/>

| Equipment | Measures or controls | Tests | `mock` | `hil` |
|---|---|---|---|---|
| **[FTDI](#ftdi)** | SPI, I2C, JTAG, GPIO, and UART with one adapter | `CT-FTDI-*` | **Yes** | **Yes** |
| **[Digilent](#digilent)** | Oscilloscope, logic analyzer, generators, supplies | `CT-DIGILENT-*` | **Yes** | **Yes**: 6 of 29 passed on a real one; the others drive pins or need wires |
| **[Saleae](#saleae)** | Logic analyzer: many signals for a long time, and their protocols | `CT-SALEAE-*` | **Yes** | **Yes**, not tried with a real one yet |
| **[Power Supply](#power-supply)** | Switches a board, and measures its current | `CT-BENCH-001`, `003` | **Yes** | **Yes**, not tried with a real one yet |
| **[Multimeter](#multimeter)** | One exact value | `CT-BENCH-005` | **Yes** | **Yes**, not tried with a real one yet |
| **[Bench](#bench)** | A board with several of these instruments | `CT-BENCH-*` | **Yes** | **Yes**, not tried with real ones yet |
| **[Thermal Camera](test-tools.md#thermal-camera)** | **Heat inspection of the PCB**: hot spots and parts that get too warm | `CT-THERMAL-*` | **Yes** | Not yet; images from a file with `lnxdev-thermal` |
| **[Wi-Fi Sniffer](#wi-fi-sniffer)** | What the board really sends by radio, how strong, and how often again | `CT-SNIFFER-*` | **Yes** | **Yes**: passed with an ESP32 and an ESP32-S3 |
| **[FPGA](#fpga)** | Logic that you program yourself | `CT-FPGA-*` | **Yes** | Not yet |

Programs, such as GTKWave and the simulation of an FPGA, are [Test Tools](test-tools.md).

!!! danger "Only in WSL: give the device to the server first"
    Windows keeps every USB device until you type `usbipd bind` once as administrator, and `usbipd attach` after each restart. See [Commands That Only WSL Needs](../why-linux.md#commands-that-only-wsl-needs).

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

## FTDI

<br/>

An adapter between USB and the pins of a board. It is often built into another product, such as the ESP-Prog.

### Chips

The tests find out which chip is connected.

| Chip | USB ID | Channels for SPI, I2C, and JTAG | Only UART | Pins for each channel | State |
|---|---|---|---|---|---|
| **FT2232H** | `0403:6010` | A, B | - | 16 | **Checked with real hardware** |
| **FT4232H** | `0403:6011` | A, B | C, D | 8 | Checked with `mock` |
| **FT232H** | `0403:6014` | A | - | 16 | Checked with `mock` |
| FT232R, FT-X | `0403:6001`, `0403:6015` | - | A | - | A serial port of a board, no instrument |
| FT2232D | `0403:6010` | A, slower | B | - | Recognized, but not supported by the tests |

With several adapters, name the one for the tests in `[uses_hil]` of `tests.toml`. A run locks it, and uses only this one:

```toml
[uses_hil]
"CT-FTDI-*" = ["ft4232"]
```

!!! note "An FT232H has only one channel"
    `CT-FTDI-010` needs two, so it is skipped. The Analog Discovery 2 has the same USB ID as an FT232H, but the tests see the difference and never open it by mistake.

### What the Tests Show

Most tests use the loopback **inside the chip**, so they also run while a board is connected.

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

!!! danger "USB is slower in WSL"
    USB goes from Windows to WSL over a network connection there. The same tests on Windows, in [AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/test-framework/test-equipment.html#ftdi), reached 1724 and 2122 KiB/s with another driver. So do not compare the speed of different servers.

### Pins

Each channel has one function at a time.

| Pin | GPIO | SPI | I2C | JTAG | UART |
|---|---|---|---|---|---|
| `ADBUS0` | Bit 0 | SCK | SCL | TCK | TXD |
| `ADBUS1` | Bit 1 | MOSI | SDA | TDI | RXD |
| `ADBUS2` | Bit 2 | MISO | - | TDO | - |
| `ADBUS3` | Bit 3 | CS | - | TMS | - |

Channel B has the same functions on `BDBUS`. With 16 pins, `ACBUS0` to `7` are also GPIO.

### ESP-Prog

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

### Use It in Your Own Test

Name `equipment="FT2232H"` in the marker, and the argument `ftdi` gives you the buses, with the same calls for `mock` and `hil`:

```python
channel = ftdi.channels[0]
with ftdi.gpio(channel) as gpio:
    gpio.write(0x0001, outputs=0x0001)           # only ADBUS0 is an output
    levels = gpio.read()
with ftdi.spi(channel, 1_000_000) as spi:
    answer = spi.transfer(b"\x9f\x00\x00\x00")   # ask a flash memory for its number
with ftdi.i2c(channel) as i2c:
    addresses = i2c.scan()
with ftdi.jtag(channel) as jtag:
    number = jtag.read_idcode()
```

All pins are inputs again after each block, also when a test fails.

!!! info "Blog, in Korean: FTDI and JTAG"
    | Post | Topic |
    |---|---|
    | [FTDI기반의 OpenOCD 설정 (FT2232)](https://ahyuo79.blogspot.com/2020/02/openocd-ftdi-jtag.html) | OpenOCD with an FT2232 |
    | [ESP32 OpenOCD 와 GDB 사용](https://ahyuo79.blogspot.com/2021/04/esp32-openocd.html) | OpenOCD and GDB with an ESP32 |
    | [Raspberry-Pi3 관련프로젝트 및 OpenOCD 자료수집](https://ahyuo79.blogspot.com/2018/04/raspberry-pi3-test.html) | OpenOCD with a Raspberry Pi 3 |

    All posts: [OpenOCD](https://ahyuo79.blogspot.com/search/label/OpenOCD) · [JTAG/SWD](https://ahyuo79.blogspot.com/search/label/JTAG%2FSWD)

### FTDI Tests

<!-- tests:FTDI -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-FTDI-001` | Check each MPSSE channel with the loopback inside the chip | - | **Yes** | **Yes** |
| `CT-FTDI-002` | Check that the MPSSE engine of each channel answers invalid commands | - | **Yes** | **Yes** |
| `CT-FTDI-003` | Loop back transfers around the USB packet limits | - | **Yes** | **Yes** |
| `CT-FTDI-004` | Loop back fixed and random bit patterns | - | **Yes** | **Yes** |
| `CT-FTDI-005` | Loop back 1 to 8 single bits | - | **Yes** | **Yes** |
| `CT-FTDI-006` | Measure the MPSSE shift clock from the transfer time | - | **Yes** | **Yes** |
| `CT-FTDI-007` | Loop back data from 10 kHz to the 30 MHz maximum clock | - | **Yes** | **Yes** |
| `CT-FTDI-008` | Measure the loopback throughput at the maximum clock | - | **Yes** | **Yes** |
| `CT-FTDI-009` | Measure the round trip time of one byte | - | **Yes** | **Yes** |
| `CT-FTDI-010` | Use channels A and B at the same time with different data | - | **Yes** | **Yes** |
| `CT-FTDI-011` | Open and close each channel 10 times | - | **Yes** | **Yes** |
| `CT-FTDI-012` | Drive the free GPIO pins of each MPSSE channel and read them back | - | **Yes** | Drives All pins of each MPSSE channel, except those in input_only_pins |
| `CT-FTDI-013` | Transfer SPI data at four clocks with the loopback inside the chip | - | **Yes** | Drives ADBUS0, 1, and 3, and BDBUS0, 1, and 3 |
| `CT-FTDI-014` | Check the I2C lines and scan the bus for devices | - | **Yes** | Drives ADBUS0 and ADBUS1 |
| `CT-FTDI-015` | Shift JTAG data through the TAP states with the loopback inside the chip | - | **Yes** | Drives ADBUS0, 1, and 3, and BDBUS0, 1, and 3 |
| `CT-FTDI-016` | Send UART data from TXD to RXD at five baud rates | - | **Yes** | Needs wires: BDBUS0 (TXD) to BDBUS1 (RXD) |
| `CT-FTDI-017` | Keep SPI open on one channel while the other one sends UART data: neither changes the data of the other | `FIXTURE-033` | **Yes** | Needs wires: BDBUS0 (TXD) to BDBUS1 (RXD) |
| `CT-FTDI-018` | Switch a pin on one channel, as if it enabled a chip, and scan the I2C bus on the other one each time | `FIXTURE-034` | **Yes** | Drives ADBUS0 and ADBUS1, and one free pin of BDBUS |

<!-- /tests:FTDI -->

## Digilent

<br/>

The Analog Discovery 2: several instruments in one box. Its real tests need Adept and WaveForms of Digilent on the server, see [Download the Digilent packages](../tools/sub-mcp.md#download-the-digilent-packages).

### Start Without Wires

| Start with | Tests | Needs |
|---|---|---|
| **1. Only measure** | `CT-DIGILENT-001`, `002`, `003`, `019`, `027`, `028` | Nothing: leave all inputs open |
| **2. Drive and read the same pin** | `CT-DIGILENT-004`, `012`, `020` to `026` | `allow_outputs = true`, and nothing connected to the DIO pins |
| **3. With wires** | `CT-DIGILENT-005` to `011`, `013` to `018`, `029` | `allow_outputs = true`, and the wires below |

### Wires

!!! tip "Change only one wire"
    Keep `W1` on `1+`, `GND` on `1-` and `2-`, and `DIO 1` on `DIO 2`. Then move only the wire on `2+`:

    | Wire on `2+` | Tests |
    |---|---|
    | `V+` | `CT-DIGILENT-005` to `010`, `013`, `016` |
    | `V-` | `CT-DIGILENT-018` |
    | `W2` | `CT-DIGILENT-014` |
    | `W1` | `CT-DIGILENT-015` |

    `CT-DIGILENT-029` also needs `V+` on `2+`, but it drives `DIO 0` to `7`. **Remove the wire between `DIO 1` and `DIO 2` first**: two outputs would work against each other.

    `CT-DIGILENT-011` needs two resistors of 1 kOhm: `W1` and `1+`, first resistor, `2+`, second resistor, `GND`. Remove `V+` from `2+` first. `CT-DIGILENT-017` needs 4.7 kOhm from `DIO 5` and from `DIO 6` to `V+`.

!!! note "It also has an FTDI chip"
    Its USB ID is `0403:6014`, and that of the FT2232H is `0403:6010`. The tests open only the right one. Close the program WaveForms first, because only one program can use the device.

!!! info "Blog, in Korean: Analog Discovery"
    | Post | Topic |
    |---|---|
    | [Analog Discovery 2 기본 기능 확인](https://ahyuo79.blogspot.com/2022/07/analog-discovery-2.html) | Functions of the Analog Discovery 2 |
    | [Analog Discovery 2 와 Python](https://ahyuo79.blogspot.com/2022/08/analog-discovery-2-python.html) | Analog Discovery 2 with Python |
    | [Analog Discovery2 - 기본 Scope 사용법](https://ahyuo79.blogspot.com/2023/01/analog-discovery2-scope.html) | Oscilloscope |
    | [Analog Discovery Studio - Logic Analyzer 사용후기](https://ahyuo79.blogspot.com/2023/01/analog-discovery-studio-logic-analyzer.html) | Logic analyzer of the Analog Discovery Studio |

    All posts: [Tools For HW](https://ahyuo79.blogspot.com/search/label/Tools%20For%20HW)

### Digilent Tests

<!-- tests:DIGILENT -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-DIGILENT-001` | Read the USB supply and temperature of the Digilent device | - | **Yes** | **Yes** |
| `CT-DIGILENT-002` | Capture both oscilloscope channels with open inputs | - | **Yes** | **Yes** |
| `CT-DIGILENT-003` | Capture the 16 digital inputs with the logic analyzer | - | **Yes** | **Yes** |
| `CT-DIGILENT-004` | Drive DIO 0 with the pattern generator and read it with the logic analyzer | `FIXTURE-028` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-005` | Generate a sine wave on W1 and measure it on oscilloscope channel 1 | `FIXTURE-027` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-006` | Set the V+ supply and measure it on oscilloscope channel 2 | `FIXTURE-029` | **Yes** | Needs wires: V+ to 2+, GND to 2- |
| `CT-DIGILENT-007` | Measure DC, AC RMS, and true RMS of a known signal with the voltmeter | `FIXTURE-027` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-008` | Check the level and distortion of a sine wave with the spectrum analyzer | `FIXTURE-027` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-009` | Start the oscilloscope capture on a rising edge at 0.5 V | `FIXTURE-027` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-010` | Send UART data from DIO 1 and receive it on DIO 2 | - | **Yes** | Needs wires: DIO 1 to DIO 2 |
| `CT-DIGILENT-011` | Measure a 1 kOhm resistor with the impedance analyzer | - | **Yes** | Needs wires: 1 kOhm resistors on W1, 1+, and 2+ |
| `CT-DIGILENT-012` | Drive an 8-pin pattern on DIO 8 to 15 and check every pin | `FIXTURE-028` | **Yes** | Drives DIO 8 to 15 |
| `CT-DIGILENT-013` | Generate sine, square, and triangle waves on W1 and check their RMS values | `FIXTURE-027` | **Yes** | Needs wires: W1 to 1+, GND to 1- |
| `CT-DIGILENT-014` | Generate two sine waves with a 90 degree phase and measure both channels | `FIXTURE-027` | **Yes** | Needs wires: W1 to 1+, W2 to 2+, GND to 1- and 2- |
| `CT-DIGILENT-015` | Sweep W1 from 100 Hz to 100 kHz and check a flat response with the network analyzer | `FIXTURE-027` | **Yes** | Needs wires: W1 to 1+ and 2+, GND to 1- and 2- |
| `CT-DIGILENT-016` | Send SPI data at 1 MHz and read it back on MISO | - | **Yes** | Needs wires: DIO 1 to DIO 2 |
| `CT-DIGILENT-017` | Check that the I2C bus is idle and scan it for devices | `FIXTURE-030` | **Yes** | Needs wires: DIO 5 and 6 with pull-up resistors |
| `CT-DIGILENT-018` | Set the V- supply to -3.3 V and measure it on oscilloscope channel 2 | `FIXTURE-029` | **Yes** | Needs wires: V- to 2+, GND to 2- |
| `CT-DIGILENT-019` | Read the channels and buffer sizes of the Digilent device | - | **Yes** | **Yes** |
| `CT-DIGILENT-020` | Drive each digital pin and read the level of all pins back | - | **Yes** | Drives DIO 0 to 15 |
| `CT-DIGILENT-021` | Generate four duty cycles and measure them on the same pins | `FIXTURE-028` | **Yes** | Drives DIO 0 to 3 |
| `CT-DIGILENT-022` | Generate two signals with a 90 degree phase and measure the shift | `FIXTURE-028` | **Yes** | Drives DIO 0 and 1 |
| `CT-DIGILENT-023` | Generate 1 MHz and sample it at 100 MHz | `FIXTURE-028` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-024` | Generate 100 Hz and sample it at 50 kHz | `FIXTURE-028` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-025` | Measure one 100 kHz pattern at four logic sample rates | `FIXTURE-028` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-026` | Trigger the logic analyzer on a rising edge of DIO 0 | `FIXTURE-028` | **Yes** | Drives DIO 0 |
| `CT-DIGILENT-027` | Capture both open oscilloscope channels at four sample rates | - | **Yes** | **Yes** |
| `CT-DIGILENT-028` | Compare the resolution of the 5 V and 50 V oscilloscope ranges | - | **Yes** | **Yes** |
| `CT-DIGILENT-029` | Supply 3.3 V, switch eight pins, and check that the pins are right and the supply stays stable | `FIXTURE-032` | **Yes** | Needs wires: V+ to 2+, GND to 2- |

<!-- /tests:DIGILENT -->

## Saleae

<br/>

A logic analyzer. It records many signals for a long time, and its program Logic 2 translates them into bytes.

| Compared with the Digilent | Saleae |
|---|---|
| Recording | Seconds to minutes, instead of a few thousand samples |
| Generates signals | No, it only listens, so it cannot damage a board with an output |
| Protocols | UART, SPI, I2C, and many others in Logic 2 |

| Test | Needs | Shows |
|---|---|---|
| `CT-SALEAE-001` | Nothing: leave the inputs open | Digital channels can be recorded |
| `CT-SALEAE-002` | Nothing: leave the inputs open | Noise of the analog channels |
| `CT-SALEAE-003` | A UART that sends text to channel 0, and `GND` | Bytes are decoded without an error |

Start Logic 2 with its automation server, and set its address in `pytest.test_equipments.saleae.toml`:

```toml
[equipment.saleae]
usb_id = "21a9:1006"
logic2 = "127.0.0.1:10430"
```

!!! note "Not tried with a real Saleae yet"
    Logic 2 was imitated in the unit tests. The package `logic2-automation` is needed on the server.

!!! info "Read more"
    [Logic 2 Automation](https://saleae.github.io/logic2-automation/)

!!! info "Blog, in Korean: Logic analyzer"
    | Post | Topic |
    |---|---|
    | [Logic Analyzer](https://ahyuo79.blogspot.com/2020/02/logic-analyzer.html) | Saleae compared with others |

    All posts: [Tools For HW](https://ahyuo79.blogspot.com/search/label/Tools%20For%20HW)

### Saleae Tests

<!-- tests:SALEAE -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-SALEAE-001` | Record four digital channels of a Saleae with open inputs | - | **Yes** | **Yes** |
| `CT-SALEAE-002` | Record two analog channels of a Saleae with open inputs, and measure their noise | - | **Yes** | **Yes** |
| `CT-SALEAE-003` | Decode a UART of 115200 baud on channel 0 of a Saleae | - | **Yes** | Needs wires: a UART that sends text to channel 0, and GND |

<!-- /tests:SALEAE -->

## Power Supply

<br/>

Switches the board on and off, and measures what it needs. It understands SCPI, the usual text commands of instruments.

| Question | Test |
|---|---|
| **Does the board get the right voltage, and how much current does it need?** | `CT-BENCH-001` |
| **How long does it need to start?** | `CT-BENCH-003` |

A current above `max_current` of the board switches it off at once. See [Bench](#bench).

## Multimeter

<br/>

Measures one value exactly, such as the voltage behind a regulator. Any instrument that answers a question with a number can be used:

```toml
[equipment.dmm-1]
scpi = "dmm.example:5025"
query = "MEAS:VOLT:DC?"
```

`CT-BENCH-005` compares the answer with the limits of the board.

## Bench

<br/>

A target board together with its instruments. The board says in `devices.toml` what is right, see [Limits of a Board](../tools/sub-mcp.md#bench-limits-of-a-board).

```mermaid
flowchart LR
    PS["Power supply"] -->|switches| DUT["TARGET BOARD"]
    DG["Digilent"] -->|drives pins| DUT
    DUT --> SA["Saleae <br/> signals"]
    DUT --> DM["Multimeter <br/> one value"]
    DUT --> DI["Digilent <br/> levels"]
    SA & DM & DI --> LIM["Compared with <br/> the limits"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class PS,DG entry
    class DUT focus
    class SA,DM,DI mcp
    class LIM result
```

!!! info "Blog, in Korean: Oscilloscope"
    | Post | Topic |
    |---|---|
    | [Oscilloscope 와 Spectrum analyzer 관련자료](https://ahyuo79.blogspot.com/2015/02/oscilloscope.html) | Oscilloscope and spectrum analyzer: what they are for |

    All posts: [Tools For HW](https://ahyuo79.blogspot.com/search/label/Tools%20For%20HW)

### Bench Tests

<!-- tests:BENCH -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-BENCH-001` | Voltage and current of the board after power on, and none after power off | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-002` | Edges and frequency of the digital signals of the board | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-003` | Time from power on to the first edge, in five starts | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-004` | Lowest and highest voltage of the analog signals | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-005` | Values of other instruments, such as a multimeter | `FIXTURE-005` | **Yes** | Drives the power supply of the board |
| `CT-BENCH-006` | Drive inputs of the board with a Digilent, and check the levels that it answers | `FIXTURE-005` | **Yes** | Drives the power supply of the board, and the pins in drive |

<!-- /tests:BENCH -->

## Wi-Fi Sniffer

<br/>

!!! abstract "Wi-Fi Sniffer"
    An ESP32-S3 that **listens to the Wi-Fi of the target board** and sends what it hears to the server through USB. Its firmware is the project [wifisniffer](https://github.com/JeonghunLee/wifisniffer).

!!! note "Copyright"
    **wifisniffer: Copyright © JeonghunLee.** The author of this project wrote it. Its source is not part of this repository, and this server only reads what it sends. The firmware is licensed under the [Apache License 2.0](https://github.com/JeonghunLee/wifisniffer/blob/main/LICENSE): you may use, change, and pass it on when you keep the license and this notice, and mark the files that you changed.

```mermaid
flowchart LR
    DUT["TARGET BOARD <br/> ESP32"] -. "Wi-Fi" .-> R["Router"]
    DUT -. "is heard as well" .-> SN["WI-FI SNIFFER <br/> ESP32-S3"]
    SN -->|"USB: frame, time, <br/> channel, signal"| T["Test"]
    T --> RES["Values, picture, <br/> and recording"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class R,T entry
    class DUT target
    class SN focus
    class RES result
```

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Frame** | One message in the air, with the addresses of its sender and receiver |
    | **Channel** | One of 13 parts of the 2.4 GHz band. The sniffer hears only one at a time |
    | **dBm** | Strength of a signal. Closer to 0 is stronger: -50 is good, -80 is weak |
    | **Repeated frame** | The sender got no answer and sends it again |
    | **ACK** | The short answer "received" |
    | **pcap** | File of a recording, for `tcpdump` and Wireshark |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **The log of the board shows only its own view** | It says "sent", but nothing was in the air |
    | **A slow connection has several causes** | Many repeated frames point to the radio, not to the program |
    | **The server cannot do this itself** | In WSL there is no Wi-Fi card at all; see [Why Linux](../why-linux.md#limits-of-wsl) |

| Part | State |
|---|---|
| Read the frames, and the tests with an imitated sniffer | **Works** with `mock` |
| Build the firmware on the server | **Works** with ESP-IDF 6.1.1, although it was written for 5.4 |
| The tests with `hil`: a real ESP32 sends, and a real ESP32-S3 hears it | **Passed** on 2026-12-26: all 4 |
| Look at a recording with Wireshark | **Planned** |

### How the Test Works

Two boards take part. The test needs no router, no network name, and no password.

| Step | Board | What happens |
|---|---|---|
| 1 | **ESP32**, the target board | The test sends `!test radio` through the UART. The [test firmware](../tools/esp32.md) sends 100 frames to everyone, and 100 to an address that nobody has |
| 2 | **ESP32-S3**, the sniffer | Hears them on channel 1, and sends them to the server |
| 3 | The server | Picks out the frames of the board, and checks signal and repeats |

| Sent on 2026-12-26 | Heard | Meaning |
|---|---|---|
| **100 frames to everyone** | 98 to 100, none repeated | Nobody answers such a frame, so a lost one stays lost |
| **100 frames to an address that nobody has** | About 3190, of which 97 % were repeated | Without an answer, the ESP32 sends each frame about 32 times |

!!! tip "What this tells about a real connection"
    Many repeated frames mean that the other side does not hear the board, or that the board does not hear the answer. The program on the board sees only a slow connection.

The board sends with the made-up address `02:00:00:00:00:01`, so its real one is in no recording. A run locks both boards.

```toml title="pytest.test_equipments.wifi_sniffer.toml"
[equipment.wifi-sniffer]
usb_id = "303a:4001"
```

### USB Ports of the ESP32-S3

The board (DevKitC-1) has two ports, and they do different things.

| Port | USB ID | Use |
|---|---|---|
| **UART** (left) | `10c4:ea60` | Write the firmware, read the log, and choose the channel: `wifi ch 6` |
| **USB** (right) | `303a:4001` | The frames. Nothing comes out of the other port |

!!! danger "The first second is incomplete"
    While nobody reads, the sniffer keeps old frames and loses some. The tests throw away the first 2 seconds, and then read all the time, also between two measurements. A program of your own must do that as well.

!!! success "Corrected: some frames were cut"
    `CT-SNIFFER-001` failed in 6 of 15 runs on 2026-12-26: 1 to 140 bytes belonged to no complete frame. When the USB buffer of the sniffer was full, its firmware sent only a part of a frame. It now waits until there is space ([the correction](https://github.com/JeonghunLee/wifisniffer/commit/616fdc62d946e63ecd7ae9354ebfc5d1e39c73bf)), and the same test passed in 15 of 15 runs. If it fails on your sniffer, build and write the firmware again.

!!! tip "Only one cable"
    Write the firmware through **UART**, then move the cable to **USB**. The sniffer starts by itself on channel 1; another channel needs the UART port again.

### Privacy

!!! danger "A sniffer hears the neighbours as well"
    A recording of everything has the names of networks and the addresses of phones nearby. **Never publish one.** The tests keep only what the target board has sent: its header, without content, and with zeros instead of the address of any other device. Of all other frames, only the number is kept.

!!! info "Blog, in Korean: Wi-Fi"
    | Post | Topic |
    |---|---|
    | [IEEE 802.11 L1/2 와 Ethernet De/Encapsulation](https://ahyuo79.blogspot.com/2018/07/ieee-80211-l2.html) | Frames and terms of IEEE 802.11 |
    | [ESP32 WIFI 관련자료 정리](https://ahyuo79.blogspot.com/2022/02/esp32-wifi.html) | Wi-Fi of an ESP32, and its problems |

    All posts: [RF-WIFI](https://ahyuo79.blogspot.com/search/label/RF-WIFI) · [NET-WIFI](https://ahyuo79.blogspot.com/search/label/NET-WIFI) · [MCU-ESP32-WIFI](https://ahyuo79.blogspot.com/search/label/MCU-ESP32-WIFI)

### Wi-Fi Sniffer Tests

<!-- tests:SNIFFER -->

| Test ID | What it checks | Fixture | mock | hil |
|---|---|---|---|---|
| `CT-SNIFFER-001` | Receive Wi-Fi frames through USB: complete, in the order of time, and only of the chosen channel | `FIXTURE-026` | **Yes** | **Yes** |
| `CT-SNIFFER-002` | Hear the target board, and measure how strong its signal is | `FIXTURE-026` | **Yes** | **Yes** |
| `CT-SNIFFER-003` | The target board sends a frame again when nobody answers, and never one that is for everyone | `FIXTURE-026` | **Yes** | **Yes** |
| `CT-SNIFFER-004` | A recording has only the frames of the target board, without content and without other addresses | `FIXTURE-026` | **Yes** | **Yes** |

<!-- /tests:SNIFFER -->

!!! example "Screen: the signal of the board"
    The picture of `CT-SNIFFER-002` with the **real** boards, lying next to each other. The average is -39 dBm.

    ![The signal of the board over four seconds, always between -41 and -37 dBm](../imgs/wifi_sniffer_signal.svg)

    | On the screen | Meaning |
    |---|---|
    | **Height of the line** | Strength of the signal; higher is better |
    | Small, fast changes | Normal: people and reflections change the signal |
    | A sudden step | The board, its antenna, or something between them has moved |
    | A gap | The board sent nothing, or it was not heard |

## FPGA

<br/>

A chip whose logic you program yourself. No FPGA board is connected yet, but its logic already runs in a [simulation](test-tools.md#cocotb-and-icarus-verilog).

| Part | State |
|---|---|
| Logic, waveforms, and the FIFO below | **Works** in the simulation |
| Load an image into a real FPGA | Only imitated, with `CT-FPGA-001`. [openFPGALoader](https://github.com/trabucayre/openFPGALoader) can do it with an FT2232H |
| The same tests with a real FPGA | **Planned**, needs a board |

### FIFO of the FT2232H

The adapter can send eight bits at the same time to an FPGA or CPLD. That is much faster than SPI or UART.

| Mode | Channels | Highest speed |
|---|---|---|
| Asynchronous FIFO | A and B | About 8 MB/s |
| Synchronous FIFO | Only A; B cannot be used meanwhile | About 40 MB/s, with a clock of 60 MHz from the FT2232H |

| Test | Logic in the FPGA | Shows |
|---|---|---|
| `CT-FPGA-003` | Sends every byte back | Wrong bytes |
| `CT-FPGA-004` | A counter | Lost bytes |
| `CT-FPGA-005` | A multiplier: uses each byte as input, and returns the result | Whether the logic is right |
| `CT-FPGA-006` | Records signals inside the FPGA | What really happens in the chip |

| Pins of the synchronous FIFO | Use |
|---|---|
| `ADBUS0` to `7` | Data |
| `ACBUS0`, `ACBUS1` | Data is there; there is space for more |
| `ACBUS2`, `ACBUS3`, `ACBUS6` | Read, write, and direction, from the FPGA |
| `ACBUS5` | Clock of 60 MHz to the FPGA |

!!! danger "The FIFO mode stays in the adapter"
    It is written into the memory (EEPROM) of the adapter. Until it is changed back, this channel is no UART any more, so the console of a board does not work. Save the old content first, and use an adapter of its own.

!!! example "Screen: the FIFO in the simulation"
    The beginning of `CT-FPGA-003`. A low level means "active" for all names with `_n`.

    ![Signals of the FIFO: first oe_n, then rd_n go low, and wr_n goes low only after both are high again](../imgs/fpga_fifo.svg)

    | On the screen | Meaning |
    |---|---|
    | **`rxf_n` low** | The adapter has data for the FPGA |
    | **`oe_n` low, one clock before `rd_n`** | The adapter takes over the data pins, then the FPGA reads |
    | **`wr_n` low only after `oe_n` is high** | The FPGA sends. The two never drive the pins at the same time |

    If `oe_n` and `wr_n` were low together, two outputs would work against each other. The test checks each clock for that.

!!! note "Speed in the simulation"
    It shows only that the logic wastes no clocks: up to one byte for each clock. A real adapter reaches about 40 MB/s because of USB.
