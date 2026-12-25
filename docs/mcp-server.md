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

## Set Up with VS Code Tasks

<br/>

Open this repository in VS Code, and run the tasks **in this order** with **Terminal > Run Task**. Each one asks for what it needs, and can run again without harm. The sections below explain each step and the same commands for a terminal.

```mermaid
flowchart LR
    subgraph PC["VS Code window on your PC"]
        K["1. Copy <br/> SSH key"] --> I["2. INSTALL <br/> the server"]
        I --> C["3. Connect <br/> the AI agent"]
    end
    subgraph SRV["VS Code window on the server"]
        S["4. Status"] --> T["5. Board <br/> test"]
        T --> P["6. Pipeline"]
    end
    C --> S

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class K,C entry
    class I focus
    class S,T,P result
    style PC fill:#1c7ed611,stroke:#1c7ed6,stroke-dasharray:5 5
    style SRV fill:#2f9e4411,stroke:#2f9e44,stroke-dasharray:5 5
```

| Order | Task | Run it in | You are ready when |
|---|---|---|---|
| **1** | `Setup: Copy SSH Key` (not for WSL) | Window on your PC | The login works without a password |
| **2** | `Setup: Install on Server`, or `Setup: Install on WSL` | Window on your PC | It prints `Ready.` |
| **3** | No task: [connect an agent](#connect-an-agent) in a terminal | Your PC | `claude mcp list` shows `linux-dev` |
| **4** | `Main MCP: Status` | Window on the server | The Main MCP is running |
| **5** | `Board Test: Run` with `CT-UART-001` | Window on the server | 0 runs failed |
| **6** | `Pipeline: Run` with `hello` | Window on the server | All steps passed; needs the tools of the [Virtual Board](tools/virtual-board.md) |

For steps 4 to 6, open a second window with **Remote-SSH: Connect to Host** or **WSL: Connect to WSL**, and open a copy of this repository there.

| Only if you need it | Task |
|---|---|
| The local LLM commits and pushes | `Setup: GitHub SSH Key`, in the window on the server |
| Tests start from GitHub issues | No task: create a [GitHub Token](agent-setup.md#github-token) |
| You change the source of this server | `Setup: Install`, then `Test: Pytest`, on Linux or WSL |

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
    An SSH key can push, but not open pull requests or read issues. Issues need the [GitHub MCP](tools/github-mcp.md), and pull requests the GitHub CLI with `gh auth login`.

## All VS Code Tasks

<br/>

| Task | Run it in | Action |
|---|---|---|
| `Setup: Copy SSH Key` | Window on your PC | Let this PC log in to the server |
| **`Setup: Install on Server`** | Window on your PC | Ask for the server, and install or update it through SSH |
| `Setup: Install on WSL` | Window on your PC | The same for WSL on this PC |
| `Setup: GitHub SSH Key` | Window on the server | Let the server push to GitHub |
| `Main MCP: Status` | Window on the server | Show what is in use, and by whom |
| `Main MCP: Restart`, `Main MCP: Log` | Window on the server | Restart the service, or show its last 50 lines |
| `Board Test: List` | Window on the server | Show all tests and your own groups |
| **`Board Test: Run`** | Window on the server | Ask for a Test ID and the number of runs, and run it without hardware (`mock`) |
| `Pipeline: List` | Window on the server | Show the pipelines and their steps |
| **`Pipeline: Run`** | Window on the server | Ask for a pipeline and the number of runs, and run it |
| `Setup: Install` | Linux or WSL | Only to develop this server: create `.venv` and run its tests |
| `Test: Pytest` | Linux or WSL | Only to develop this server: test its source |
| `Firmware: Build Examples` | Linux or WSL | Build `hello.elf` and `crash.elf` in `examples/firmware` |
| `Mkdocs: Serve 8000`, `Mkdocs: Build Strict` | Any | Show this site on port 8000, or build it and fail on warnings |

!!! success "Next"
    Check the [Workspace](workspace.md#check-after-the-installation) and the [Agents and Queue](agents.md#check-after-the-installation). Register your boards in [Device Locks](tools/device-locks.md), or start without hardware on the [Virtual Board](tools/virtual-board.md).
