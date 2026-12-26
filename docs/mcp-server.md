# Install and Connect

<br/>

!!! abstract "Install and Connect"
    Install the MCP server on the Linux development server, then register it with **Claude Code** or **Codex**.
    Next: [MCP Overview](tools/overview.md) · [Virtual Board](tools/virtual-board.md)

```mermaid
flowchart LR
    AGENT["AI Agent <br/> Claude Code / Codex"] -->|STDIO| SSH["SSH"]
    SSH --> SERVER["MCP Server <br/> lnxdev-agent_mcp"]
    SERVER --> DEV["Boards and <br/> equipment"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT entry
    class SSH,DEV result
    class SERVER focus
```

## VS Code Tasks

<br/>

A **VS Code Task** is a command of this repository that you start from a menu instead of typing it: open this repository in VS Code, select **Terminal > Run Task**, and select its name. It asks for what it needs, and can run again without harm.

| Group | Tasks | What for | When |
|---|---|---|---|
| **[Setup Tasks](#setup-tasks)** | `Setup: ...` | Install the server, then [check it](#check-the-installation) | Once, and again for an update |
| [Server Tasks](#server-tasks) | `Main MCP: ...`, `Board Test: ...`, `Pipeline: ...` | Use the installed server | Every day |
| [Documentation Tasks](#documentation-tasks) | `Mkdocs: ...` | Read and check this site | When you read or write pages |
| [Development Tasks](#development-tasks) | `Test: ...`, `Firmware: ...` | Change the source of this server | Only for developers |

### Setup Tasks

They install the server. The whole way, from the installation to the check:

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

Run them in the VS Code window **on your PC**, in this order:

| Order | Task | What it does | It asks for |
|---|---|---|---|
| **1** | `Setup: Copy SSH Key`<br/>not for WSL | Lets your PC log in to the server without a password | The server, and its password once |
| **2** | **`Setup: Install on Server`**, or<br/>**`Setup: Install on WSL`** | Installs the server and the [workspace](workspace.md), and starts the Main MCP | The server; nothing for WSL, which must be named `Ubuntu` |
| **3** | No task: [connect an agent](#connect-an-agent) in a terminal | Registers `lnxdev` with Claude Code or Codex | - |

Two more Setup Tasks are only for special cases:

| Task | Only if | Run it in |
|---|---|---|
| `Setup: GitHub SSH Key` | The local LLM commits and pushes, see [Server to GitHub](#server-to-github) | Window on the server |
| `Setup: Install` | You change the source of this server. It creates `.venv` and runs the tests; it does **not** install the server | Linux or WSL |

### Checklist of the Tools

The installation ends with this checklist. It shows which programs and permissions the server has, and what to type for the missing ones. Run it again at any time in the window **on the server**:

| Task | What it does | Terminal |
|---|---|---|
| **`Setup: Checklist`** | Shows what is there and what is missing. It changes nothing | `lnxdev-config --check` |
| **`Setup: Install Missing Tools`** | Installs all missing Ubuntu packages at once. It asks for your password | `lnxdev-config --check --install` |

!!! question "Why is this important"
    A test needs its programs. If one is missing, the test fails or is skipped, and this looks like a problem of the board. The checklist shows it **before** you search in the wrong place.

!!! example "Screen: the checklist of a server"
    A server in WSL with a real ESP32. The colors were added for this page.

    ![Checklist with groups of tools: almost all are OK, tcpdump and the WaveForms SDK are missing, and usbmon is not possible](imgs/setup_checklist.png)

    | On the screen | Meaning |
    |---|---|
    | First column | `[x]` ready, `[ ]` something to do, `[-]` not needed or not possible here |
    | **Name** | The program or permission |
    | **State** | See the table below |
    | Last column | What you need it for. If you do not need this, you can leave it out |
    | **`To do on the server`** | The commands for everything that is missing. Copy them from here |

| State | Meaning | What to do |
|---|---|---|
| `OK` | It is there, and this account may use it | Nothing |
| **`MISSING`** | It is not installed | `Setup: Install Missing Tools`, or the command at the end of the list |
| **`NO PERMISSION`** | It is installed, but this account may not use it | Decide yourself, then type the command at the end of the list |
| `not needed` | No device in the settings uses it | Nothing |
| `not possible` | The kernel of this server does not have it, such as `usbmon` in WSL | Use a server with Linux and without WSL |

!!! warning "Permissions are never set automatically"
    Some of them let every user of the server see all network packets or USB transfers. So the list only shows the command.

!!! note "What is not an Ubuntu package"
    [ESP-IDF](tools/esp32.md) has a script of its own. WaveForms and the Adept Runtime come [from Digilent](tools/sub-mcp.md#download-the-digilent-packages), and [Ollama](tools/local-llm.md) from its own page.

### Check the Installation

First look at the end of the output of step 2. It must be `Ready.`, and above it `The Main MCP is running`.

Then open a second VS Code window **on the server**, with **Remote-SSH: Connect to Host** or **WSL: Connect to WSL**, and open a copy of this repository there. Run these tasks:

| Order | Check | Task | You should see |
|---|---|---|---|
| **4** | **The Main MCP runs** | `Main MCP: Status` | `The Main MCP is running`, and `idle` for your boards |
| **5** | A test works, without hardware | `Board Test: Run` with `CT-UART-001` | `0 of 1 runs failed` |
| **6** | A whole pipeline works | `Pipeline: Run` with `hello` | `passed` for every step; needs the tools of the [Virtual Board](tools/virtual-board.md) |
| **7** | The agent is connected | No task: `claude mcp list` on your PC | `lnxdev` with `Connected` |

| You see | Cause | What to do |
|---|---|---|
| `Permission denied` in step 2 | The key is not on the server | Run `Setup: Copy SSH Key` again |
| `Python 3.11 or later with venv is required` | It is missing on the server | `sudo apt install python3 python3-venv` on the server |
| The Main MCP does not run | The service has stopped | `Main MCP: Log` shows why, then `Main MCP: Restart` |
| `error` for a board or an instrument | The cable or a program is missing; the reason is in the same line | Connect or install it, then `Main MCP: Status` again |
| `lnxdev` is missing or not connected | The agent is not registered, or uses an old path | [Connect an Agent](#connect-an-agent) again, and start a new conversation |

!!! tip "More checks"
    The folders, the settings, and what to ask the agent are in [Check Workspace](workspace.md#check-after-the-installation).

### Server Tasks

They use the installed server. Run them in the window **on the server**:

| Task | What it does | Terminal |
|---|---|---|
| **`Main MCP: Status`** | Shows what is in use, by whom, and what has an error | `lnxdev-main_mcp status` |
| `Main MCP: Restart` | Restarts the service, for example after a change of `lock_dir` | `systemctl --user restart lnxdev-main_mcp` |
| `Main MCP: Log` | Shows the last 50 lines of the service | `journalctl --user -u lnxdev-main_mcp -n 50` |
| `Board Test: List` | Shows all [tests](pytest_framework.md) and your own groups | `lnxdev-board-test list` |
| **`Board Test: Run`** | Asks for a Test ID and the number of runs, and runs it without hardware (`mock`) | `lnxdev-board-test run CT-UART-001` |
| `Pipeline: List` | Shows the [pipelines](tools/pipeline.md) and their steps | `lnxdev-pipeline list` |
| **`Pipeline: Run`** | Asks for a pipeline and the number of runs, and runs it | `lnxdev-pipeline run hello` |

### Documentation Tasks

Run them in any window, also on Windows. They need the packages of `requirements.txt` in `.venv`:

| Task | What it does |
|---|---|
| **`Mkdocs: Serve 8000`** | Shows this site with the [test results](tests/index.md) on <http://127.0.0.1:8000>, and shows every change at once |
| `Mkdocs: Build Strict` | Builds the site and fails on warnings, before a commit |

### Development Tasks

Run them on Linux or WSL, after `Setup: Install`:

| Task | What it does |
|---|---|
| `Test: Pytest` | Tests the source of this server |
| `Firmware: Build Examples` | Builds `hello.elf` and `crash.elf` in `examples/firmware` |

## Install from the Repository

<br/>

The same installation in a terminal, without VS Code. You clone this repository to your PC, and it installs the server from there. The server gets the programs and the [workspace](workspace.md), but no source.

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

2. Let your PC log in to the server without a password, see [PC to Server](#pc-to-server).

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
| Installs the server | In `~/.local/share/lnxdev-mcp`, with its commands in `~/.local/bin` |
| Creates the workspace | With the files of `mcp/` in this repository; existing files are never changed |
| Creates `devices.toml` and `server.toml` | Only if there are none; `~/.config/lnxdev-mcp/devices.toml` is a link to it |
| **Starts the Main MCP** | As the service `lnxdev-main_mcp` of your account; `systemd` restarts it when it is dead |

!!! tip "Update"
    Run the same command again. It installs your last commit, keeps all files of the server, and restarts the Main MCP. Boards in use stay with the processes that use them.

!!! note "To develop the server"
    `bash scripts/setup.sh` creates a `.venv` in this repository on Linux or WSL and runs the tests. The installed server does not need it.

## Connect an Agent

<br/>

Install the agent first, as in [Setup AI Agents](agent-setup.md). Replace `dev-server` with a host from your `~/.ssh/config`.

=== "Claude Code (SSH)"

    ```bash
    claude mcp add lnxdev -- ssh -T dev-server .local/bin/lnxdev-agent_mcp
    ```

=== "Claude Code (local)"

    ```bash
    claude mcp add lnxdev -- ~/.local/bin/lnxdev-agent_mcp
    ```

=== "Codex (SSH)"

    ```bash
    codex mcp add lnxdev -- ssh -T dev-server .local/bin/lnxdev-agent_mcp
    ```

=== "Codex (local)"

    ```bash
    codex mcp add lnxdev -- ~/.local/bin/lnxdev-agent_mcp
    ```

=== "Windows to WSL"

    Run it in Windows, with your WSL user name and distribution. For Codex, write `codex` instead of `claude`.

    ```powershell
    claude mcp add lnxdev -- wsl.exe -d Ubuntu -- /home/USER/.local/bin/lnxdev-agent_mcp
    ```

!!! warning "SSH key login"
    SSH must log in with a key, because STDIO cannot answer a password prompt. Set it up in [PC to Server](#pc-to-server).

## SSH Keys

<br/>

There are two connections, and each one needs a key:

```mermaid
flowchart LR
    PC["Your PC"] -->|"1. log in <br/> SSH key of the PC"| SRV["DEVELOPMENT <br/> SERVER"]
    SRV -->|"2. commit, push <br/> own key, or shared <br/> GitHub SSH key of the PC"| GH["GitHub"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class PC entry
    class SRV focus
    class GH result
```

### PC to Server

The AI agent and VS Code then log in without a password. Run the task `Setup: Copy SSH Key` on your PC, or:

=== "Linux"

    ```bash
    bash scripts/copy_ssh_key.sh dev-server
    ```

=== "Windows"

    ```powershell
    powershell -ExecutionPolicy Bypass -File scripts/copy_ssh_key.ps1 dev-server
    ```

### Server to GitHub

The remote server needs a GitHub SSH key to push. It can have **its own key**, or **share the GitHub SSH key of your PC** over the remote connection (SSH or VS Code Remote-SSH). Choose one for each repository:

| | **Own key of the server** | **Share the GitHub SSH key of your PC with the remote server** |
|---|---|---|
| How | The server has its own deploy key | The remote server uses the key of your PC while you are connected (*SSH agent forwarding*) |
| **Works without you** | **Yes**: the local LLM and `cron` can push at night | No, only while you are logged in |
| Reaches | Only this one repository | Every repository of your GitHub account |
| Private key | A second one, on the server | Stays on your PC, and is never copied |
| Use it for | **The local LLM and automatic work** | Your own `git push` in a terminal on the server |

=== "Own key of the server"

    1. Run the task `Setup: GitHub SSH Key` in the window on the server, or the script. It asks for the Git name and email if they are missing, and shows a public key.

        ```bash
        bash scripts/setup_github_ssh.sh
        ```

    2. Add the key on the GitHub page that it names, and turn on **Allow write access**.
    3. Press Enter. The script checks that the server can push.

=== "Share the GitHub SSH key of your PC"

    The remote server then pushes to GitHub with the key of your PC. The key itself stays on your PC.

    1. On your PC, load your GitHub key into the SSH agent. On Windows, start the agent once in PowerShell as administrator: `Set-Service ssh-agent -StartupType Automatic; Start-Service ssh-agent`

        ```bash
        ssh-add ~/.ssh/id_ed25519      # the key that GitHub knows
        ssh -T git@github.com          # shows your GitHub name
        ```

    2. Allow it for this one server in `~/.ssh/config` on your PC:

        ```text
        Host dev-server
            ForwardAgent yes
        ```

    3. Connect again, with `ssh dev-server` or **Remote-SSH: Connect to Host**, and check it on the remote server:

        ```bash
        ssh-add -l                     # shows the key of your PC
        ssh -T git@github.com          # shows your GitHub name
        ```

    4. The address of the repository must begin with `git@`. If the server had its own key before, remove that setting, because Git would use only that key:

        ```bash
        git remote set-url origin git@github.com:OWNER/REPOSITORY.git
        git config --unset core.sshCommand
        ```

!!! danger "Share a key only with a server that you trust"
    While you are connected, an administrator of the server, and every program of your account there, can use the key for all of your repositories. This includes AI agents. Never write `ForwardAgent yes` under `Host *`.

!!! info "Private keys stay where they are"
    No private key is copied in either way. To revoke the own key of the server, delete it in the repository under **Settings > Deploy keys**.

!!! note "WSL on this PC"
    Agent forwarding is only for SSH. WSL needs its own key.

!!! note "Pull requests need more"
    An SSH key can push, but not open pull requests or read issues. Issues need the [GitHub MCP](tools/github-mcp.md), and pull requests the GitHub CLI with `gh auth login`.

!!! success "Next"
    Check the [workspace](workspace.md#check-after-the-installation). Register your boards in [Device Locks](tools/device-locks.md), or start without hardware on the [Virtual Board](tools/virtual-board.md).
