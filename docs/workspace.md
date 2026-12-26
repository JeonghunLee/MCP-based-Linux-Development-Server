# Check Workspace

<br/>

!!! abstract "Check Workspace"
    There are **two projects**: one for the target board and one for this MCP server. **One AI agent at a time** works in each. The workspace has the project of the board, everything that automates it, and the results. The source of this server and the installed server are outside.
    [Install and Connect](mcp-server.md) creates it. Check it afterwards.
    [Check](#check-after-the-installation) · [Folders](#folders) · [Work in the Workspace](#work-in-the-workspace) · [Process Names](#process-names)

```mermaid
flowchart LR
    subgraph IN["WHAT YOU FILL"]
        PROJ["PROJECT-MAIN <br/> source of the board"]
        DEF["MCP <br/> configs, pipeline_runner <br/> tools, pytest"]
    end
    subgraph RUN["WHAT RUNS"]
        PIPE["PIPELINE <br/> build, flash, test"]
        MCP["MAIN MCP, <br/> SUB MCPS"]
    end
    PROJ -->|1. source| PIPE
    DEF -->|2. steps, settings, tools| PIPE
    PIPE <-->|3. who uses the board| MCP
    PIPE -->|4. logs, report| RES["RESULT <br/> one folder per job"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class PROJ entry
    class DEF,PIPE focus
    class MCP mcp
    class RES result
```

## Check After the Installation

<br/>

### On the Server

| Check | Command | You should see |
|---|---|---|
| **The Main MCP runs** | [`lnxdev-main_mcp status`](#commands) | `The Main MCP is running` |
| It starts again by itself | `systemctl --user is-enabled lnxdev-main_mcp` | `enabled` |
| **The folders exist** | `ls ~/workspace` | `mcp`, `project-main`, `result` |
| Your boards are registered | [`lnxdev-main_mcp status`](#commands) | A line `Target Board MCP` for each board, without `error` |
| The pipelines can be used | [`lnxdev-pipeline list`](#commands) | `hello` and your own ones, and no line `Not usable` |
| The tests are there | [`lnxdev-board-test list`](#commands) | `CT-UART-001` and the others |

### With the AI Agent

Ask it in a new conversation:

| Check | Ask | You should see |
|---|---|---|
| **The agent is connected** | "Show the devices of lnxdev" | Your boards and `sim-1` |
| The local LLM is ready, if you use it | "Is the local LLM ready?" | The configured model is installed |

!!! tip "Something is missing"
    Run the [installation](mcp-server.md#install-from-the-repository) again. It creates what is missing and keeps your files.

## Folders

<br/>

What is where, who fills it, and what to back up.

### Structure and Roles

--8<-- "README.md:workspace"

### Folder Names

The names of the folders are in one place, `[folders]` in `mcp/configs/server.toml`. Other paths use them as `{name}`:

```toml
lock_dir = "{mcp}"
result_dir = "{result}"
pipelines_dir = "{mcp}/pipeline_runner"

[folders]
workspace = "~/workspace"
project = "{workspace}/project-main"
result = "{workspace}/result"
mcp = "{workspace}/mcp"
programs = "~/.local/bin"

```

A pipeline then has `directory = "{project}"`.

| Name | Keeps |
|---|---|
| **`project`** | Your project for the target board |
| `result` | Reports, logs, captures, and drafts of all jobs |
| `mcp` | Settings, pipelines, tools, tests, and the [files of the running MCPs](#files-of-each-mcp) |
| `programs` | The installed commands, such as `lnxdev-pytest` |

You can add names, for example for a second project. They work in `lock_dir`, `result_dir`, `pipelines_dir`, `output_dir`, and the `directory` and each `command` of a pipeline, also in `mcp/pipeline_runner/`. A name can use the names above it.

!!! tip "Rename a folder"
    Wait until no job runs, rename the folder, and change its line in `[folders]`. The next run uses it. Only after a change of `lock_dir`, restart the Main MCP.

### Files of Each MCP

`main_mcp/` is the Main MCP, and `sub_mcp/` has one folder for each Sub MCP. An MCP that is not a process of its own has no files yet, so its folder is only planned:

| Folder | MCP | Files | Today |
|---|---|---|---|
| **`main_mcp/`** | [Main MCP](tools/main-mcp.md) | Its socket, `state.json` with what is in use, and `results.json` with the latest results | Yes |
| `sub_mcp/build/` | [Build MCP](tools/sub-mcp.md#build-mcp) | `log.txt` | Yes |
| `sub_mcp/boards/<name>/` | [Target Board MCP](tools/sub-mcp.md#target-board-mcp) | `log.txt`, one folder for each board | Yes |
| `sub_mcp/debug/` | [Debug MCP](tools/sub-mcp.md#debug-mcp) | - | Planned; its jobs run in the Target Board MCP, because only one process can hold the connection to a board |
| `sub_mcp/profiling/` | [Profiling MCP](tools/sub-mcp.md#profiling-mcp) | `log.txt` | Yes |
| `sub_mcp/equipment/<name>/` | [Equipment MCP](tools/sub-mcp.md#equipment-mcp) | `log.txt`, one folder for each instrument | Yes |
| `sub_mcp/git/` | [Git MCP](tools/sub-mcp.md#git-mcp) | - | Planned; its jobs run through the local LLM |
| `sub_mcp/monitor/` | [Monitor MCP](tools/main-mcp.md#monitor-mcp) | The checks of the other Sub MCPs | Planned |
| `sub_mcp/local-llm/` | [Local LLM MCP](tools/local-llm.md) | `log.txt`, the queue, and `history.jsonl` | Yes |

`log.txt` shows when the MCP was started and its errors. Above 1 MB, it becomes `log.old.txt`.

!!! info "Tasks of each Sub MCP"
    See [Sub MCP](tools/sub-mcp.md). `mcp/pipeline_runner/` keeps the definitions of the pipelines. They run without MCP, so their logs are only in `result/`.

!!! warning "Do not delete them while the Main MCP runs"
    The agents would lose the connection and the list of what is in use.

### Version Control

| Folder | Git | If it is deleted |
|---|---|---|
| `project-main/` | Its own repository | Clone it again |
| **`mcp/pipeline_runner/`, `mcp/pytest/`** | **A local repository** in `mcp/`, without a remote | Lost without a backup |
| `mcp/configs/` | No, internal details | Lost without a backup |
| `mcp/tools/` | No, too large | Install the programs again |
| `mcp/main_mcp/`, `mcp/sub_mcp/` | No | Created again; only the history of the local LLM is lost |
| `result/` | No | Old results are lost |

Pipelines and tests are your work, so keep their history. Create the repository once. It leaves out the other folders:

```bash
cd ~/workspace/mcp
git init
printf '%s\n' /configs/ /tools/ /main_mcp/ /sub_mcp/ > .gitignore
git add . && git commit -m "chore: start the history of the pipelines and tests"
```

!!! warning "Keep internal details out of Git"
    `mcp/configs/` describes internal equipment, and logs can contain internal details. Never push the repository in `mcp/` to a public place.

!!! tip "Backup"
    A local repository is on the same disk. Copy it, and `mcp/configs/`, to another place from time to time.

## Work in the Workspace

<br/>

From the first project to several agents.

### Create the Workspace

1. Install the server from this repository on your PC, as in [Install and Connect](mcp-server.md#install-from-the-repository). This creates the workspace.

    ```bash
    python scripts/install_server.py dev-server
    ```

2. Put your project for the target board into `~/workspace/project-main`. At first, it has the example firmware of the pipeline `hello`, so remove both. The name is only an example: use the name of your project, and set it in [Folder Names](#folder-names).

3. Connect the agents to `~/.local/bin/lnxdev-agent_mcp`, as in [Connect an Agent](mcp-server.md#connect-an-agent).

The repository has the same `mcp/` folder as the server:

| Folder | In the repository | On the server |
|---|---|---|
| `mcp/configs/` | Defaults, which work with a virtual board | `devices.toml` with your boards, `pytest.test_equipments.<name>.toml` with your instruments, `server.toml` with the settings of the server |
| `mcp/pipeline_runner/`, `mcp/pytest/` | What all servers can use | A copy, and your own files |
| `mcp/tools/` | A list | The programs |
| `mcp/main_mcp/`, `mcp/sub_mcp/` | The source | Files of the running MCPs |
| `mcp/unittest/` with the tests of the MCPs themselves, `scripts/`, `docs/`, `examples/` | **Only here** | - |

!!! note "Same names, other files"
    The Python source in `mcp/main_mcp/`, `mcp/sub_mcp/`, and `mcp/pipeline_runner/` is not copied into the workspace. The installation puts it into `~/.local`.

!!! note "Two kinds of tests"
    `mcp/pytest/` tests your **boards** and runs in pipelines on the server. `mcp/unittest/` tests the **MCPs** and runs only here, before an installation.

### Example Settings

The repository has complete settings for typical servers, so a new server does not start with empty files. The installation copies them to `mcp/configs/examples/`.

| Example | Boards | Instruments | Pipelines | Tried with real hardware |
|---|---|---|---|---|
| `Sim-Boards` | `sim-1`, `Sim-ESP32` | - | `hello`, `Sim-ESP32` | Needs none |
| **`Board-ESP32`** | ESP32 with USB-UART and USB-JTAG | ESP-Prog (FT2232H) | `Board-ESP32`, and `-Check`, `-Crash`, and `-Profile` of it | Yes |
| `Server-JH` | Both of them | ESP-Prog, Analog Discovery 2, Wi-Fi sniffer | All of the repository; also a `server.toml` | Yes |
| `Board-STM32` | STM32F4 with an ST-Link | - | `Board-STM32`: build, flash, GDB | No |
| `Board-Linux` | Board with Linux: USB-UART, SSH, power | Power supply | `Board-Linux`: power on, login, memory, network, errors | No |
| `Board-Bench` | A board that is measured | Power supply, multimeter, Digilent, Saleae | `Board-Bench`: voltage, start, signals | No |

```bash
lnxdev-config --example                        # list
lnxdev-config --example Board-ESP32            # only show
lnxdev-config --example Board-ESP32 --write    # add to your settings
lnxdev-config --check                          # is it connected?
```

!!! note "It only adds"
    An entry that exists is never changed, also if you take several examples. When the adapter is connected, its serial port is filled in. The command names the values that you still have to set, such as `psu.example:5025`. It does not take `server.toml`: copy from there what you need.

!!! warning "Not tried"
    The examples with **No** are correct settings, but nobody has run them with a real board yet. Check the voltage limits and the texts of your firmware first.

!!! abstract "Example or saved settings?"
    An example is for a **new** kind of server. To bring back a server that you had before, take its [saved settings](tests/remote-server.md#saved-settings).

### Automate a Board

Everything that belongs to a board has **the same name**, here `board-a`. So you see at once what belongs together, and a new board is a copy with another name.

| Step | What | Where |
|---|---|---|
| 1 | Project of the board | `project-main/`, or a folder with the name of the project |
| 2 | Compiler and other programs | `mcp/tools/` |
| 3 | UART, SSH, GDB, and power of the board | `[devices.board-a]` in `mcp/configs/devices.toml`, see [Device Locks](tools/device-locks.md#register-devices) |
| 4 | Debug probe: an [OpenOCD configuration](tools/serial-and-gdb.md#openocd) | `mcp/configs/board-a.cfg`, and `openocd = "board-a.cfg"` in `devices.toml` |
| 5 | Instruments, and their combination with interfaces | `mcp/pytest/test_equipments/`, `mcp/pytest/fixtures/` |
| **6** | **Build, flash, and test** | `mcp/pipeline_runner/board-a/`, with `board-a.toml` and `board-a.sh`, see [Pipeline Runner](tools/pipeline.md#configure) |
| 7 | Tests in Python, if texts and limits are not enough | `mcp/pytest/test_cases/`, see [Pytest](pytest_framework.md) and [Fixtures](test-framework/fixtures.md#add-your-own) |
| 8 | Run it and read the report | `lnxdev-pipeline run board-a`, then `result/<job_id>/` |

The log of its Target Board MCP is in `mcp/sub_mcp/boards/board-a/`.

!!! note "Not automatic yet"
    Programs directly in `mcp/tools/` are found. For a toolchain, add its `bin` folder to `tools` in `mcp/pipeline_runner/pipeline_runner.toml`. OpenOCD starts by itself for a board with `openocd` in `devices.toml`.

### Take Turns

| Step | Command |
|---|---|
| Check that nobody is working | `git status` shows no changes |
| **Start a task** | `git switch -c feat/uart-timeout origin/main` |
| Hand over to the other agent | Commit the work, then the other agent goes on with the same branch |

!!! tip "Update the installation"
    Run `scripts/install_server.py` again with the new version of the repository.

!!! warning "Only one agent at a time in each project"
    The Main MCP refuses the same pipeline twice in one project, but it does not stop a second agent from editing files yet. Do not let Claude Code and Codex change the same project at the same time.

!!! tip "Why a separate server folder"
    An agent can change the source without breaking the server that it is using.

### Development Environment

--8<-- "README.md:environment"

## Process Names

<br/>

A **process** is a program that is running. Its **process name** is what `ps` and `htop` show for it. In this server, it is also the command that starts the program, so there is only one name to remember.

```mermaid
flowchart LR
    NAME["PROCESS NAME <br/> lnxdev-pipeline"] --> CMD["Command <br/> you type it <br/> to start the program"]
    NAME --> PROC["Process <br/> ps and htop show it <br/> while the program runs"]
    NAME --> PAGE["Page <br/> explains <br/> what it does"]

    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class NAME focus
    class CMD,PROC,PAGE result
```

### What a Process Name Tells You

A process name has up to three parts, for example `lnxdev-sub_mcp_boards board-a`:

| Part | Example | Meaning |
|---|---|---|
| **Prefix** | `lnxdev-` | Short for *Linux development*. Every program of this server has it, so you can tell it apart from all others |
| **Program** | `sub_mcp_boards` | What it does. `main_mcp` is the Main MCP, `agent_mcp` the connection of an agent, and `sub_mcp_...` a Sub MCP |
| Device | `board-a` | Only if the program works for one board or instrument: its name in `devices.toml` |

There are two groups:

| Group | Who starts it | Do you type it? |
|---|---|---|
| **[Commands](#commands)** | You, an AI agent, `cron`, or `systemd` | Yes |
| [Sub MCPs](#sub-mcps) | The Main MCP | No, you only see it in `ps` and `htop` |

!!! tip "One name for one program"
    The command and the process have the same name. **Select a process name in the tables to open its page.**

### Commands

They are in `~/.local/bin`.

| Process name and command | What it does | Used by |
|---|---|---|
| **[`lnxdev-main_mcp`](tools/main-mcp.md)** | Main MCP; `status` and `use` for you | `systemd`, you |
| **[`lnxdev-agent_mcp`](mcp-server.md#connect-an-agent)** | Connection of one AI agent | The AI agent |
| **[`lnxdev-board-test`](pytest_framework.md#run-a-test)** | [Tests](pytest_framework.md): one test or a group, also repeated | You, the AI agent |
| **[`lnxdev-pipeline`](tools/pipeline.md#run-without-mcp)** | [Pipelines](tools/pipeline.md): two or more steps in order | You, the AI agent, cron |
| [`lnxdev-mcp-issues`](tools/repeat-tests.md) | [Tests from GitHub issues](tools/repeat-tests.md) | cron |
| [`lnxdev-github-mcp`](tools/github-mcp.md) | [GitHub MCP](tools/github-mcp.md) | The AI agent |
| [`lnxdev-pytest`](pytest_framework.md) | Pytest of the installed server | A step of a pipeline |
| [`lnxdev-report`](tools/pipeline.md#reports) | [Report](tools/pipeline.md#reports) as HTML or Word | You |
| [`lnxdev-thermal`](tools/sub-mcp.md#thermal-images-of-the-target-board) | [Thermal images](tools/sub-mcp.md#thermal-images-of-the-target-board) | A pipeline, you |
| [`lnxdev-pcb-order`](test-framework/test-tools.md#order-with-pcbway) | [Price and shopping cart](test-framework/test-tools.md#order-the-board) of a PCB manufacturer | You |
| [`lnxdev-config`](tools/device-locks.md#register-devices) | Writes the settings of connected devices | You |
| [`lnxdev-mcp-pr`](tools/local-llm.md#write-pull-requests) | Pull requests, only if you want them | The AI agent |

### Sub MCPs

The Main MCP starts them, so you never type their names. The part after `sub_mcp_` is the folder of the source.

| Process name | Sub MCP | Source in `mcp/sub_mcp/` | Runs |
|---|---|---|---|
| **[`lnxdev-sub_mcp_boards board-a`](tools/sub-mcp.md#target-board-mcp)** | Target Board MCP, one for each board | `boards/` | While the board is reserved |
| **[`lnxdev-sub_mcp_equipment digilent`](tools/sub-mcp.md#equipment-mcp)** | Equipment MCP, one for each instrument | `equipment/` | While the instrument is reserved |
| [`lnxdev-sub_mcp_build`](tools/sub-mcp.md#build-mcp) | Build MCP | `build/` | From its first job on |
| [`lnxdev-sub_mcp_profiling`](tools/sub-mcp.md#profiling-mcp) | Profiling MCP | `profiling/` | From its first job on |
| [`lnxdev-sub_mcp_local_llm`](tools/local-llm.md) | Local LLM MCP | `local_llm/` | From its first job on |

### Find Them

| Goal | How |
|---|---|
| **All programs of this server** | `ps -aux \| grep lnxdev-` |
| The same in `htop` | Press `F4` and type `lnxdev` |
| Only the Sub MCPs | `pgrep -af ^lnxdev-sub_mcp` |
| Count the connected agents | `pgrep -fc ^lnxdev-agent_mcp` |

!!! success "Next"
    Build and test the project with a [pipeline](tools/pipeline.md).
