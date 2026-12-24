# Device Locks

<br/>

!!! abstract "Device Locks"
    A lock gives **one agent at a time** exclusive use of a board or instrument.
    Terminal commands can share the same lock through `flock`.

```mermaid
flowchart LR
    A["Agent A"] -->|lock_device| L{"board-a <br/> free?"}
    B["Agent B"] -->|lock_device| L
    L -->|yes| H["Holds the lock"]
    L -->|no| F["Fails at once <br/> and names the holder"]
    H --> R["Released: unlock, timeout, <br/> or connection closed"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A,B entry
    class F,R result
    class H focus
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

## Lock Rules

<br/>

| Rule | Behavior |
|---|---|
| One holder | Other requests fail at once and report who holds the device, why, and until when |
| Owner only | Only the connection that locked a device can unlock it |
| Timeout | 30 minutes by default, 24 hours at most; call `lock_device` again to extend it |
| Disconnect | The lock ends when the agent's connection closes |

!!! danger "Locks are cooperative"
    A lock does not stop programs that access the device without locking it.

## Use from a Terminal

<br/>

The lock is a `flock` on `<lock_dir>/<device>.lock`:

```bash
flock -w 600 /tmp/board-a.lock python -m pytest tests/hil
```

!!! warning "Do not combine both"
    While an agent holds the lock through MCP, its own `flock` command for the same device waits for that lock.

!!! note "Several Linux accounts"
    Set `lock_dir` to a directory that all of them can write to, instead of `/tmp`.

!!! success "Next"
    Try the lock without hardware on the [Virtual Board](virtual-board.md).
