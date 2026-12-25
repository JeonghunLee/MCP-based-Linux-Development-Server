# Workspace

<br/>

!!! abstract "Workspace"
    There are **two projects**: one for the target board and one for this MCP server. **One AI agent at a time** works in each. Tools and results have their own folders, and the installed server is outside, in `~/.local`.
    Set it up after [Install and Connect](mcp-server.md).

```mermaid
flowchart LR
    subgraph IN["WHAT YOU FILL"]
        PROJ["PROJECT-MAIN <br/> source of the board"]
        ENV["TEST_ENVS <br/> interfaces <br/> equipment"]
        DEF["MCP <br/> pipelines, tools <br/> configs"]
    end
    subgraph RUN["WHAT RUNS"]
        PIPE["PIPELINE <br/> build, flash, test"]
        MCP["MAIN MCP, <br/> SUB MCPS"]
    end
    PROJ -->|1. source| PIPE
    DEF -->|2. steps, settings| PIPE
    ENV -->|3. connections| PIPE
    PIPE <-->|4. who uses the board| MCP
    PIPE -->|5. logs, report| RES["RESULT <br/> one folder per job"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class PROJ,ENV entry
    class DEF,PIPE focus
    class MCP mcp
    class RES result
```

## Structure and Roles

<br/>

--8<-- "README.md:workspace"

## Automate a Board

<br/>

Everything that belongs to a board has **the same name**, here `board-a`. So you see at once what belongs together, and a new board is a copy with another name.

