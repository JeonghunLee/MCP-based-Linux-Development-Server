# Set Up AI Agents

<br/>

!!! abstract "Set Up AI Agents"
    Install **Claude Code** and **Codex**, sign in, connect them to the MCP server, and give them their first task.
    Next: [Install and Connect](mcp-server.md) · [Agents and Queue](agents.md)

```mermaid
flowchart LR
    INSTALL["Install <br/> Claude Code / Codex"] --> LOGIN["Sign in"]
    LOGIN --> CONNECT["Connect <br/> linux-dev MCP server"]
    CONNECT --> USE["Give a task <br/> in plain words"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class INSTALL,LOGIN entry
    class CONNECT focus
    class USE result
```

## Install an Agent

<br/>

Install it on the machine where you type: your PC, or the Linux server if you work there over SSH. One agent is enough to start.

=== "Claude Code"

    1. Install it.

        Linux or WSL:

        ```bash
        curl -fsSL https://claude.ai/install.sh | bash
        ```

        Windows PowerShell:

        ```powershell
        irm https://claude.ai/install.ps1 | iex
        ```

    2. Open a new terminal and check it.

        ```bash
        claude --version
        ```

    3. Start it in the project, and sign in when it asks.

        ```bash
        cd ~/workspace/project-main
        claude
        ```

=== "Codex"

    1. Install it.

        Linux or WSL:

        ```bash
        curl -fsSL https://chatgpt.com/codex/install.sh | sh
        ```

        Windows PowerShell:

        ```powershell
        irm https://chatgpt.com/codex/install.ps1 | iex
        ```

    2. Open a new terminal and check it.

        ```bash
        codex --version
        ```

    3. Start it in the project, and sign in when it asks.

        ```bash
        cd ~/workspace/project-main
        codex
        ```

!!! info "Official guides"
    [Claude Code](https://code.claude.com/docs/en/setup) · [Codex](https://github.com/openai/codex) for other systems, accounts, and problems during installation.

## Install in VS Code

<br/>

The extensions add a chat panel next to your files.

| Agent | Extension | Command |
|---|---|---|
| Claude Code | `anthropic.claude-code` | `code --install-extension anthropic.claude-code` |
| Codex | `openai.chatgpt` | `code --install-extension openai.chatgpt` |

!!! tip "Install the command line too"
    The commands that connect the MCP server, `claude mcp add` and `codex mcp add`, need it. The extension on the same machine uses the same settings.

!!! note "Remote-SSH and WSL"
    In a remote window, install the extension in that window. The agent then runs on the remote machine and needs its own connection to the server.

## Connect the MCP Server

<br/>

1. Install the server, as in [Install](mcp-server.md#install).
2. Register it with the command for your agent in [Connect an Agent](mcp-server.md#connect-an-agent).
3. Check the connection.

    ```bash
    claude mcp list
    codex mcp list
    ```

4. Start a **new conversation**. Agents load the tools only when a conversation starts.

!!! success "Result"
    `claude mcp list` shows `linux-dev` as connected. `codex mcp list` shows only that it is registered, so ask Codex to list the devices.

## Use an Agent

<br/>

Write what you want in plain words, in any language. The agent chooses the tools, and asks before it runs something that needs your approval.

| Goal | Prompt |
|---|---|
| **Check the setup** | Show the devices of linux-dev and whether the local LLM is ready. |
| Build and test | Lock sim-1, run the hello pipeline in project-claude, and explain any failure. Then unlock it. |
| Find a rare failure | Repeat the hello pipeline 50 times on sim-1 and tell me how likely it fails. |
| Hand over easy work | Let the local LLM summarize this log, and continue with the fix meanwhile. |
| Review | You are a reviewer. Review this branch against main, and change nothing. |

!!! info "Project rules"
    Both agents read `AGENTS.md` at the start; Claude Code finds it through `CLAUDE.md`. Put rules there that every conversation needs, instead of repeating them in prompts.

!!! warning "Before you approve"
    Read what the agent wants to run, above all for flash, reset, and power control of a real board. Never put passwords or tokens in a prompt.

## Troubleshooting

<br/>

| Problem | Solution |
|---|---|
| `claude` or `codex` is not found | Open a new terminal, so that it loads the new `PATH` |
| The `linux-dev` tools are missing | Start a new conversation, then check `claude mcp list` or `codex mcp list` |
| The server does not connect over SSH | It must not ask for a password. Copy your key, as in [SSH Keys](mcp-server.md#ssh-keys) |
| Claude Code finds the server only in one project | `claude mcp add` registers it for the current project. Add `--scope user` for all projects |

!!! success "Next"
    Install the server in [Install and Connect](mcp-server.md), then learn who does what in [Agents and Queue](agents.md). Set up the Sub Agent in [Local LLM](tools/local-llm.md#configure).
