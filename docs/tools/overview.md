# Tool Overview

<br/>

!!! abstract "Tool Overview"
    The tools that agents can call today. Before an agent works on a device itself, it needs the [lock](device-locks.md). Delegated work locks the device on its own.

```mermaid
flowchart LR
    LIST["get_devices"] --> LOCK["lock_device"]
    LOCK --> FLASH["flash_firmware"]
    FLASH --> UART["read_uart_log"]
    UART --> OK{"Works?"}
    OK -->|yes| UNLOCK["unlock_device"]
    OK -->|no| DUMP["get_crash_dump"]
    DUMP -->|fix and rebuild| FLASH

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class LIST,LOCK entry
    class FLASH,UART,UNLOCK result
    class DUMP focus
```

## Tools

<br/>

| Group | Tool | Purpose | Needs lock |
|---|---|---|---|
| System | `get_system_info` | OS, kernel, CPU, memory, root disk, and uptime | No |
| System | `get_job_status` | What runs now for all agents: pipelines with their current step and the expected end, and devices in use | No |
| System | `get_mcp_status` | Which areas are free: build, profiling, debug, the local LLM, and each board and instrument | No |
| Device | `get_devices` | Shared devices and who has locked them | No |
| Device | `lock_device` | Lock a device for exclusive use, or extend the lock | No |
| Device | `unlock_device` | Release a device; a virtual board stops | Yes |
| Target | `flash_firmware` | Load an ELF file onto a device and start it | Yes |
| Target | `reset_target` | Reset a device and restart its firmware | Yes |
| Target | `read_uart_log` | UART output since the last flash or reset, or since a serial port was locked | Yes |
| Target | `write_uart` | Send text over the UART | Yes |
| Debug | `read_register` | A core register, peripheral register, or memory word | Yes |
| Debug | `get_crash_dump` | Fault type, cause, failing instruction, registers, and stack | Yes |
| Debug | `run_gdb` | Run GDB commands such as breakpoints and backtraces | Yes |
| Profiling | `profile_firmware` | Functions in which firmware spends its time | Yes |
| Profiling | `get_cpu_profile` | Functions in which a Linux process spends its CPU time | No |
| Profiling | `get_memory_usage` | Linux processes that use the most memory | No |
| Pipeline | `get_pipelines` | Configured pipelines and their steps | No |
| Pipeline | `run_pipeline` | Build, deploy, flash, and test in the background, one step after another | If it uses a device |
| Pipeline | `get_pipeline_result` | State of a run, with the errors and warnings of each step | No |
| Pipeline | `stop_pipeline` | Stop a run of this connection; deploying and flashing are finished first | No |
| Local LLM | `get_local_llm` | Configured model and installed models | No |
| Local LLM | `ask_local_llm` | Start an easy task; the answer is returned or written to a file | No |
| Local LLM | `get_local_llm_result` | Collect the answers of a started job | No |
| Local LLM | `delegate_work` | Run a pipeline, summarize its logs, commit, and push | No, it locks the device itself |
| Local LLM | `get_delegated_work` | Result of the delegated work | No |
| Local LLM | `collect_logs` | Collect and check UART logs and files from `/proc` and `/sys` | No, except for the log so far |
| Local LLM | `get_local_llm_jobs` | The shared queue and the finished jobs of all agents | No |
| Local LLM | `get_local_llm_report` | Report of one job: who, when, request, and results | No |

!!! info "Status of the Sub MCPs"
    | Status | Meaning in `get_mcp_status` |
    |---|---|
    | `idle` | Nothing is registered, and nothing is missing. It does not mean that the board answers |
    | **`error`** | A tool is not installed, or the serial port of a board or an instrument does not exist, for example because the cable was unplugged; the reason is shown |
    | **`pipeline`** | A pipeline run uses it, from the start of the run to its end; the run and its current step are shown |
    | `busy` | An agent or a command in a terminal holds the board or the instrument, or the local LLM has jobs |

    Single calls such as `run_gdb` show only as a busy board. Git is not included yet. A device without any connection in `devices.toml` counts as an instrument.

!!! info "Real and virtual boards"
    `read_uart_log`, `write_uart`, and `run_gdb` work on both. The other Target and Debug tools and `profile_firmware` need a [Virtual Board](virtual-board.md).

!!! danger "Tools that change device state"
    `flash_firmware` and `reset_target` replace or restart the running firmware.
    `write_uart` can run commands on the board, and `run_gdb` can stop it and write to its memory.
    `run_pipeline` and `delegate_work` can do all of this.
    On real hardware, agents must ask for approval first.

!!! note "Reading can have side effects"
    Some peripheral registers change when `read_register` reads them, for example flags that clear on read.

!!! success "Next"
    Register your boards in [Device Locks](device-locks.md), or start without hardware on the [Virtual Board](virtual-board.md).
