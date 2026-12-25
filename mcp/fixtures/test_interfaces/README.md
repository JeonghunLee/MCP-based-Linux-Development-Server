# Test Interfaces

What connects the server with a board, for example one OpenOCD configuration for each board. The file has the name of
the board in `devices.toml`, such as `board-a.cfg`:

```tcl
source [find interface/cmsis-dap.cfg]
transport select swd
source [find target/stm32f4x.cfg]
```

Serial numbers of debug probes belong to `mcp/configs/` on the server, not into this repository.
