# Settings

All settings of the server are in **two places**:

| Place | Settings of |
| :--- | :--- |
| **`mcp/configs/`** | The server, the boards, and the test equipment |
| **`mcp/pipeline_runner/`** | The pipelines: `pipeline_runner.toml` for all of them, and `<name>/<name>.toml` for each one |

## Files in mcp/configs/

| File | Content | Change it when you |
| :--- | :--- | :--- |
| `devices.toml` | Boards: `[devices.board-a]` with UART, GDB, SSH, and power | connect a board |
| `pytest.test_equipments.saleae.toml` | Saleae logic analyzers: `[equipment.saleae]` | connect one |
| `pytest.test_equipments.digilent.toml` | Digilent instruments, such as the Analog Discovery 2: `[equipment.digilent]` | connect one |
| `pytest.test_equipments.ftdi.toml` | FTDI adapters that are used as an instrument: `[equipment.ft2232]` | connect one |
| `pytest.test_equipments.power_supply.toml` | Power supplies: `[equipment.psu-1]` | connect one |
| `server.toml` | Folders, the local LLM, GitHub, and repeated tests | change the server |

The files in the repository work as they are, with the virtual board `sim-1`. The installation copies them to
`~/workspace/mcp/configs/` on the server, only if they do not exist there, so an update never changes your settings.

## Rules

- The name of a file for equipment is the path of its tests, with dots: `pytest.test_equipments.saleae.toml` belongs to
  `mcp/pytest/test_equipments/saleae/`. For another kind of instrument, add a file with its name; it is found by itself.
  So far only `saleae` has such tests; those of `digilent` and `ftdi` will come from AI-driven-CI-CT.
- A name is used only once, for boards and equipment together. Pipelines, tests, and locks use the same name.
- Changes apply to the next call. Only for `lock_dir`, restart the Main MCP: `systemctl --user restart linux-dev-main`.
- Describe your boards and equipment only on the server. The files in the repository are public. Never write tokens or
  passwords into any of them. The GitHub token has its own file,
  `~/.config/linux-dev-mcp/github-token`.
