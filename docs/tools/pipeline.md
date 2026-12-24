# Pipeline

<br/>

!!! abstract "Pipeline"
    Build (**CI**), deploy and flash (**CD**), and test (**CT**) with one call.
    Steps of a stage run **in parallel**, and the agent analyzes only the **errors and warnings** they report.

```mermaid
flowchart LR
    AGENT["AI Agent"] -->|run_pipeline| CI["CI <br/> Build"]
    CI --> CD["CD <br/> Deploy, then flash"]
    CD --> T1["Test Interface <br/> UART / GDB"]
    CD --> T2["Test Equipment <br/> test scripts"]
    CD --> T3["Linux debug <br/> and profiler"]
    T1 & T2 & T3 --> ISSUES["Errors and <br/> warnings"]
    ISSUES -->|get_pipeline_result| FIX["AI Agent <br/> analyzes and fixes"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT,FIX entry
    class CI,CD,T1,T2,T3 result
    class ISSUES focus
```

## Configure

<br/>

Add pipelines to `~/.config/linux-dev-mcp/devices.toml`. This one builds and tests the example firmware on a [Virtual Board](virtual-board.md):

```toml
[pipelines.hello]
directory = "~/workspace/{worktree}/examples/firmware"
device = "sim-1"
firmware = "hello.elf"

[pipelines.hello.build]
firmware = { command = ["make"] }

[pipelines.hello.test]
boot = { expect = "tick" }
echo = { send = "#", expect = "#" }
print = { gdb = ["break print", "continue", "bt"], expect = "print" }
hot-spots = { profile_seconds = 3 }
```

| Setting | Meaning |
|---|---|
| **`directory`** | Where the commands run; `run_pipeline` replaces `{worktree}` with the name it is given, such as `project-claude` |
| `device` | The board under test; the agent locks it first |
| `firmware` | ELF file that is flashed after the `deploy` steps |
| `build`, `deploy`, `test` | Named steps of the stage |

| Step | Stage | Passes when |
|---|---|---|
| `command` | Any | The command exits with 0 |
| `expect` | Test | The text appears on the UART |
| `send` with `expect` | Test | The text appears after sending |
| `gdb`, optionally with `expect` | Test | GDB finishes and its output contains the text |
| `profile_seconds` | Test | The firmware could be sampled (virtual boards only) |

Every step can set `timeout_seconds`. The default is 600 for commands and 10 for the others.

!!! example "Test equipment and Linux tools"
    Use a `command` for a pytest suite that controls equipment, or for `perf` and `gdb` on Linux:

    ```toml
    [pipelines.board.deploy]
    flash = { command = ["openocd", "-f", "board.cfg", "-c", "program app.elf verify reset exit"] }

    [pipelines.board.test]
    power = { command = [".venv/bin/python", "-m", "pytest", "tests/power"] }
    cpu = { command = ["perf", "stat", "./build/benchmark"] }
    ```

    A real board is flashed by a `deploy` command, so leave out `firmware`.

## Run and Analyze

<br/>

!!! example "Prompt"
    Lock sim-1, run the hello pipeline in project-claude, and fix the errors and warnings it reports.

| Behavior | Detail |
|---|---|
| Background | `run_pipeline` returns at once, so the agent can work on something else |
| Parallel | Steps of a stage run together; so do pipelines in different worktrees and on different devices |
| Failure | Later stages are skipped |
| `issues` | Lines of the logs that look like errors or warnings, errors first |
| `log` | Path of the full log of a step, for example for the [Local LLM](local-llm.md) |
| Crash | If a test fails and the virtual board has crashed, the crash dump is added |
| End | Commands stop when the agent disconnects |

!!! tip "Keep the results"
    Set `artifacts_dir = "~/workspace/artifacts"` at the top of the file. Logs and reports are then kept in the shared [Workspace](../workspace.md) by kind, where other agents can read them.
    Without it, they are deleted when the agent disconnects.

!!! note "Steps that share the processor"
    GDB and profiling steps for the same device take turns, and GDB pauses the firmware. Give UART steps enough time.

!!! warning "Issues are found by keywords"
    Words such as `error`, `fault`, and `warning` mark a line. A step passes or fails by its result, not by its issues.

!!! danger "Pipelines can change real devices"
    On real hardware, agents must ask for approval before `run_pipeline`. Do not use `flock` for the same device inside a step: it would wait for the agent's own lock.

!!! success "Next"
    Repeat a pipeline from a GitHub issue with [Repeat Tests](repeat-tests.md). Explain a crash with [Crash Analysis](crash-analysis.md), or look closer with [Serial and GDB](serial-and-gdb.md) and [Profiling](profiling.md).
