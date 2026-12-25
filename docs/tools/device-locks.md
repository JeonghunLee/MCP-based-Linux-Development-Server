# Device Locks

<br/>

!!! abstract "Device Locks"
    A lock gives **one job at a time** exclusive use of a board or instrument. The Sub Agent locks the device for the work that it gets.
    An agent locks it only to work on the device itself. Terminal commands can share the same lock through `flock`.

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

1. Copy the example configuration on the Linux development server.

    ```bash
    mkdir -p ~/.config/linux-dev-mcp
    cp configs/devices.example.toml ~/.config/linux-dev-mcp/devices.toml
    ```

2. List your devices. Changes apply to the next tool call.

    ```toml
    lock_dir = "/tmp"

    [devices.board-a]
    description = "Example target board"
    ```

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
| Disconnect | The lock ends when the agent's connection closes |

!!! danger "Locks are cooperative"
    A lock does not stop programs that access the device without locking it.

## Use from a Terminal

<br/>

The lock is a `flock` on `<lock_dir>/<device>.lock`. With `lock_dir = "~/workspace/run"`, as in [Workspace](../workspace.md), use that folder instead of `/tmp`:

```bash
flock -w 600 /tmp/board-a.lock python -m pytest tests/hil
```

!!! warning "Do not combine both"
    While an agent holds the lock through MCP, its own `flock` command for the same device waits for that lock.

!!! note "Several Linux accounts"
    Set `lock_dir` to a directory that all of them can write to, instead of `/tmp`.

!!! info "Until the Main MCP always runs"
    The lock files are temporary. In the planned [System Architecture](../architecture.md), every job and every pipeline registers with the Main MCP, which gives each device to one of them at a time.

!!! success "Next"
    Try the lock without hardware on the [Virtual Board](virtual-board.md).
