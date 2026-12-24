# Serial and GDB

<br/>

!!! abstract "Serial and GDB"
    Talk to a board over its **serial port** and inspect its firmware with **GDB**.
    The same tools work on real boards and on the [Virtual Board](virtual-board.md).

```mermaid
flowchart LR
    AGENT["AI Agent"] -->|write_uart <br/> read_uart_log| UART["Serial port"]
    AGENT -->|run_gdb| GDB["GDB server <br/> OpenOCD"]
    UART --> BOARD["Board"]
    GDB -->|JTAG / SWD| BOARD

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT entry
    class UART,GDB result
    class BOARD focus
```

## Set Up a Real Board

<br/>

1. Install GDB and allow your account to open serial ports. Log in again afterwards.

    ```bash
    sudo apt install gdb-multiarch
    sudo usermod -aG dialout "$USER"
    ```

2. Add the connections to `~/.config/linux-dev-mcp/devices.toml`. Both are optional.

    ```toml
    [devices.board-a]
    description = "Example target board"
    serial = "/dev/ttyUSB0"
    baudrate = 115200
    gdb = "localhost:3333"
    ```

3. For `run_gdb`, start a GDB server such as OpenOCD for the board. The MCP server does not start it.

!!! note "Virtual boards need no settings"
    Their UART and GDB connections are built in.

## Serial Port

<br/>

| Step | Behavior |
|---|---|
| `lock_device` | Opens the port and starts to log; fails if another program uses the port |
| `write_uart` | Sends the text as is, so end a command with `\n` or `\r` |
| `read_uart_log` | Returns the last 32 KiB; `wait_for` waits for a text such as a prompt |
| `unlock_device` | Closes the port and drops the log |

!!! example "Prompt"
    Lock board-a, send "version" over UART, and show the reply.

## GDB

<br/>

`run_gdb` attaches, runs a list of commands, removes its breakpoints, and lets the firmware continue.

!!! example "Prompt"
    On sim-1, stop hello.elf in the function print and show the backtrace and registers.

| Group | Allowed commands |
|---|---|
| Inspect | `backtrace`, `frame`, `info`, `list`, `disassemble`, `x`, `print`, `ptype`, `whatis` |
| Breakpoints | `break`, `tbreak`, `hbreak`, `watch`, `rwatch`, `awatch`, `delete` |
| Run | `continue`, `step`, `next`, `stepi`, `nexti`, `finish`, `until`, `advance` |

Other commands are refused, because GDB can also run programs and write files on the server.

!!! danger "GDB can change a device"
    The board stops while GDB is attached, and `print` can write to memory.
    On real hardware, agents must ask for approval first.

!!! success "Next"
    See where the time goes with [Profiling](profiling.md), or explain a fault with [Crash Analysis](crash-analysis.md).
