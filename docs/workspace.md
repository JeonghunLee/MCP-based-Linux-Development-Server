# Workspace

<br/>

!!! abstract "Workspace"
    There is **one project folder**, and **one AI agent at a time** works in it. The MCP server, device settings, and results have their own folders.
    Set it up after [Install and Connect](mcp-server.md).

```mermaid
flowchart LR
    AGENT["AI Agent <br/> one at a time"] --> MAIN["PROJECT-MAIN <br/> work branch"]
    MAIN --> SERVER["common <br/> MCP server, devices"]
    SERVER --> ART["artifacts <br/> logs, reports, drafts"]
    MAIN -->|pull request| GH["GitHub <br/> main"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT entry
    class SERVER,ART,GH result
    class MAIN focus
```

## Structure and Roles

<br/>

--8<-- "README.md:workspace"

## Create the Workspace

<br/>

1. Create the shared directories.

    ```bash
    cd ~/workspace
    mkdir -p common/{toolchains,test_interfaces,test_equipment,resource_manager}
    mkdir -p artifacts/{build,deploy,test,debug,profiling,logs,reports,drafts}
    ```

2. Install the MCP server in its own folder, apart from the project.

    ```bash
    cd ~/workspace/project-main
    git fetch origin
    git worktree add --detach ../common/mcp_server origin/main
    ```

3. Install the server, and make the shared configuration the default one.

    ```bash
    bash ~/workspace/common/mcp_server/scripts/setup.sh
    cp ~/workspace/common/mcp_server/configs/devices.example.toml ~/workspace/common/resource_manager/devices.toml
    mkdir -p ~/.config/linux-dev-mcp
    ln -s ~/workspace/common/resource_manager/devices.toml ~/.config/linux-dev-mcp/devices.toml
    ```

4. Set the shared paths at the top of `devices.toml`.

    ```toml
    lock_dir = "~/workspace/common/resource_manager"
    artifacts_dir = "~/workspace/artifacts"
    ```

5. Connect the agents to `~/workspace/common/mcp_server/.venv/bin/linux-dev-mcp`, as in [Connect an Agent](mcp-server.md#connect-an-agent).

## Take Turns

<br/>

| Step | Command |
|---|---|
| Check that nobody is working | `git status` shows no changes |
| **Start a task** | `git switch -c feat/uart-timeout origin/main` |
| Hand over to the other agent | Commit the work, then the other agent goes on with the same branch |

!!! warning "Only one agent at a time"
    Nothing stops a second agent today: the Main MCP, which will refuse it, is planned. Do not let Claude Code and Codex change the project at the same time.

!!! tip "Why a separate server folder"
    An agent can change the server code in the project without breaking the server that it is using.

!!! warning "Keep shared files out of Git"
    `common/resource_manager` describes internal equipment, and logs can contain internal details.

!!! success "Next"
    Build and test the project with a [Pipeline](tools/pipeline.md).
