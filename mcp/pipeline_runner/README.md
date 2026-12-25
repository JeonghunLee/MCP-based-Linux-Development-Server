# Pipelines

One TOML file for each pipeline. The name of the file is the name of the pipeline, for example `board-a.toml` for the
board `board-a` in `devices.toml`. Run it with `linux-dev-pipeline run board-a`.

On a server, this folder has only the pipelines. In the repository, it also has the Python source that runs them.

## Rules

You decide what a pipeline does and how many there are. Only these rules apply:

1. One file is one pipeline, and its name is the name of the file.
2. Use only the stages that you need. They always run in this order: `[build]`, `[deploy]`, `[test]`.
3. The steps of a stage run from top to bottom. The first failure ends the run.
4. `[check]` runs only after a failure, and only measures and reads.
5. `device` names a board in `devices.toml`. Without a board, leave it out.
6. A pipeline for a real board needs the approval of the user before it runs.

| Purpose | Stages |
|---|---|
| CI: only build | `[build]` |
| CI / CD | `[build]`, `[deploy]` |
| CI / CD / CT | `[build]`, `[deploy]`, `[test]` |
| CT: only test | `[test]` |

With `firmware`, the built-in step `flash` is added to `[deploy]`. For CT with the firmware that is already on a real
board, leave `firmware` out.

## Example

A real board: power on reset, then a command on its console. The `check` steps run only after a failure.

```toml
directory = "{project}"
device = "board-a"

[test]
boot = { power = "cycle", expect = "login:", timeout_seconds = 60 }
login = { send = "root\n", expect = "# " }
memory = { uart_command = ["cat", "/proc/meminfo"], values = { MemAvailable = { min = 100000 } } }

[check]
supply = { power = "measure" }
```
