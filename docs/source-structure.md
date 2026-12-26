# Source Structure

<br/>

!!! abstract "Source Structure"
    Where to find what in the repository, and how a tool call passes through the code.
    [MCP Overview](tools/overview.md) · [System Architecture](index.md)

```mermaid
flowchart LR
    AGENT["AI Agent"] -->|MCP| SERVER["server.py <br/> all MCP tools"]
    SERVER --> LOCKS["Devices <br/> devices, locks, uart, <br/> scpi, gdb, qemu"]
    SERVER --> PIPE["CI / CD / CT <br/> pipeline.py"]
    SERVER --> LLM["Sub Agent <br/> work_queue, work, <br/> llm_mcp, local_llm"]
    CONFIG["config.py <br/> devices.toml, server.toml"] --> SERVER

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
├── mcp/                   # the same folders as on a server
│   ├── configs/  tools/  pytest/   # default files; configs/examples/ has complete settings for typical servers
│   ├── main_mcp/          # source of the Main MCP, with the tools
│   ├── pipeline_runner/   # the pipelines, and the source that runs them without MCP
│   ├── sub_mcp/           # source of the Sub MCPs, one folder each
│   └── unittest/          # tests of the MCPs themselves, one file for each part
├── examples/firmware/     # small firmware for the virtual board
├── scripts/               # installation, keys, and the documentation; not on the server
├── docs/                  # this site, with mkdocs.yml
├── .vscode/tasks.json     # VS Code Tasks
├── .github/               # CI, site and release, issue and pull request templates
├── AGENTS.md              # rules for all AI agents; CLAUDE.md loads it
└── pyproject.toml         # version, dependencies, and commands
```

## Server Modules

<br/>

