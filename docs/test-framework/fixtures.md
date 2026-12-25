# Fixtures

<br/>

!!! abstract "Fixtures"
    A fixture combines the interface to the target board, the instruments, and the mode into **one ready-to-use set**.
    A test asks for one fixture and gets everything connected. It is disconnected afterwards, also after a failure.

```mermaid
flowchart LR
    IF["Test Interface <br/> talks to the board"] --> FIX
    EQ["Test Equipment <br/> measures the board"] --> FIX
    MODE["Mode <br/> mock or hil"] --> FIX
    FIX["FIXTURE <br/> one set"] --> TEST["Test case <br/> uses the set"]
    TEST --> RES["Result"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class IF,EQ,MODE entry
    class FIX focus
    class TEST mcp
    class RES result
```

## Available Fixtures

<br/>

<!-- fixtures -->

| Fixture | Combines | hil | Tests |
|---|---|---|---|
| `FIXTURE-001` | UART + Saleae | Not yet | `CT-UART-001` |
| `FIXTURE-002` | USB + Digilent | Not yet | `CT-USB-001` |
| `FIXTURE-003` | Network | Not yet | `CT-NETWORK-001` |
| `FIXTURE-004` | JTAG + FPGA | Not yet | `CT-FPGA-001` |
| `FIXTURE-005` | Power Supply + Saleae + SCPI | **Yes** | `CT-BENCH-001` to `005` |
| `FIXTURE-007` | UART + USB + Saleae + Digilent | Not yet | `CT-BRIDGE-001` |
| `FIXTURE-008` | USB + Network + Digilent | Not yet | `CT-GATEWAY-001` |
| `FIXTURE-009` | UART + FPGA + Saleae | Not yet | `CT-SOFTCORE-001` |
| `FIXTURE-010` | UART + USB + Network + JTAG + FPGA + Saleae + Digilent | Not yet | `CT-SYSTEM-001` |
| `FIXTURE-011` | Digilent | **Yes** | `CT-DIGILENT-001` to `028` |
| `FIXTURE-012` | FT2232H | **Yes** | `CT-FTDI-001` to `016` |
| `FIXTURE-013` | Thermal Camera | Not yet | `CT-THERMAL-001` to `005` |

<!-- /fixtures -->

## How It Works

<br/>

`FIXTURE-001` gives the UART to the logic analyzer, so the analyzer measures the data that the test sends.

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

## Add Your Own

<br/>

1. Create `fixtures/fixture_<number>_<name>.py` with `FIXTURE_META` and the fixture `fixture_<number>`.
2. Create `test_cases/test_fixture_<number>_<name>.py` with the marker `ct` and a new Test ID.
3. Run it without hardware: `linux-dev-board-test run CT-NAME-001`.
4. For `hil`, name its instruments in `[uses_hil]` of `tests.toml`, so that a run locks them.
5. In this repository, run `python scripts/list_tests.py`. It updates these pages and the form for GitHub issues.

!!! warning "Same number everywhere"
    The file, `FIXTURE_META`, the fixture, and the test need the same number. Otherwise no test starts, and the message names the file.
