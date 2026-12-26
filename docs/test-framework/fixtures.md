# Fixtures

<br/>

!!! abstract "Fixtures"
    A fixture is for a **custom test**: you choose the functions that your test needs, and combine **two or more** of them.
    It combines the interface to the target board, the instruments, and the mode into **one ready-to-use set**, with [test tools and a profiler](#test-tools-and-profiler-in-a-fixture) if needed.
    A test asks for one fixture and gets everything connected. It is disconnected afterwards, also after a failure.

!!! question "When do you need a fixture?"
    Count the **functions**, not the devices. A function belongs to one of these four, and one device can have several:

    | Where | Functions, for example |
    |---|---|
    | **[Test Interface](test-interface.md)** | USB-UART, USB-JTAG, network, bulk transfer of USB |
    | **[Test Equipment](test-equipment.md)** | Wave generator, oscilloscope, logic analyzer, and power supply of the Analog Discovery 2; SPI, I2C, and GPIO of the FT2232H |
    | **[Test Tools](test-tools.md)** | `tcpdump`, `strace`, `gdb`, `ngspice` |
    | **[Profiler](profiler.md)** | `perf`, `massif`, `iperf3` |

    The FT2232H also has several: USB-JTAG, USB-UART, SPI, I2C, and GPIO. Only its USB-UART is **one** function. USB-JTAG on channel A and the USB-UART on channel B are **two**, as in `FIXTURE-018`.

    **USB is not a function, but a way to many of them.** So name the function behind it:

    | Connected through USB | Function | Counts as |
    |---|---|---|
    | CP210x, CH340, or one channel of an FT2232H | USB-UART | **One** |
    | FT2232H with both channels | USB-JTAG, USB-UART | **Two** |
    | A board that is a USB device itself | Bulk transfer, serial port (CDC), keyboard (HID), or storage | One for each that the test uses |

    A fixture combines **two or more functions**, from the same place or from different ones:

    | The test needs | Example | Fixture |
    |---|---|---|
    | **An interface and an instrument** | USB-UART + logic analyzer | **Yes** |
    | **Several interfaces** | USB-UART + USB-JTAG, as in `FIXTURE-018` | **Yes** |
    | **Several functions of one instrument** | Analog Discovery 2: wave generator + oscilloscope <br/> FT2232H: SPI + USB-UART | **Yes** |
    | **Test tools or a profiler beside them** | Network + `tcpdump` + `perf` | **Yes** |
    | A single function | Only `iperf3`, or only the oscilloscope | **No**: the test names the part itself, see [A Test Without a Fixture](#a-test-without-a-fixture) |

!!! warning "Do not confuse the Test ID with the fixture"
    | Name | What it is |
    |---|---|
    | **Test ID** | The **identifier of a test**: it only tells one test from another. Every test has one |
    | **Fixture** | What a test **uses**: two or more combined functions. A test can have one, or none |

    | Test ID | The test uses | Fixture |
    |---|---|---|
    | `CT-DIGILENT-005` | Wave generator + oscilloscope | **`FIXTURE-027`** |
    | `CT-UART-005` | USB-UART + logic analyzer | **`FIXTURE-031`** |
    | `CT-PROFILE-007` | Only `iperf3` | **None** |

    Several tests can use the same fixture. The numbers have nothing to do with each other: the test `CT-DIGILENT-005` does not use `FIXTURE-005`.

```mermaid
flowchart LR
    IF["Test Interface <br/> talks to the board"] --> FIX
    EQ["Test Equipment <br/> measures the board"] --> FIX
    TOOL["Test Tools <br/> record what happens"] --> FIX
    PROF["Profiler <br/> measures the time"] --> FIX
    MODE["Mode <br/> mock or hil"] --> FIX
    FIX["FIXTURE <br/> one set"] --> TEST["Test case <br/> uses the set"]
    TEST --> RES["Result"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class IF,EQ,TOOL,PROF,MODE entry
    class FIX focus
    class TEST mcp
    class RES result
```

## Available Fixtures

<br/>

<!-- fixtures -->

| Fixture | Combines | hil | Tests |
|---|---|---|---|
| `FIXTURE-001` | USB-UART + Saleae | Not yet | `CT-UART-001` |
| `FIXTURE-002` | USB (bulk transfer) + Digilent | Not yet | `CT-USB-001` |
| `FIXTURE-004` | USB-JTAG + FPGA | Not yet | `CT-FPGA-001` |
| `FIXTURE-005` | Power Supply + Saleae + Digilent + SCPI | **Yes** | `CT-BENCH-001` to `006` |
| `FIXTURE-007` | USB-UART + USB (bulk transfer) + Saleae + Digilent | Not yet | `CT-BRIDGE-001` |
| `FIXTURE-008` | USB (bulk transfer) + Network + Digilent | Not yet | `CT-GATEWAY-001` |
| `FIXTURE-009` | USB-UART + FPGA + Saleae | Not yet | `CT-SOFTCORE-001` |
| `FIXTURE-010` | USB-UART + USB (bulk transfer) + Network + USB-JTAG + FPGA + Saleae + Digilent | Not yet | `CT-SYSTEM-001` |
| `FIXTURE-014` | Network + tcpdump + perf | **Yes** | `CT-NETWORK-002` |
| `FIXTURE-018` | USB-UART (FT2232H channel B) + USB-JTAG (FT2232H channel A) + Firmware | **Yes** | `CT-PROFILE-001`, `CT-UART-004` |
| `FIXTURE-019` | USB-UART (FT2232H channel B) + strace + vmstat + perf | **Yes** | `CT-PROFILE-002`, `CT-TOOL-001`, `002` |
| `FIXTURE-020` | USB-UART (FT2232H channel B) + Backtrace | **Yes** | `CT-ESP32-001` to `006` |
| `FIXTURE-021` | USB-UART (FT2232H channel B) + memcheck + helgrind + gdb + ltrace + massif + time | **Yes** | `CT-PROFILE-003`, `004`, `CT-TOOL-003` to `006` |
| `FIXTURE-022` | cocotb + Icarus Verilog | Not yet | `CT-FPGA-002` to `006` |
| `FIXTURE-024` | ngspice + Gerbv | Not yet | `CT-PCB-001` to `004` |
| `FIXTURE-025` | KiCad + ngspice + Gerbv | Not yet | `CT-PCB-005` to `010` |
| `FIXTURE-026` | USB-UART + Wi-Fi Sniffer | **Yes** | `CT-SNIFFER-001` to `004` |
| `FIXTURE-027` | Digilent Wave Generator + Digilent Oscilloscope | **Yes** | `CT-DIGILENT-005`, `007` to `009`, `013` to `015` |
| `FIXTURE-028` | Digilent Pattern Generator + Digilent Logic Analyzer | **Yes** | `CT-DIGILENT-004`, `012`, `021` to `026` |
| `FIXTURE-029` | Digilent Power Supply + Digilent Oscilloscope | **Yes** | `CT-DIGILENT-006`, `018` |
| `FIXTURE-030` | Digilent Power Supply + Digilent I2C | **Yes** | `CT-DIGILENT-017` |
| `FIXTURE-031` | USB-UART + Digilent Logic Analyzer | Not yet | `CT-UART-005` |
| `FIXTURE-032` | Digilent Power Supply + Digilent Pattern Generator + Digilent Logic Analyzer + Digilent Oscilloscope | **Yes** | `CT-DIGILENT-029` |
| `FIXTURE-033` | FT2232H SPI + FT2232H USB-UART | **Yes** | `CT-FTDI-017` |
| `FIXTURE-034` | FT2232H I2C + FT2232H GPIO | **Yes** | `CT-FTDI-018` |
| `FIXTURE-035` | FastHenry + FastCap + ngspice | Not yet | `CT-PCB-011`, `012` |
| `FIXTURE-036` | ngspice + GNU Radio | Not yet | `CT-PCB-013` |
| `FIXTURE-037` | ngspice + Xyce | Not yet | `CT-PCB-014` |
| `FIXTURE-038` | openEMS + FastHenry + FastCap | Not yet | `CT-PCB-015` |
| `FIXTURE-039` | KiCad + Cross Section | Not yet | `CT-PCB-016`, `017` |

<!-- /fixtures -->

## How It Works

<br/>

What a fixture does in a run, how it is written, and how large it can be.

### What Happens in a Run

A fixture does more than connect: most problems are found **before** the hardware is touched, and everything is released **after** a failure.

```mermaid
flowchart TB
    subgraph Before["1. Before the test"]
        direction LR
        LOCK["Lock <br/> instruments, hil only"] --> CHECK["Check <br/> numbers, IDs, mode"] --> CREATE["Create <br/> mock or hil parts"]
    end
    subgraph During["2. The test"]
        direction LR
        CONNECT["Connect <br/> one after another"] --> TEST["TEST CASE <br/> uses the set"] --> REC["Record <br/> values, pictures"]
    end
    subgraph After["3. Always, also after a failure"]
        direction LR
        REL["Disconnect <br/> in reverse order"] --> FREE["Unlock <br/> the instruments"]
    end
    Before --> During --> After

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class LOCK,CHECK,CREATE entry
    class CONNECT,REC mcp
    class TEST focus
    class REL,FREE result
    style Before fill:#1c7ed611,stroke:#1c7ed6,stroke-dasharray:5 5
    style During fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
    style After fill:#2f9e4411,stroke:#2f9e44,stroke-dasharray:5 5
```

| What can go wrong | What happens |
|---|---|
| **A part fails to connect** | The parts that are already connected are released, and the test fails |
| **The test fails** | Everything is released in reverse order |
| The fixture has no `hil` mode | The run stops. It never uses `mock` instead without telling you |
| A test of a group needs wires, or drives pins that the settings do not allow | It is left out in `hil`, and the output says `NOT RUN` with the reason |
| Two tests have the same Test ID, or the numbers do not match | No test starts, and the message names the test |
| Somebody else uses the instrument | The run does not start; `--wait <seconds>` waits for it |

### Structure of a Fixture

Each file in `fixtures/` has three parts:

| Part | Example | Purpose |
|---|---|---|
| **`FIXTURE_META`** | `"interfaces": ["USB-UART"]`, `"modes": {"hil": {"enabled": False}}` | What it combines, and which modes exist. It is read without starting the test |
| **Data class** | `Fixture001(uart, saleae, mode)` | What the test gets |
| **Fixture function** | `fixture_001(request)` | Creates, connects, hands over, and releases |

The function of `FIXTURE-001` gives the UART to the logic analyzer, so the analyzer measures the data that the test sends:

| Step | Code | Purpose |
|---|---|---|
| Select | `effective_fixture_mode(request)` | `mock` or `hil` |
| Create | `uart = MockUARTInterface()` | The interface |
| **Combine** | `MockSaleaeController(uart)` | The instrument measures this interface |
| Connect | `with connected(uart, saleae):` | In this order |
| Hand over | `yield Fixture001(...)` | The test runs here |
| Release | End of `with` | In reverse order, also after a failure |

??? example "fixture_001_uart_saleae.py"

    ```python
    --8<-- "mcp/pytest/fixtures/fixture_001_uart_saleae.py"
    ```

??? example "test_fixture_001_uart_timing.py"

    ```python
    --8<-- "mcp/pytest/test_cases/test_fixture_001_uart_timing.py"
    ```

### The Largest Fixture

`FIXTURE-010` connects four interfaces and three instruments for one test, `CT-SYSTEM-001`:

```mermaid
flowchart LR
    TEST["Test case <br/> CT-SYSTEM-001"] --> FIX["FIXTURE-010"]
    subgraph IF["Test Interface"]
        UART["USB-UART"]
        USB["USB"]
        NET["Network"]
        JTAG["USB-JTAG"]
    end
    subgraph EQ["Test Equipment"]
        SAL["Saleae"]
        DIG["Digilent"]
        FPGA["FPGA"]
    end
    FIX --> UART & USB & NET & JTAG & FPGA
    UART -->|bit timing| SAL
    USB -->|bus voltage| DIG

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class TEST entry
    class FIX focus
    class UART,USB,NET,JTAG result
    class SAL,DIG,FPGA mcp
    style IF fill:#2f9e4411,stroke:#2f9e44,stroke-dasharray:5 5
    style EQ fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
```

The test itself stays short, because it only uses `fixture_010.uart`, `fixture_010.saleae`, and so on.

??? example "fixture_010_full_system.py"

    ```python
    --8<-- "mcp/pytest/fixtures/fixture_010_full_system.py"
    ```

## Test Tools and Profiler in a Fixture

<br/>

[Test Tools](test-tools.md) and the [Profiler](profiler.md) are parts of a fixture like an instrument: they start **before** the test and stop **after** it. So one test gives the result **and** what is needed to explain it.

```mermaid
flowchart LR
    subgraph SET["FIXTURE: one set"]
        direction LR
        START["1. Start <br/> tcpdump, perf"] --> CON["2. Connect <br/> network"]
        CON --> TEST["3. TEST CASE"]
        TEST --> DIS["4. Disconnect <br/> network"]
        DIS --> STOP["5. Stop <br/> perf, tcpdump"]
    end
    STOP --> OUT["Result, packets, <br/> and hot functions"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class START,STOP mcp
    class CON,DIS entry
    class TEST focus
    class OUT result
    style SET fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

The fixture names them, and connects them **first**, so that they also record the start of the others:

```python
FIXTURE_META = {
    "fixture_id": "FIXTURE-014",
    "interfaces": ["Network"],
    "equipments": [],
    "tools": ["tcpdump"],
    "profilers": ["perf"],
    ...
}

with connected(tcpdump, perf, network):
    yield Fixture014(network=network, tcpdump=tcpdump, perf=perf, mode=mode)
```

| Kind | Tools | How the fixture uses them |
|---|---|---|
| **Record beside the test** | `tcpdump`, `usbmon`, `ftrace`, `vmstat` | Start and stop around the test |
| **Watch a running program** | `perf`, `strace`, `gdb` | Attach to the program under test |
| Start the program themselves | `memcheck`, `helgrind`, `massif`, `ltrace`, `time` | The test starts its program through them: `fixture.memcheck.run([...])` |

| In a fixture | In a pipeline step with `--with` |
|---|---|
| **The test itself can check it**, for example "exactly 10 packets" | Only the report shows it |
| Belongs to one Test ID, and also works when it is repeated or started from an issue | Belongs to one step |
| Written once in the fixture | One word before any command |

### Ready Today

| Part | In | Shows |
|---|---|---|
| **Firmware profiler** | `FIXTURE-018` | In which functions the **target board** spends its time, through JTAG |
| `strace` | `FIXTURE-019` | What the test asks the kernel for, such as each `write` to the UART |
| `vmstat` | `FIXTURE-019` | How busy the server is meanwhile |
| **Backtrace** | `FIXTURE-020` | The functions that led to a crash of an ESP32 |
| `perf` | `FIXTURE-014`, `FIXTURE-019` | Which functions of the test need the CPU |
| `tcpdump` | `FIXTURE-014` | The packets between the server and the board |
| **`memcheck`, `helgrind`, `gdb`, `ltrace`** | `FIXTURE-021` | Mistakes of a C program that talks to the board: a leak, a race, and a crash are made on purpose and found |
| **`massif`, `time`** | `FIXTURE-021` | Memory and time of the same program |
| **`cocotb`, Icarus Verilog** | `FIXTURE-022` | Every signal inside the logic of an FPGA, without a board |
| **`ngspice`, `gerbv`** | `FIXTURE-024` | The circuit and the factory files of a board that does not exist yet |
| **KiCad** | `FIXTURE-025` | The same from the circuit diagram to the files for the factory |
| **FastHenry, FastCap, openEMS** | `FIXTURE-035`, `FIXTURE-038` | What the tracks themselves do: impedance and overshoot |
| **GNU Radio, Xyce** | `FIXTURE-036`, `FIXTURE-037` | Frequencies of a signal, and very large circuits |
| `usbmon`, `ftrace` | - | **Planned**: they need an administrator, and WSL has no `usbmon` |

!!! tip "One tool at a time"
    Tools also measure each other. So in `FIXTURE-019`, each test starts only the one that it needs.

In `mock` mode, a tool returns prepared data, so the test also runs without the tool and its permissions.

!!! warning "A tool changes the time"
    `strace`, `memcheck`, and similar tools slow a program down. Do not combine them with an instrument that measures its timing.

## Add Your Own

<br/>

### A Test Without a Fixture

With a single function there is nothing to combine. Name the part in the marker instead of `fixture_id`, and call the file `test_<name>.py`:

```python
@pytest.mark.ct(
    test_id="CT-PROFILE-007",
    category="timing",
    profiler="iperf3",
    fixture_mode="mock",
    description="Measure with iperf3 how fast TCP is inside the server",
)
def test_tcp(iperf, ct_result): ...
```

| Field | For |
|---|---|
| `interface` | One [Test Interface](test-interface.md) |
| `equipment` | One [instrument](test-equipment.md) |
| `tool` | One [Test Tool](test-tools.md) |
| `profiler` | One [Profiler](profiler.md) |

The name of the argument gives you the part, already connected. These are ready in `mcp/pytest/single_parts.py`:

| Marker | Argument | hil |
|---|---|---|
| `interface="USB-UART"` | `uart` | **Yes** |
| `interface="USB-JTAG"` | `processor` | **Yes** |
| `interface="USB-JTAG chain"` | `chip` | **Yes** |
| `equipment="Digilent"` | `digilent` | **Yes** |
| `equipment="FT2232H"` | `ftdi` | **Yes** |
| `equipment="Saleae"` | `saleae` | **Yes** |
| `equipment="Thermal Camera"` | `camera` | Not yet |
| `interface="Network"` | `network` | Not yet |
| `profiler="iperf3"` | `iperf` | Not yet |
| `profiler="systemd-analyze"` | - | Not yet |

Everything else is the same: Test ID, `mock` and `hil`, results, repeating, and issues.

### A Test With a Fixture

`FIXTURE_META` names what is combined. With `functions`, each name can tell which of its functions are used; without it, it counts as one. A fixture with fewer than two is refused, and no test starts:

```python
"interfaces": [],
"equipments": ["Digilent"],
"functions": {"Digilent": ["Wave Generator", "Oscilloscope"]},
```

1. Create `fixtures/fixture_<number>_<name>.py` with `FIXTURE_META` and the fixture `fixture_<number>`.
2. Create `test_cases/test_fixture_<number>_<name>.py` with the marker `ct` and a new Test ID.
3. Run it without hardware: `lnxdev-board-test run CT-NAME-001`.
4. For `hil`, name its instruments in `[uses_hil]` of `tests.toml`, so that a run locks them.
5. In this repository, run `python scripts/list_tests.py`. It updates these pages and the form for GitHub issues.

!!! warning "Same number everywhere"
    The file, `FIXTURE_META`, the fixture, and the test need the same number. Otherwise no test starts, and the message names the file.
