# Workspace

<br/>

!!! abstract "Workspace"
    Every agent works in **its own Git worktree**. The MCP server, device settings, and results are shared.
    Set it up after [Install and Connect](mcp-server.md).

```mermaid
flowchart LR
    CX["project-codex"] --> SERVER["common <br/> MCP server, devices"]
    CL["project-claude"] --> SERVER
    OL["project-ollama"] --> SERVER
    SERVER --> ART["artifacts <br/> logs and reports"]
    CX & CL & OL -->|pull request| MAIN["project-main <br/> integration, release"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class CX,CL,OL entry
    class ART,MAIN result
    class SERVER focus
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
    mkdir -p artifacts/{build,deploy,test,debug,profiling,logs,reports}
    ```

2. Create a worktree for each agent, and one for the MCP server.

    ```bash
    cd ~/workspace/project-main
    git fetch origin
    git worktree add ../project-codex  -b feat/codex-task  origin/main
    git worktree add ../project-claude -b feat/claude-task origin/main
    git worktree add ../project-ollama -b feat/ollama-task origin/main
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

!!! tip "Why a separate server worktree"
    Agents can change the server code in their own worktrees without breaking the server they are using.

!!! warning "Keep shared files out of Git"
    `common/resource_manager` describes internal equipment, and logs can contain internal details.

!!! success "Next"
    Run the same build and tests in every worktree with a [Pipeline](tools/pipeline.md).
