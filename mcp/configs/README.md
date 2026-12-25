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
| `pytest.test_equipments.toml` | Test equipment: `[equipment.scope-1]`, such as power supplies and the Analog Discovery | connect an instrument |
| `server.toml` | Folders, the local LLM, GitHub, and repeated tests | change the server |

The files in the repository work as they are, with the virtual board `sim-1`. The installation copies them to
`~/workspace/mcp/configs/` on the server, only if they do not exist there, so an update never changes your settings.

## Rules

- `pytest.test_equipments.toml` has the name of the folder that uses it: `mcp/pytest/test_equipments/`.
- A name is used only once, for boards and equipment together. Pipelines, tests, and locks use the same name.
- Changes apply to the next call. Only for `lock_dir`, restart the Main MCP: `systemctl --user restart linux-dev-main`.
- Describe your boards and equipment only on the server. The files in the repository are public. Never write tokens or
  passwords into any of them. The GitHub token has its own file,
  `~/.config/linux-dev-mcp/github-token`.