| Step | What | Where |
|---|---|---|
| 1 | Project of the board | `project-main/`, or a folder with the name of the project |
| 2 | Compiler and other programs | `mcp/tools/` |
| 3 | UART, SSH, GDB, and power of the board | `[devices.board-a]` in `mcp/configs/devices.toml`, see [Device Locks](tools/device-locks.md#register-devices) |
| 4 | Debug probe, such as an OpenOCD configuration | `test_envs/test_interfaces/board-a.cfg` |
| 5 | Scripts of the instruments | `test_envs/test_equipment/` |
| **6** | **Build, flash, and test** | `mcp/pipelines/board-a.toml`, see [Pipeline](tools/pipeline.md#configure) |
| 7 | Run it and read the report | `linux-dev-pipeline run board-a`, then `result/<job_id>/` |

The log of its Target Board MCP is in `mcp/sub/boards/board-a/`.

!!! note "Not automatic yet"
    Programs in `mcp/tools/` are not found by themselves: write their full path in the pipeline. Start OpenOCD yourself, or in a step with a `command`.

## Development Environment

<br/>

--8<-- "README.md:environment"

## Create the Workspace

<br/>

1. Run the setup script in the source folder, or the Task `Setup: Workspace`, as in [Install and Connect](mcp-server.md#install).

    ```bash
    cd ~/workspace/test_envs/linux-dev-mcp
    bash scripts/setup_workspace.sh
    ```

2. Put your project for the target board into `~/workspace/project-main`. The name is only an example: use the name of your project, and set it in [Folder Names](#folder-names).

3. Connect the agents to `~/.local/bin/linux-dev-mcp`, as in [Connect an Agent](mcp-server.md#connect-an-agent).

| The script | Detail |
|---|---|
| Creates the folders | Those that exist are not changed |
| Installs the server | A copy of the commit that is checked out in the source folder, in `~/.local/share/linux-dev-mcp`, with its commands in `~/.local/bin` |
| Creates `devices.toml` | Only if there is none; `~/.config/linux-dev-mcp/devices.toml` is a link to it |
| **Starts the Main MCP** | As the service `linux-dev-main` of your account; `systemd` restarts it when it is dead |

## Folder Names

<br/>

The names of the folders are in one place, `[folders]` in `devices.toml`. Other paths use them as `{name}`:

```toml
lock_dir = "{mcp}"
result_dir = "{result}"
pipelines_dir = "{mcp}/pipelines"

[folders]
workspace = "~/workspace"
server = "{workspace}/test_envs/linux-dev-mcp"
project = "{workspace}/project-main"
result = "{workspace}/result"
mcp = "{workspace}/mcp"

[pipelines.board]
directory = "{project}"
```

| Name | Keeps |
|---|---|
| `server` | Source of this MCP server |
| **`project`** | Your project for the target board |
| `result` | Reports, logs, captures, and drafts of all jobs |
| `mcp` | Settings, pipelines, tools, and the [files of the running MCPs](#files-of-each-mcp) |

You can add names, for example for a second project. They work in `lock_dir`, `result_dir`, `pipelines_dir`, `output_dir`, and the `directory` of a pipeline, also in `mcp/pipelines/`. A name can use the names above it.

!!! tip "Rename a folder"
    Wait until no job runs, rename the folder, and change its line in `[folders]`. The next run uses it. Only after a change of `lock_dir`, restart the Main MCP.

## Take Turns

<br/>

| Step | Command |
|---|---|
| Check that nobody is working | `git status` shows no changes |
| **Start a task** | `git switch -c feat/uart-timeout origin/main` |
| Hand over to the other agent | Commit the work, then the other agent goes on with the same branch |

!!! tip "Update the installation"
    Check out the new version in the source folder and run the script again.

!!! warning "Only one agent at a time in each project"
    The Main MCP refuses the same pipeline twice in one project, but it does not stop a second agent from editing files yet. Do not let Claude Code and Codex change the same project at the same time.

!!! tip "Why a separate server folder"
    An agent can change the source without breaking the server that it is using.

## Version Control

<br/>

| Folder | Git | If it is deleted |
|---|---|---|
| `project-main/` | Its own repository | Clone it again |
| `test_envs/linux-dev-mcp/` | The repository of this server | Clone it again |
| **`test_envs/`** | **A local repository**, without a remote | Lost without a backup |
| **`mcp/pipelines/`** | **A local repository**, without a remote | Lost without a backup |
| `mcp/configs/` | No, internal details | Lost without a backup |
| `mcp/tools/` | No, too large | Install the programs again |
| `mcp/main/`, `mcp/sub/` | No | Created again; only the history of the local LLM is lost |
| `result/` | No | Old results are lost |

Pipelines, interfaces, and equipment scripts are your work, so keep their history. Create both repositories once:

```bash
cd ~/workspace/test_envs
git init
echo /linux-dev-mcp/ > .gitignore
git add . && git commit -m "chore: start the history of the test environment"

cd ~/workspace/mcp/pipelines
git init
```

!!! warning "Keep internal details out of Git"
    `mcp/configs/devices.toml` describes internal equipment, and logs can contain internal details. Never push `test_envs/` or `mcp/pipelines/` to a public repository.

!!! tip "Backup"
    A local repository is on the same disk. Copy both, and `mcp/configs/`, to another place from time to time.

## Files of Each MCP

<br/>

`main/` is the Main MCP, and `sub/` has one folder for each Sub MCP. An MCP that is not a process of its own has no files yet, so its folder is only planned:

| Folder | MCP | Files | Today |
|---|---|---|---|
| **`main/`** | Main MCP | Its socket, and `state.json` with what is in use | Yes |
| `sub/build/` | Build MCP | `log.txt` | Yes |
| `sub/boards/<name>/` | Target Board MCP | `log.txt`, one folder for each board | Yes |
| `sub/debug/` | Debug MCP | - | Planned; its jobs run in the Target Board MCP, because only one process can hold the connection to a board |
| `sub/profiling/` | Profiling MCP | `log.txt` | Yes |
| `sub/equipment/<name>/` | Equipment MCP | `log.txt`, one folder for each instrument | Yes |
| `sub/git/` | Git MCP | - | Planned; its jobs run through the local LLM |
| `sub/monitor/` | Monitor MCP | The checks of the other Sub MCPs | Planned |
| `sub/local-llm/` | Local LLM MCP | `log.txt`, the queue, and `history.jsonl` | Yes |

`log.txt` shows when the MCP was started and its errors. Above 1 MB, it becomes `log.old.txt`.

!!! info "Tasks of each Sub MCP"
    See [Sub MCP](tools/sub-mcp.md). `mcp/pipelines/` keeps the definitions of the pipelines. They run without MCP, so their logs are only in `result/`.

!!! warning "Do not delete them while the Main MCP runs"
    The agents would lose the connection and the list of what is in use.

!!! success "Next"
    Build and test the project with a [Pipeline](tools/pipeline.md).
