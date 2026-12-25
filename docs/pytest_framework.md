# Pytest

<br/>

!!! abstract "Pytest"
    Tests of the **target board** and of its instruments. Each test has a **Test ID**, and runs without hardware (`mock`) or with it (`hil`).
    Details: [Test Interface](test-framework/test-interface.md) · [Test Equipment](test-framework/test-equipment.md) · [Test Tools](test-framework/test-tools.md) · [Profiler](test-framework/profiler.md) · [Fixtures](test-framework/fixtures.md) · [Pytest Results](tests/pytest-results.md)

## Architecture

<br/>

```mermaid
flowchart LR
    ID["Test ID <br/> CT-UART-001"] --> CASE["Test case <br/> what is checked"]
    CASE --> FIX["FIXTURE <br/> connects everything"]
    FIX --> IF["Test Interface <br/> UART, USB, JTAG, network"]
    FIX --> EQ["Test Equipment <br/> FT2232H, Digilent, Saleae"]
    FIX -.->|planned| TOOL["Test Tools, Profiler <br/> tcpdump, perf"]
    IF --> DUT["TARGET BOARD <br/> mock or real"]
    EQ -->|measures| DUT
    CASE --> RES["Result <br/> values, pictures"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class ID,CASE entry
    class FIX focus
    class IF,EQ,TOOL mcp
    class DUT target
    class RES result
```

| Layer | Folder in `mcp/pytest/` | Job |
|---|---|---|
| Test case | `test_cases/` | One scenario with its checks |
| **[Fixture](test-framework/fixtures.md)** | `fixtures/` | Selects `mock` or `hil`, connects the parts, and releases them |
| [Test Interface](test-framework/test-interface.md) | `test_interfaces/` | Talks to the target board |
| [Test Equipment](test-framework/test-equipment.md) | `test_equipments/` | Measures or controls the target board |
| [Test Tools](test-framework/test-tools.md) | `test_tools/` (planned) | Record why a test fails |
| [Profiler](test-framework/profiler.md) | `profilers/` (planned) | Measures where the time goes |
| Settings | `tests.toml` | Instruments of the `hil` tests, your own groups, time limit |

## Run a Test

<br/>

A board test is a single job of the [Target Board MCP](tools/sub-mcp.md#target-board-mcp). It builds and flashes nothing, so it can repeat a test often:

```bash
linux-dev-board-test list                                              # all tests and your own groups
linux-dev-board-test run CT-UART-001 --repeat 10                       # one test, 10 times, mock
linux-dev-board-test run "CT-FTDI-*"                                   # one group
linux-dev-board-test run smoke                                         # your own group in mcp/pytest/tests.toml
linux-dev-board-test run CT-FTDI-001 --fixture-mode hil --approved --repeat 100
```

An AI agent does the same with `run_test` and reads the result with `get_test_result`.

### Test or Pipeline

| | Board test | [Pipeline](tools/pipeline.md) |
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

## All Tests

<br/>

| Group | What it checks | Tests |
|---|---|---|
| `CT-UART-001`, `CT-USB-001`, ... | Interfaces of the target board and their combinations | [Test Interface](test-framework/test-interface.md#tests) |
| `CT-BENCH-*` | A real board with power supply, logic analyzer, and multimeter | [Bench](test-framework/test-equipment.md#bench) |
| `CT-FTDI-*` | FT2232H adapter | [FT2232H](test-framework/test-equipment.md#ft2232h) |
| `CT-DIGILENT-*` | Analog Discovery 2 | [Digilent](test-framework/test-equipment.md#digilent) |
| `CT-THERMAL-*` | Temperatures of the target board | [Thermal Camera](test-framework/test-equipment.md#thermal-camera) |

## Identifiers

<br/>

```python
@pytest.mark.ct(
    test_id="CT-UART-001",
    category="timing",
    fixture_id="FIXTURE-001",
    fixture_mode="mock",
    description="Data and bit timing of a UART",
)
def test_uart_timing(fixture_001, ct_result): ...
```

| Field | Needed | Meaning |
|---|---|---|
| **`test_id`** | Yes | Unique. It selects the test, and is its name in the results |
| `category` | Yes | `communication`, `timing`, or `functional` |
| `fixture_id` | Yes | The same number as in the names of the file and of the fixture |
| `fixture_mode` | Yes | The mode without `--fixture-mode` |
| `description` | Yes | What it checks, shown in the results |
| `outputs` | If it drives pins or a supply | What it drives; a group leaves it out in `hil`, unless the settings allow it |
| `wiring` | If it needs wires | Which ones; a group leaves it out in `hil` |

!!! success "Next"
    Run several steps in order, such as build, flash, and these tests, with a [Pipeline](tools/pipeline.md).
