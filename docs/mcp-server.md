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

You install from this repository on your PC. The server gets the programs and the [Workspace](workspace.md), but no source.

!!! warning "Requirements"
    | Computer | Needs |
    |---|---|
    | Your PC | Python 3.11 or later, Git, and SSH |
    | Linux server | Python 3.11 or later with its `venv` module, and access to the Python package index. On Ubuntu: `sudo apt install python3 python3-venv` |

1. Clone the repository on your PC.

    ```bash
    git clone https://github.com/JeonghunLee/MCP-based-Linux-Development-Server.git
    cd MCP-based-Linux-Development-Server
    ```

2. Let your PC log in to the server without a password, see [SSH Keys](#ssh-keys).

3. Install on the server. `dev-server` is a host from `~/.ssh/config`, or `user@server`.

    === "SSH"

        ```bash
        python scripts/install_server.py dev-server
        ```

    === "WSL on this PC"

        ```bash
        python scripts/install_server.py --wsl Ubuntu
        ```

    === "This Linux computer"

        ```bash
        python3 scripts/install_server.py --local
        ```

4. Describe your boards on the server in `~/workspace/mcp/configs/devices.toml`, see [Device Locks](tools/device-locks.md#register-devices). A virtual board and the pipeline `hello` are already there.

| The script | On the server |
|---|---|
| Installs the server | In `~/.local/share/linux-dev-mcp`, with its commands in `~/.local/bin` |
| Creates the workspace | With the files of `mcp/` in this repository; existing files are never changed |
| Creates `devices.toml` and `server.toml` | Only if there are none; `~/.config/linux-dev-mcp/devices.toml` is a link to it |
| **Starts the Main MCP** | As the service `linux-dev-main` of your account; `systemd` restarts it when it is dead |

!!! tip "Update"
    Run the same command again. It installs your last commit, keeps all files of the server, and restarts the Main MCP. Boards in use stay with the processes that use them.

!!! note "To develop the server"
    `bash scripts/setup.sh` creates a `.venv` in this repository on Linux or WSL and runs the tests. The installed server does not need it.

## Connect an Agent

<br/>

Install the agent first, as in [Set Up AI Agents](agent-setup.md). Replace `dev-server` with a host from your `~/.ssh/config`.

=== "Claude Code (SSH)"

    ```bash
    claude mcp add linux-dev -- ssh -T dev-server .local/bin/linux-dev-mcp
    ```

=== "Claude Code (local)"

    ```bash
    claude mcp add linux-dev -- ~/.local/bin/linux-dev-mcp
    ```

=== "Codex (SSH)"

    ```bash
    codex mcp add linux-dev -- ssh -T dev-server .local/bin/linux-dev-mcp
    ```

=== "Codex (local)"

    ```bash
    codex mcp add linux-dev -- ~/.local/bin/linux-dev-mcp
    ```

=== "Windows to WSL"

    Run it in Windows, with your WSL user name and distribution. For Codex, write `codex` instead of `claude`.

    ```powershell
    claude mcp add linux-dev -- wsl.exe -d Ubuntu -- /home/USER/.local/bin/linux-dev-mcp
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
    An SSH key can push, but not open pull requests or read issues. Issues need the [GitHub MCP](tools/repeat-tests.md#github-mcp), and pull requests the GitHub CLI with `gh auth login`.

## VS Code

<br/>

Open this repository and choose **Tasks: Run Task**. Run the tasks of the Main MCP and of the pipelines in a window that is connected to the server with **Remote-SSH: Connect to Host**.

| Task | Action |
|---|---|
| **`Setup: Install on Server`** | Ask for the server, and install or update it through SSH |
| `Setup: Install on WSL` | The same for WSL on this PC |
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
