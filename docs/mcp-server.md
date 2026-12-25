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
    mkdir -p ~/workspace/setup-automation && cd ~/workspace/setup-automation
    git clone https://github.com/JeonghunLee/MCP-based-Linux-Development-Server.git linux-dev-mcp
    cd linux-dev-mcp
    ```

3. Run the setup script. It creates the folders of the [Workspace](workspace.md), installs the server into `~/workspace/installed`, starts the **Main MCP** as a service that always runs, and prints the commands that connect an agent.

    ```bash
    bash scripts/setup_workspace.sh
    ```

4. Describe your boards in `~/workspace/test_envs/configs/devices.toml`, see [Device Locks](tools/device-locks.md#register-devices). A virtual board is already there.

!!! tip "Update"
    After `git pull`, run `bash scripts/setup_workspace.sh` again. It installs the commit that is checked out, keeps your `devices.toml`, and restarts the Main MCP. Boards in use stay with the processes that use them.

!!! note "To develop the server"
    `bash scripts/setup.sh` creates a `.venv` in the source folder and runs the tests. The installed server does not need it.

## Connect an Agent

<br/>

Install the agent first, as in [Set Up AI Agents](agent-setup.md). Replace `dev-server` with a host from your `~/.ssh/config`.

=== "Claude Code (SSH)"

    ```bash
    claude mcp add linux-dev -- ssh -T dev-server workspace/installed/.venv/bin/linux-dev-mcp
    ```

=== "Claude Code (local)"

    ```bash
    claude mcp add linux-dev -- ~/workspace/installed/.venv/bin/linux-dev-mcp
    ```

=== "Codex (SSH)"

    ```bash
    codex mcp add linux-dev -- ssh -T dev-server workspace/installed/.venv/bin/linux-dev-mcp
    ```

=== "Codex (local)"

    ```bash
    codex mcp add linux-dev -- ~/workspace/installed/.venv/bin/linux-dev-mcp
    ```

=== "Windows to WSL"

    Run it in Windows, with your WSL user name and distribution. For Codex, write `codex` instead of `claude`.

    ```powershell
    claude mcp add linux-dev -- wsl.exe -d Ubuntu -- /home/USER/workspace/installed/.venv/bin/linux-dev-mcp
    ```

!!! warning "SSH key login"
    SSH must log in with a key, because STDIO cannot answer a password prompt. Set it up in [SSH Keys](#ssh-keys).

## SSH Keys

<br/>

Each task asks for what it needs, and can run again without harm.

| Connection | VS Code Task | Run it on | Result |
|---|---|---|---|
| **PC to server** | `Setup: Copy SSH Key` | Your PC | Agents and VS Code log in to the server without a password |
| Server to GitHub | `Setup: GitHub SSH Key` | The server, or WSL | The local LLM can commit and push |

The same steps in a terminal:

=== "PC to server (Linux)"

    ```bash
    bash scripts/copy_ssh_key.sh dev-server
    ```

=== "PC to server (Windows)"

    ```powershell
    powershell -ExecutionPolicy Bypass -File scripts/copy_ssh_key.ps1 dev-server
    ```

=== "Server to GitHub"

    1. Run the script. It asks for the Git name and email if they are missing, and shows a public key.

        ```bash
        bash scripts/setup_github_ssh.sh
        ```

    2. Add the key on the GitHub page that it names, and turn on **Allow write access**.
    3. Press Enter. The script checks that the server can push.

!!! info "Private keys stay where they are"
    Only public keys are copied. The server gets its own key, which works for this one repository. To revoke it, delete it in the repository under **Settings > Deploy keys**.

!!! note "Pull requests need more"
    An SSH key can push, but not open pull requests or read issues. Those need the GitHub CLI and `gh auth login`.

## VS Code

<br/>

Connect with **Remote-SSH: Connect to Host**, open `~/workspace/setup-automation/linux-dev-mcp`, and choose **Tasks: Run Task**.

| Task | Action |
|---|---|
| **`Setup: Workspace`** | Create the workspace, install the server, and start the Main MCP; also updates it |
| `Setup: Install` | Run `scripts/setup.sh`, to develop the server |
| `Setup: Copy SSH Key` | Let this PC log in to the server; run it in a local window |
| `Setup: GitHub SSH Key` | Let the server push to GitHub |
| `Test: Pytest` | Run the tests |
| `Firmware: Build Examples` | Build `hello.elf` and `crash.elf` in `examples/firmware` |
| `Main MCP: Status` | Show what is in use, and by whom |
| `Main MCP: Restart`, `Main MCP: Log` | Restart the service, or show its last 50 lines |
| `Pipeline: List` | Show the pipelines and their steps |
| `Pipeline: Run` | Ask for a pipeline and the number of runs, and run it |
| `Mkdocs: Serve 8000` | Serve this site on port 8000 |
| `Mkdocs: Build Strict` | Build this site and fail on warnings |

!!! success "Next"
    Learn who does what in [Agents and Queue](agents.md). Register your boards in [Device Locks](tools/device-locks.md), or start without hardware on the [Virtual Board](tools/virtual-board.md).