The source is in `mcp/`, with `main_mcp/` for the Main MCP, `pipeline_runner/` for the pipelines, which are no MCP, and **one folder in `sub_mcp/` for each Sub MCP**, like the folders of the running MCPs in the [workspace](workspace.md#files-of-each-mcp). **Start reading at `server.py`**: it defines every MCP tool in one short function and leaves the work to the other modules.

| Folder | Module | Task |
|---|---|---|
| **`main_mcp/`** | **`server.py`** | Defines the MCP tools, and locks devices for delegated work |
| | `config.py` | Reads `devices.toml` and `server.toml` again for every call |
| | **`main_mcp.py`** | The service that always runs: who uses which device and pipeline |
| | `locks.py` | Connects a process with the Main MCP and keeps its device locks |
| | `request_queue.py` | Passes the jobs to the process of a Sub MCP and the answers back; starts the process again |
| | `sub_mcp.py` | Both ends of this connection: the loop of a Sub MCP, and how a client asks it |
| | `process_name.py` | The names of our processes in `ps` and `htop` |
| | `mcp_status.py` | Status of each Sub MCP: free, busy, or used by a pipeline |
| | `saved_settings.py` | Which settings may be public, and how a new installation gets them back |
| | `make_config.py` | `lnxdev-config`: writes the settings of the connected devices |
| | `checklist.py`, `check_settings.py` | `lnxdev-config --check`: which programs are installed, and whether the settings match the connected devices |
| **`pipeline_runner/`** | `pipeline.py` | Runs build, deploy, flash, and test, and finds errors and warnings |
| | `pipeline_cli.py` | Runs pipelines without MCP |
| | `script.py`, `step.py` | Run the script of a pipeline, and its command `step` |
| | `reports.py` | Reports after the last run, for example to the local LLM |
| | `server_info.py` | Describes this server for the page [Remote Server](tests/remote-server.md): version, system, programs, boards, tests, and pipelines |
| | `db_branch.py` | Publishes reports on the branches `db_result_00`, ..., see [Test Results](tests/index.md) |
| | `documents.py` | The report as one HTML or Word file |
| | `test_results.py` | Results of the single tests, also from JUnit files |
| | `results.py` | Failure rates, and the result folder of each job |
| | `issues.py` | Repeats pipelines for labeled GitHub issues |
| | `github.py` | Installs and starts the official GitHub MCP |
| | `pcb_order.py` | Price and shopping cart of a PCB manufacturer |
| `sub_mcp/boards/` | `board_mcp.py` | The Target Board MCP: single jobs of one reserved board |
| | `board_test.py`, `known_tests.py` | Single tests of `mcp/pytest`: `lnxdev-board-test`, and the list of all tests |
| | **`devices.py`** | What the server and the commands do with devices: lock, flash, UART commands, power |
| | `uart.py` | Collects UART output of a serial port or virtual board |
| | `ssh.py` | Commands on the Linux of a board |
| | `qemu.py` | Virtual boards: Cortex-M3 and ESP32 |
| `sub_mcp/build/` | `build_mcp.py` | The Build MCP: only the build steps of a pipeline |
| | `build_state.py` | Tells whether the source has changed since the last run |
| `sub_mcp/profiling/` | `profiling_mcp.py` | The Profiling MCP: single jobs without a board |
| | `profiler.py` | CPU and memory use of processes |
| | `record.py` | Runs a command while another program records, such as `tcpdump` |
| | `system.py` | CPU, memory, and system information |
| `sub_mcp/debug/` | `gdb.py` | Runs a limited set of GDB commands |
| | `esp32.py` | Finds the ESP32 tools, and joins the parts of an ESP-IDF build into one flash image |
| | `openocd.py` | Flashes, resets, and reads real boards with OpenOCD |
| | `elf.py` | Checks firmware files and finds function names |
| | `cortex_m.py` | Explains the fault registers after a crash |
| `sub_mcp/equipment/` | `equipment_mcp.py` | The Equipment MCP: measurements of one reserved instrument |
| | `scpi.py` | Controls power supplies |
| | `digilent.py` | Measures with a Digilent device; it has no functions for outputs |
| | `capture_files.py`, `capture_svg.py`, `capture_vcd.py` | Save a recorded waveform as CSV, for MATLAB, as SVG, and for GTKWave |
| | `thermal.py` | Analyzes the pictures of a thermal camera |
| | `usb.py` | Tells apart FTDI chips and other USB adapters without opening them |
| `sub_mcp/local_llm/` | `llm_mcp.py` | The Local LLM MCP: takes requests from the Main MCP and returns the responses |
| | `local_llm.py` | Talks to Ollama; the model gets and returns only text |
| | `work_queue.py` | The jobs of all agents and their reports |
| | `work.py` | Delegated work: repeats, failure rate, summary, commit, push |
| | `pull_request.py` | Writes pull requests |

## Scripts

<br/>

They are only in the repository, in `scripts/`.

| Script | Task |
|---|---|
| **`install_server.py`** | Installs or updates a server from this PC; it starts `setup_workspace.sh` there |
| `setup.sh` | Creates the `.venv` for developing the server, and runs the tests |
| `setup_esp_idf.sh` | Installs ESP-IDF with QEMU and OpenOCD for the ESP32 |
| `setup_pcb_tools.sh` | Installs FastHenry, FastCap, the symbols of KiCad, a reference board of TI, GNU Radio, openEMS, and Xyce, without `sudo` |
| `copy_ssh_key.sh`, `setup_github_ssh.sh` | Login on the server, and from the server to GitHub, without a password |
| `list_tests.py` | Writes the supported tests into the issue form and these pages |
| `check_docs.py` | Checks that the documents agree with the source |
| `add_results.py`, `show_results.py` | Put the test results of the DB Branches into this site |
| `issue_title.py` | Title and labels of a test request |

## Commands

<br/>

`pyproject.toml` defines the commands. The setup script links them in `~/.local/bin`.

| Command | Module | Started by |
|---|---|---|
| **`lnxdev-agent_mcp`** | `server.py` | The AI agent, one process for each connection |
| **`lnxdev-pipeline`** | `pipeline_cli.py` | An agent, you, cron, or GitHub Actions, see [Pipeline Runner](tools/pipeline.md) |
| **`lnxdev-main_mcp`** | `main_mcp.py` | `systemd`, always running; you, for `status` and `use` |
| `lnxdev-mcp-pr` | `pull_request.py` | An agent or you, see [Local LLM](tools/local-llm.md) |
| `lnxdev-config` | `make_config.py`, `checklist.py` | A person, to write the settings of connected devices, and to check the installed tools |
| `lnxdev-board-test` | `sub_mcp/boards/board_test.py` | A person or an AI agent, for one test or a group, also repeated |
| `lnxdev-thermal` | `sub_mcp/equipment/thermal.py` | A step of a pipeline or a person, to analyze thermal images |
| `lnxdev-pcb-order` | `pipeline_runner/pcb_order.py` | You, to get the price of a PCB and to fill the shopping cart |
| `lnxdev-report` | `documents.py` | You, to get the report of a job as HTML or Word, see [Reports](tools/pipeline.md#reports) |
| `lnxdev-pytest` | `process_name.py` | A step of a pipeline: pytest with a name of its own in `htop` |
| `lnxdev-github-mcp` | `github.py` | An agent, and the issue runner, see [GitHub MCP](tools/github-mcp.md) |
| `lnxdev-mcp-issues` | `issues.py` | cron, see [Repeat with GitHub Issues](tools/repeat-tests.md) |

All names, also those that `htop` shows, are in [Process Names](workspace.md#process-names).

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
    Every connection has its own server process. They share the Main MCP, which knows who uses which device and who waits for it, and files: the job records in `lock_dir` and the results in `result_dir`.

## Add an MCP Tool

<br/>

1. Write the work in the folder of its MCP. Raise `ToolError` for problems that the agent should read.
2. Add a short function with `@mcp.tool` in `server.py`. Its docstring tells the agents when to use it.
3. Test it in `mcp/unittest/`.
4. Add it to `README.md` and the [MCP Overview](tools/overview.md).

!!! warning "Never print to stdout"
    STDIO carries the MCP messages, so a `print` in the server breaks the connection.

!!! success "Next"
    Run the tests with the Task `Test: Pytest`, or see every tool in the [MCP Overview](tools/overview.md).
