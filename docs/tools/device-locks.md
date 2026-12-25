# Device Locks

<br/>

!!! abstract "Device Locks"
    A lock gives **one job at a time** exclusive use of a board or instrument. The Sub Agent locks the device for the work that it gets.
    An agent locks it only to work on the device itself. The **Main MCP**, which always runs, gives each device to one process at a time.

```mermaid
flowchart LR
    A["AI Agent <br/> delegates work"] -->|delegate_work| S["Sub Agent"]
    B["AI Agent <br/> debugs itself"] -->|lock_device| L{"board-a <br/> free?"}
    S -->|locks it| L
    L -->|yes| H["Uses the board"]
    L -->|no, Sub Agent| W["Waits for its turn"]
    L -->|no, AI Agent| F["Fails at once <br/> and names the holder"]
    W --> L
    H --> R["Released"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A,B entry
    class S,W,F,R result
    class H,L focus
```

## Register Devices

<br/>

1. Open `~/workspace/mcp/configs/devices.toml`, or `pytest.test_equipments.<name>.toml` for an instrument, on the Linux development server. The [installation](../mcp-server.md#install) has created them.

2. List your devices. Changes apply to the next tool call.

    ```toml
    [devices.board-a]
    description = "Example target board"
    ```

    ```toml
    # pytest.test_equipments.power_supply.toml
    [equipment.psu-1]
    scpi = "psu.example:5025"
    ```

All settings are in two places: `mcp/configs/` for the server, the boards, and the equipment, and `mcp/pipeline_runner/` for the pipelines. The files in `~/workspace/mcp/configs/` are:

| File | Content |
|---|---|
| **`devices.toml`** | Boards; it grows with every board |
| **`pytest.test_equipments.<name>.toml`** | Test equipment, one file for each kind: `saleae`, `digilent`, `ftdi`, `power_supply`. The name is that of its folder in `mcp/pytest/test_equipments/` |
| `server.toml` | Everything else: the [names of the folders](../workspace.md#folder-names), the [local LLM](local-llm.md), and [repeated tests](repeat-tests.md) |

`linux-dev-config` finds connected USB devices and shows their entries, and `linux-dev-config --write` adds them.

An instrument can have a `usb_id`, such as `"0403:6010"`, so that `get_mcp_status` tells whether it is connected. If several have the same one, add `serial_number`. List the pins that a board drives in `input_only_pins`; `get_devices` shows them, and they must never be used as outputs.

If a board is connected through an instrument, such as the UART of an FTDI adapter, write `equipments = ["ft2232"]` at the board. Both are then one hardware: who locks one of them also has the other.

A name can be used only once. Instruments in `devices.toml`, as in older versions, still work.

!!! warning "Keep the real file private"
    It describes internal equipment, so do not commit it. Set `LINUX_DEV_MCP_CONFIG` to use another path.

## Who Locks

<br/>

| Work | Who locks | If the device is in use | Release |
|---|---|---|---|
| **`delegate_work`** | The Sub Agent | It waits for up to one hour; the report says for whom | After the last run |
| **`linux-dev-pipeline`** | The command itself, also the instruments | It ends at once, or waits with `--wait` | After the last run |
| `collect_logs` with a serial port | The Sub Agent | It waits, as above | After listening for `uart_seconds` |
| `run_pipeline`, `run_gdb`, and other device tools | The AI Agent, with `lock_device` | `lock_device` fails at once | `unlock_device` |

A pipeline locks its instruments itself in all three cases: with the command, `delegate_work`, and `run_pipeline`.

!!! tip "Keep the board after a failure"
    A virtual board stops when its lock is released. To debug it afterwards, call `lock_device` before or during the delegated work: the agent then keeps the lock.

## Lock Rules

<br/>

| Rule | Behavior |
|---|---|
| One holder | Other requests of `lock_device` fail at once and report who holds the device, why, and until when |
| Owner only | Only the connection that locked a device can unlock it |
| Timeout | For `lock_device`: 30 minutes by default, 24 hours at most; call `lock_device` again to extend it |
| Disconnect | The lock ends when the agent's connection closes, also after a crash |
| Main MCP restarts | Processes that are still running keep their devices; nobody else can take them meanwhile. The [Target Board MCPs](../target-board.md) start again, so a virtual board has to be flashed again |
| Same pipeline | It runs only once at a time in the same directory, also without a board |

!!! danger "Locks are cooperative"
    The Main MCP does not see programs that nobody has registered, such as `openocd` in a terminal. Start them as below.

## Use from a Terminal

<br/>

`linux-dev-main use` reserves a device, runs a command, and releases the device when the command has ended:

```bash
linux-dev-main use --wait 600 board-a python -m pytest tests/hil
```

| Goal | Command |
|---|---|
| **See what is in use, by whom, and which Sub MCPs are free** | `linux-dev-main status` |
| Reserve a device for one command | `linux-dev-main use board-a openocd -f board.cfg` |
| Check the service | `systemctl --user status linux-dev-main` |
| Run it without `systemd` | `linux-dev-main serve` |

!!! warning "Not for a device that you already hold"
    While an agent holds the lock through MCP, `linux-dev-main use` for the same device waits or is refused.

!!! warning "The Main MCP must run"
    Without it no device can be locked and no pipeline starts. The error message names the command that starts it.

!!! note "Several Linux accounts"
    One Main MCP serves all accounts that use the same `lock_dir`. All of them must be able to open this directory.

!!! success "Next"
    Try the lock without hardware on the [Virtual Board](virtual-board.md).
