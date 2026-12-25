# Workspace

<br/>

!!! abstract "Workspace"
    There are **two projects**: one for the target board and one for this MCP server. **One AI agent at a time** works in each. The installed server, tools, and results have their own folders.
    Set it up after [Install and Connect](mcp-server.md).

```mermaid
flowchart LR
    A1["AI Agent"] --> MAIN["PROJECT-MAIN <br/> target board"]
    A2["AI Agent"] --> SRC["LINUX-DEV-MCP <br/> source of this server"]
    MAIN -->|pipeline, MCP| INST["installed <br/> MCP server, pipeline"]
    SRC -->|update| INST
    ENV["envs, test_envs <br/> tools, settings"] --> INST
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

## Create the Workspace

<br/>

1. Create the shared directories.

    ```bash
    cd ~/workspace
    mkdir -p setup-automation run
    mkdir -p envs/{tools,configs,pipelines,scripts} test_envs/{test_interfaces,test_equipment}
    mkdir -p result/{reports,reviews,drafts}
    ```

2. Create the installation from the source in `setup-automation/linux-dev-mcp`, which you cloned in [Install and Connect](mcp-server.md). It is a separate folder, so it does not change while an agent works on the source.

    ```bash
    cd ~/workspace/setup-automation/linux-dev-mcp
    git fetch origin
    git worktree add --detach ../../installed origin/main
    ```

3. Install the server, and make the shared configuration the default one.

    ```bash
    bash ~/workspace/installed/scripts/setup.sh
    cp ~/workspace/installed/configs/devices.example.toml ~/workspace/envs/configs/devices.toml
    mkdir -p ~/.config/linux-dev-mcp
    ln -s ~/workspace/envs/configs/devices.toml ~/.config/linux-dev-mcp/devices.toml
    ```

4. Set the shared paths at the top of `devices.toml`.

    ```toml
    lock_dir = "~/workspace/run"
    result_dir = "~/workspace/result"
    ```

5. Put your project for the target board into `~/workspace/project-main`.

6. Connect the agents to `~/workspace/installed/.venv/bin/linux-dev-mcp`, as in [Connect an Agent](mcp-server.md#connect-an-agent).

## Take Turns

<br/>

| Step | Command |
|---|---|
| Check that nobody is working | `git status` shows no changes |
| **Start a task** | `git switch -c feat/uart-timeout origin/main` |
| Hand over to the other agent | Commit the work, then the other agent goes on with the same branch |

!!! tip "Update the installation"
    `git -C ~/workspace/installed fetch origin`, then `git -C ~/workspace/installed switch --detach origin/main`, then `bash ~/workspace/installed/scripts/setup.sh`. Connect the agents again afterwards.

!!! warning "Only one agent at a time in each project"
    Nothing stops a second agent today: the Main MCP, which will refuse it, is planned. Do not let Claude Code and Codex change the same project at the same time.

!!! tip "Why a separate server folder"
    An agent can change the source without breaking the server that it is using.

!!! warning "Keep shared files out of Git"
    `envs/configs/devices.toml` describes internal equipment, and logs can contain internal details.

!!! info "What is in run"
    Today it holds the lock files of the devices and the queue of the local LLM. When the Main MCP always runs, it will replace the lock files, see [System Architecture](architecture.md).

!!! success "Next"
    Build and test the project with a [Pipeline](tools/pipeline.md).
