# Source Structure

<br/>

!!! abstract "Source Structure"
    Where to find what in the repository, and how a tool call passes through the code.
    [Tool Overview](tools/overview.md) · [System Architecture](index.md)

```mermaid
flowchart LR
    AGENT["AI Agent"] -->|MCP| SERVER["server.py <br/> all MCP tools"]
    SERVER --> LOCKS["Devices <br/> devices, locks, uart, <br/> scpi, gdb, qemu"]
    SERVER --> PIPE["CI / CD / CT <br/> pipeline.py"]
    SERVER --> LLM["Sub Agent <br/> work_queue, work, <br/> llm_mcp, local_llm"]
    CONFIG["config.py <br/> devices.toml"] --> SERVER

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT,CONFIG entry
    class LOCKS,PIPE,LLM result
    class SERVER focus
```

## Repository

<br/>

```text
MCP-based-Linux-Development-Server/
├── src/linux_dev_mcp/     # the MCP server
├── tests/                 # one test file for each part of the server
├── configs/               # example of devices.toml, service of the Main MCP
├── examples/firmware/     # small firmware for the virtual board
├── scripts/               # installation, workspace, and SSH keys
├── docs/                  # this site, with mkdocs.yml
├── .vscode/tasks.json     # VS Code Tasks
├── .github/               # CI, site and release, issue and pull request templates
├── AGENTS.md              # rules for all AI agents; CLAUDE.md loads it
└── pyproject.toml         # version, dependencies, and commands
```

## Server Modules

<br/>

All modules are in `src/linux_dev_mcp/`. **Start reading at `server.py`**: it defines every MCP tool in one short function and leaves the work to the other modules.

| Group | Module | Task |
|---|---|---|
| **Entry** | **`server.py`** | Defines the MCP tools, and locks devices for delegated work |
| | `config.py` | Reads `devices.toml` again for every call |
| Devices | **`devices.py`** | What the server and the commands do with devices: lock, flash, UART commands, power |
| **Main MCP** | **`main_mcp.py`** | The service that always runs: who uses which device and pipeline |
| | `request_queue.py` | Request and response queue of a Sub MCP; starts its process again |
| | `sub_mcp.py` | Both ends of the queues: the loop of a Sub MCP, and how a client asks it |
| | `area_mcp.py` | The Build MCP and the Profiling MCP: single jobs without a board |
| | `board_mcp.py` | The Target Board MCP and the Equipment MCP: single jobs of one reserved device |
| | `ssh.py` | Commands on the Linux of a board |
| | `build_state.py` | Tells whether the source has changed since the last run |
| | `mcp_status.py` | Status of each Sub MCP: free, busy, or used by a pipeline |
| | `locks.py` | Connects a process with the Main MCP and keeps its device locks |
| | `uart.py` | Collects UART output of a serial port or virtual board |
| | `usb.py` | Tells apart FTDI chips and other USB adapters without opening them |
| | `scpi.py` | Controls power supplies |
| | `digilent.py` | Measures with a Digilent device; it has no functions for outputs |
| | `gdb.py` | Runs a limited set of GDB commands |
| | `qemu.py` | Virtual Cortex-M3 board |
| | `elf.py` | Checks firmware files and finds function names |
| | `cortex_m.py` | Explains the fault registers after a crash |
| Linux | `system.py` | CPU, memory, and system information |
| | `profiler.py` | CPU and memory use of processes |
| CI / CD / CT | `pipeline.py` | Runs build, deploy, flash, and test, and finds errors and warnings |
| | `pipeline_cli.py` | Runs pipelines without MCP |
| | `results.py` | Failure rates, and the result folder of each job |
| Sub Agent | `work_queue.py` | The jobs of all agents and their reports |
| | `llm_mcp.py` | The Local LLM MCP: takes requests from the Main MCP and returns the responses |
| | `work.py` | Delegated work: repeats, failure rate, summary, commit, push |
| | `local_llm.py` | Talks to Ollama; the model gets and returns only text |
| | `pull_request.py` | Writes pull requests |
| | `issues.py` | Repeats pipelines for labeled GitHub issues |

## Commands

<br/>

`pyproject.toml` installs five commands into `.venv/bin`.

| Command | Module | Started by |
|---|---|---|
| **`linux-dev-mcp`** | `server.py` | The AI agent, one process for each connection |
| **`linux-dev-pipeline`** | `pipeline_cli.py` | An agent, you, cron, or GitHub Actions, see [Pipeline](tools/pipeline.md) |
| **`linux-dev-main`** | `main_mcp.py` | `systemd`, always running; you, for `status` and `use` |
| `linux-dev-mcp-pr` | `pull_request.py` | An agent or you, see [Local LLM](tools/local-llm.md) |
| `linux-dev-mcp-issues` | `issues.py` | cron, see [Repeat Tests](tools/repeat-tests.md) |

## Example: Delegated Work

<br/>

What happens when an agent calls `delegate_work`:

1. `server.py` records the request in `work_queue.py`. The agent is free again.
2. `locks.py` gets the device from the Main MCP, as soon as no other job uses it.
3. `pipeline.py` builds, flashes, and tests, as often as requested.
4. `work.py` calculates the failure rate, and `local_llm.py` lets the model summarize the errors and warnings when its turn in the queue comes.
5. `work.py` commits and pushes, if the agent asked for it and every run passed.
6. `work_queue.py` keeps every result with its time for the report.

!!! info "State between processes"
    Every connection has its own server process. They share the Main MCP, which also has the queues, and files: the job records in `lock_dir` and the results in `result_dir`.

## Add an MCP Tool

<br/>

1. Write the work in the module that fits. Raise `ToolError` for problems that the agent should read.
2. Add a short function with `@mcp.tool` in `server.py`. Its docstring tells the agents when to use it.
3. Test it in `tests/`.
4. Add it to `README.md` and the [Tool Overview](tools/overview.md).

!!! warning "Never print to stdout"
    STDIO carries the MCP messages, so a `print` in the server breaks the connection.

!!! success "Next"
    Run the tests with the Task `Test: Pytest`, or see every tool in the [Tool Overview](tools/overview.md).
