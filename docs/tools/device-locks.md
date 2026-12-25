# Device Locks

<br/>

!!! abstract "Device Locks"
    A lock gives **one job at a time** exclusive use of a board or instrument. The Sub Agent locks the device for the work that it gets.
    An agent locks it only to work on the device itself. The **Main MCP**, which always runs, gives each device to one process at a time.

## What Needs a Lock

<br/>

Only **hardware** needs a lock: mostly the **target board**, and the instruments. Everything else is protected by its [queue](main-mcp.md#queues-and-time-estimates), and a pipeline locks by itself.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    A["AI Agent"]
    subgraph Own["LOCK: you work on the hardware yourself"]
        L["lock_device"] --> B["Target Board MCP <br/> Debug MCP <br/> Equipment MCP"] --> U["unlock_device"]
    end
    subgraph Auto["NO LOCK BY YOU: the pipeline does it"]
        P["Pipeline, delegate_work"] --> S["Board and instruments <br/> status: pipeline"] --> E["Free after the last run"]
    end
    subgraph Queue["NO LOCK: the queue is enough"]
        Q@{ shape: das, label: "Request <br/> FIFO" }
        Q --> M["Build MCP, Profiling MCP <br/> Local LLM MCP"]
    end
    A ==>|"debug a board"| L
    A -->|"known steps"| P
    A -->|"single job"| Q

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class A entry
    class L focus
    class P,Q,M mcp
    class B,S target
    class U,E result
    style Own fill:#e6498011,stroke:#e64980,stroke-width:3px
    style Auto fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style Queue fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

| Sub MCP | Lock it yourself? | Why |
|---|---|---|
| **[Target Board MCP](sub-mcp.md#target-board-mcp)**, Debug MCP | **Yes**, for single tools such as `flash_firmware`, `read_uart_log`, or `run_gdb` | Several calls belong together, and nobody may flash the board between them |
| Equipment MCP | **Yes**, for single measurements | An instrument has one connection and one setting at a time |
| Build MCP, Profiling MCP, Local LLM MCP | No | Each job is complete in itself, so the queue puts them one after another |
| Git, GitHub MCP | No | They use no hardware |
| **Any of them in a pipeline** | **No** | The run locks its board and instruments, and `get_mcp_status` shows `pipeline` with the name of the run |

!!! warning "One exception: the tool run_pipeline"
    `linux-dev-pipeline` and `delegate_work` lock the board themselves. If an agent starts a pipeline with the MCP tool `run_pipeline`, it has to lock the board first.

`profile_firmware` belongs to the Profiling MCP but runs on a board, so it needs the lock of the board.

### Why a Queue Is Not Enough for a Board

A queue only puts **single calls** in order. To debug, an agent flashes the board, sets a breakpoint, and reads a register: three calls, with time to think in between. With only a queue, the flash of another agent could come between them, and the register would belong to other firmware. The lock keeps the board for the whole time.

### The Status Pipeline

While a pipeline runs, its Sub MCPs show `pipeline`, so everyone sees that the board is in use and by which run. The status **shows** it; the lock behind it **prevents** that somebody else gets the board. A `lock_device` meanwhile fails at once and names the run.

## How a Device Is Given Out

<br/>

```mermaid
flowchart LR
    A["AI Agent <br/> delegates work"] -->|delegate_work| S["Sub Agent, <br/> pipeline"]
    B["AI Agent <br/> debugs itself"] -->|lock_device| L{"board-a <br/> free?"}
    S -->|locks it| L
    L -->|yes| H["Uses the board"]
    L -->|"no, may wait"| W["Waits for its turn"]
    L -->|"no, lock_device"| F["Fails at once <br/> and names the holder"]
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
