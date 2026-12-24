# Install and Connect

<br/>

!!! abstract "Install and Connect"
    Install the MCP server on the Linux development server, then register it with **Claude Code** or **Codex**.
    Next: [Tool Overview](tools/overview.md) · [Virtual Board](tools/virtual-board.md)

```mermaid
flowchart LR
    AGENT["AI Agent <br/> Claude Code / Codex"] -->|STDIO| SSH["SSH"]
    SSH --> SERVER["MCP Server <br/> linux-dev-mcp"]
    SERVER --> DEV["Boards and <br/> equipment"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT entry
    class SSH,DEV result
    class SERVER focus
```

## Install

<br/>

!!! warning "Requirements"
    Linux with Python 3.11 or later and its `venv` module. On Ubuntu: `sudo apt install python3 python3-venv`

1. Log in to the Linux development server.

    ```bash
    ssh dev-server
    ```

2. Clone the repository.

    ```bash
    mkdir -p ~/workspace && cd ~/workspace
    git clone https://github.com/JeonghunLee/MCP-based-Linux-Development-Server.git project-main
    cd project-main
    ```

3. Run the setup script. It creates `.venv`, installs the project, runs the tests, and prints the commands that connect an agent.

    ```bash
    bash scripts/setup.sh
    ```

!!! tip "Update"
    After `git pull`, run `bash scripts/setup.sh` again.

## Connect an Agent

<br/>

Install the agent first, as in [Set Up AI Agents](agent-setup.md). Replace `dev-server` with a host from your `~/.ssh/config`.

=== "Claude Code (SSH)"

    ```bash
    claude mcp add linux-dev -- ssh -T dev-server workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Claude Code (local)"

    ```bash
    claude mcp add linux-dev -- ~/workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Codex (SSH)"

    ```bash
    codex mcp add linux-dev -- ssh -T dev-server workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Codex (local)"

    ```bash
    codex mcp add linux-dev -- ~/workspace/project-main/.venv/bin/linux-dev-mcp
    ```

=== "Windows to WSL"

    Run it in Windows, with your WSL user name and distribution. For Codex, write `codex` instead of `claude`.

    ```powershell
    claude mcp add linux-dev -- wsl.exe -d Ubuntu -- /home/USER/workspace/project-main/.venv/bin/linux-dev-mcp
    ```

!!! warning "SSH key login"
    SSH must log in with a key, because STDIO cannot answer a password prompt.

## VS Code

<br/>

Connect with **Remote-SSH: Connect to Host**, open `~/workspace/project-main`, and choose **Tasks: Run Task**.

| Task | Action |
|---|---|
| **`Setup: Install`** | Run `scripts/setup.sh` |
| `Test: Pytest` | Run the tests |
| `Firmware: Build Examples` | Build `hello.elf` and `crash.elf` in `examples/firmware` |
| `Docs: Serve` | Serve this site on port 8000 |
| `Docs: Build Strict` | Build this site and fail on warnings |

!!! success "Next"
    Learn who does what in [Agents and Queue](agents.md). Register your boards in [Device Locks](tools/device-locks.md), or start without hardware on the [Virtual Board](tools/virtual-board.md).
