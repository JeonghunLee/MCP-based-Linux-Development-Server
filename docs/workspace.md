# Workspace

<br/>

!!! abstract "Workspace"
    There are **two projects**: one for the target board and one for this MCP server. **One AI agent at a time** works in each. Tools and results have their own folders, and the installed server is outside, in `~/.local`.
    Set it up after [Install and Connect](mcp-server.md).

```mermaid
flowchart LR
    A1["AI Agent"] --> MAIN["PROJECT-MAIN <br/> target board"]
    A2["AI Agent"] --> SRC["LINUX-DEV-MCP <br/> source of this server"]
    MAIN -->|pipeline, MCP| INST["~/.local <br/> MCP server, pipeline"]
    SRC -->|update| INST
    ENV["test_envs <br/> tools, settings"] --> INST
    INST --> RES["result <br/> one folder per job"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A1,A2,ENV entry
    class INST,RES result
    class MAIN,SRC focus
```

## Structure and Roles

<br/>

--8<-- "README.md:workspace"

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
pipelines_dir = "{workspace}/test_envs/pipelines"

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
| `mcp` | [Files of the running MCPs](#files-of-each-mcp) |

You can add names, for example for a second project. They work in `lock_dir`, `result_dir`, `pipelines_dir`, `output_dir`, and the `directory` of a pipeline, also in `test_envs/pipelines/`. A name can use the names above it.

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

!!! warning "Keep shared files out of Git"
    `test_envs/configs/devices.toml` describes internal equipment, and logs can contain internal details.

## Files of Each MCP

<br/>

Every MCP that is a process of its own has a folder in `mcp/`:

| Folder | MCP | Files |
|---|---|---|
| **`main/`** | Main MCP | Its socket, and `state.json` with what is in use |
| `sub/build/`, `sub/profiling/` | Build MCP, Profiling MCP | `log.txt` |
| `sub/boards/<name>/` | Target Board MCP | `log.txt`, one folder for each board |
| `sub/equipment/<name>/` | Equipment MCP | `log.txt`, one folder for each instrument |
| `sub/local-llm/` | Local LLM MCP | `log.txt`, the queue, and `history.jsonl` |

`log.txt` shows when the MCP was started and its errors. Above 1 MB, it becomes `log.old.txt`.

!!! note "Debug"
    It has no folder, because debug jobs run in the Target Board MCP of the board.

!!! warning "Do not delete them while the Main MCP runs"
    The agents would lose the connection and the list of what is in use.

!!! success "Next"
    Build and test the project with a [Pipeline](tools/pipeline.md).
