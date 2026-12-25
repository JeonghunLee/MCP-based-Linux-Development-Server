# Pipelines

One TOML file for each pipeline. The name of the file is the name of the pipeline, for example `board-a.toml` for the
board `board-a` in `devices.toml`. Run it with `linux-dev-pipeline run board-a`.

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
