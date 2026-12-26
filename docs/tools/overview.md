# Overview

<br/>

!!! abstract "Overview"
    An AI agent works with two kinds of tools: **MCP tools** for everything that is shared, such as boards and instruments, and **Linux native tools** for its own work on the server.
    [MCP Tools](#mcp-tools) · [Linux Native Tools](#linux-native-tools)

```mermaid
flowchart LR
    A["AI Agent"] -->|shared hardware, <br/> status| M["MCP TOOLS <br/> flash_firmware, <br/> run_test"]
    A -->|own files <br/> and programs| N["LINUX NATIVE TOOLS <br/> git, make, gdb"]
    M -->|starts them, <br/> after the lock| N2["Linux native tools <br/> openocd, perf"]
    N2 --> B["Boards and <br/> instruments"]
    N --> S["Project <br/> on the server"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A entry
    class M,N focus
    class N2,B,S result
```

| | MCP Tools | Linux Native Tools |
|---|---|---|
| **What** | Functions of this server that an agent calls | Programs of Linux that an agent or you start in a shell |
| **Use for** | Boards, instruments, the local LLM, status of all agents | Files, Git, builds, unit tests |
| Protects shared devices | **Yes**, with a [lock](device-locks.md) | No |
| Needs a shell on the server | No | Yes |
| Example | `run_test`, `get_devices` | `git status`, `make` |

## MCP Tools

<br/>

MCP (Model Context Protocol) is how an AI agent calls functions of a server. This server offers the tools below, so that several agents can share the same boards without disturbing each other. Before an agent works on a device itself, it needs the [lock](device-locks.md). Delegated work locks the device on its own.

--8<-- "README.md:mcp-work"

### Typical Order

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

### List of MCP Tools

Each tool belongs to the [Main MCP](main-mcp.md), to one [Sub MCP](sub-mcp.md), or to the [Pipeline Runner](pipeline.md). Today all of them are called through one server, `lnxdev-agent_mcp`.

| MCP | Tool | Purpose | Needs lock |
|---|---|---|---|
| **Main MCP** | `get_system_info` | OS, kernel, CPU, memory, root disk, and uptime | No |
| **Main MCP** | `get_job_status` | What runs now for all agents: pipelines with their current step and the expected end, and devices in use | No |
| **Main MCP** | `get_job_results` | Latest results of all pipelines, also of other agents, with the result folder | No |
| **Main MCP** | `get_mcp_status` | Which areas are free, and who waits for them: build, profiling, debug, the local LLM, and each board and instrument | No |
| **Main MCP** | `get_devices` | Shared devices and who has locked them | No |
| **Main MCP** | `get_usb_adapters` | FTDI chips, Digilent devices, and UART adapters on the USB, with id and serial number; opens nothing | No |
| **Main MCP** | `lock_device` | Lock a device for exclusive use, or extend the lock | No |
| **Main MCP** | `unlock_device` | Release a device; a virtual board stops | Yes |
| Build MCP | `build_project` | Run only the build steps of a pipeline, in the background; [not for one with a script](sub-mcp.md#build-mcp) | No |
| Build MCP | `get_build_status` | Result of a build, with the errors and warnings of each step | No |
| Target Board MCP | `flash_firmware` | Load an ELF file onto a device and start it | Yes |
| Target Board MCP | `reset_target` | Reset a device and restart its firmware | Yes |
| Target Board MCP | `read_uart_log` | UART output since the last flash or reset, or since a serial port was locked | Yes |
| Target Board MCP | `write_uart` | Send text over the UART | Yes |
| Target Board MCP | `get_test_list` | The [board tests](../pytest_framework.md) with their modes, and your own groups | No |
| Target Board MCP | `run_test` | Run one test or a group in the background, once or repeatedly | No, it locks the instruments itself |
| Target Board MCP | `get_test_result` | Failed runs, failure rate, and the first errors | No |
| Target Board MCP | `stop_test` | Stop the tests of `run_test` | No |
| Debug MCP | `read_register` | A core register, peripheral register, or memory word | Yes |
| Debug MCP | `get_crash_dump` | Fault type, cause, failing instruction, registers, and stack | Yes |
| Debug MCP | `run_gdb` | Run GDB commands such as breakpoints and backtraces | Yes |
| Equipment MCP | `measure_voltage` | DC voltage with a Digilent device or an SCPI power supply | Yes |
| Equipment MCP | `measure_current` | Current at the output of an SCPI power supply | Yes |
| Equipment MCP | `capture_waveform` | Record voltages with a Digilent device: limits, mean, frequency, and files as SVG, CSV, for MATLAB, and for GTKWave | Yes |
| Profiling MCP | `profile_firmware` | Functions in which firmware spends its time | Yes |
| Profiling MCP | `get_cpu_profile` | Functions in which a Linux process spends its CPU time | No |
| Profiling MCP | `get_memory_usage` | Linux processes that use the most memory | No |
| Pipeline Runner | `get_pipelines` | Configured pipelines and their steps | No |
| Pipeline Runner | `run_pipeline` | Build, deploy, flash, and test in the background, one step after another | If it uses a device |
| Pipeline Runner | `get_pipeline_result` | State of a run, with the errors and warnings of each step | No |
| Pipeline Runner | `stop_pipeline` | Stop a run of this connection; deploying and flashing are finished first | No |
| Local LLM MCP | `get_local_llm` | Configured model and installed models | No |
| Local LLM MCP | `ask_local_llm` | Start an easy task; the answer is returned or written to a file | No |
| Local LLM MCP | `get_local_llm_result` | Collect the answers of a started job | No |
| Local LLM MCP | `delegate_work` | Run a pipeline, summarize its logs, commit, and push | No, it locks the device itself |
| Local LLM MCP | `get_delegated_work` | Result of the delegated work | No |
| Local LLM MCP | `collect_logs` | Collect and check UART logs and files from `/proc` and `/sys` | No, except for the log so far |
| Local LLM MCP | `get_local_llm_jobs` | The shared queue and the finished jobs of all agents | No |
| Local LLM MCP | `get_local_llm_report` | Report of one job: who, when, request, and results | No |

!!! info "Status of the Sub MCPs"
    | Status | Meaning in `get_mcp_status` |
    |---|---|
    | `idle` | Nothing is registered, and nothing is missing. It does not mean that the board answers |
    | **`error`** | A tool is not installed, or the serial port of a board or an instrument does not exist, for example because the cable was unplugged; Ollama does not answer, or its model is not installed. The reason is shown |
    | **`pipeline`** | A pipeline run uses it, from the start of the run to its end; the run and its current step are shown |
    | `busy` | An agent or a command in a terminal holds the board or the instrument, or the Build MCP, the Profiling MCP, or the local LLM has single jobs |

    Every user is shown with its times, for example `running for 40 s, usually 1 min 40 s, about 1 min left`, and below it the jobs that wait, the next one first.

    Single calls such as `run_gdb` show only as a busy board. Git is not included yet. A device without any connection in `devices.toml` counts as an instrument.

!!! info "Real and virtual boards"
    `read_uart_log`, `write_uart`, and `run_gdb` work on both. `flash_firmware`, `reset_target`, `read_register`, `get_crash_dump` (Cortex-M), and `profile_firmware` need a [Virtual Board](virtual-board.md), or a real board with [OpenOCD](serial-and-gdb.md#openocd). On a real board, `profile_firmware` also needs the ELF file that runs on it.

!!! danger "Tools that change device state"
    `flash_firmware` and `reset_target` replace or restart the running firmware.
    `write_uart` can run commands on the board, and `run_gdb` can stop it and write to its memory.
    `run_pipeline` and `delegate_work` can do all of this.
    On real hardware, agents must ask for approval first.

!!! note "Reading can have side effects"
    Some peripheral registers change when `read_register` reads them, for example flags that clear on read.

## Linux Native Tools

<br/>

These are the usual programs of Linux. MCP is not needed for them: an agent starts them directly in the shell, which is faster and shows the whole output.

--8<-- "README.md:native-tools"

### Native Tools Behind MCP

The MCP tools use Linux native tools as well. They only add the status, the waiting line, and the report:

| Sub MCP | Starts these Linux native tools |
|---|---|
| Build MCP | `make`, `cmake`, `ninja`, `gcc` |
| Target Board MCP | `openocd`, `ssh`, `qemu-system-arm`, `qemu-system-xtensa`; pyserial for the UART |
| Debug MCP | `gdb-multiarch`, `openocd` |
| Profiling MCP | `perf`, and files in `/proc` |
| Equipment MCP | Digilent WaveForms SDK; SCPI commands for power supplies |
| Local LLM MCP | `ollama`, `git`, `gh` |

!!! warning "Do not go around the lock"
    `openocd` or a serial terminal in a shell can disturb the test of another agent. Reserve the device first: `lnxdev-main_mcp use board-a openocd ...`

!!! success "Next"
    Register your boards in [Device Locks](device-locks.md), or start without hardware on the [Virtual Board](virtual-board.md).
