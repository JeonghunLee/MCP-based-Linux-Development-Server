# Setup AI Agents

<br/>

!!! abstract "Setup AI Agents"
    Install **Claude Code** and **Codex**, sign in, connect them to the MCP server, and give them their first task.
    Next: [Install and Connect](mcp-server.md) · [Setup GitHub](github-setup.md)

```mermaid
flowchart LR
    INSTALL["Install <br/> Claude Code / Codex"] --> LOGIN["Sign in"]
    LOGIN --> CONNECT["Connect <br/> lnxdev MCP server"]
    CONNECT --> USE["Give a task <br/> in plain words"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class INSTALL,LOGIN entry
    class CONNECT focus
    class USE result
```

## Install and Connect

<br/>

Install one agent, then connect it to the server.

### Install an Agent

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

### Install in VS Code

The extensions add a chat panel next to your files.

| Agent | Extension | Command |
|---|---|---|
| Claude Code | `anthropic.claude-code` | `code --install-extension anthropic.claude-code` |
| Codex | `openai.chatgpt` | `code --install-extension openai.chatgpt` |

!!! tip "Install the command line too"
    The commands that connect the MCP server, `claude mcp add` and `codex mcp add`, need it. The extension on the same machine uses the same settings.

!!! note "Remote-SSH and WSL"
    In a remote window, install the extension in that window. The agent then runs on the remote machine and needs its own connection to the server.

### Connect the MCP Server

1. Install the server, as in [Install](mcp-server.md#install-from-the-repository).
2. Register it with the command for your agent in [Connect an Agent](mcp-server.md#connect-an-agent).
3. Check the connection.

    ```bash
    claude mcp list
    codex mcp list
    ```

4. Start a **new conversation**. Agents load the tools only when a conversation starts.

!!! success "Result"
    `claude mcp list` shows `lnxdev` as connected. `codex mcp list` shows only that it is registered, so ask Codex to list the devices.

## Use an Agent

<br/>

Write what you want in plain words, in any language. The agent chooses the tools, and asks before it runs something that needs your approval.

| Goal | Prompt |
|---|---|
| **Check the setup** | Show the devices of lnxdev and whether the local LLM is ready. |
| Build and test | Let the local LLM run the hello pipeline, and explain any failure. |
| Find a rare failure | Repeat the hello pipeline 50 times and tell me how likely it fails. |
| Hand over easy work | Let the local LLM summarize this log, and continue with the fix meanwhile. |
| Review | You are a reviewer. Review this branch against main, and change nothing. |

!!! info "Project rules"
    Both agents read `AGENTS.md` at the start; Claude Code finds it through `CLAUDE.md`. Put rules there that every conversation needs, instead of repeating them in prompts.

!!! warning "Before you approve"
    Read what the agent wants to run, above all for flash, reset, and power control of a real board. Never put passwords or tokens in a prompt.

### Roles of the AI Agents

You give each AI Agent a role in the prompt. An agent can change its role, and both can have the same one.

| Role | Work | Project |
|---|---|---|
| Developer | Designs and writes the change | `project-main` or the source of this server, on a work branch |
| Reviewer | Looks for mistakes and other solutions, and changes nothing | Reads the branch of the developer |
| Analyst | Finds the root cause from the reports of the Sub Agent | None |

| Way of working | When | How |
|---|---|---|
| Split | The tasks are independent | Each agent gets its own project, or its own branch in the same project, one agent after the other |
| Develop and review | A normal change | One agent is the developer, the other the reviewer |
| **Two reviewers** | An important or unclear change | Both review the same branch independently |
| Same task twice | The best solution is unknown | Both develop it one after the other, each on its own branch, and you choose |

!!! tip "Why two reviewers"
    Claude Code and Codex are different models, so they notice different problems. What both report is probably real, and where they disagree, look yourself.

!!! example "Prompt for both agents"
    You are a reviewer. Review the branch feat/uart-timeout against main, and write your findings to ~/workspace/result/reviews/uart-timeout-claude.md. Do not read the review of the other agent before yours is finished.

!!! warning "Keep the first reviews independent"
    An agent that has read the other review tends to agree with it. Compare the two only after both are finished.

## Troubleshooting

<br/>

| Problem | Solution |
|---|---|
| `claude` or `codex` is not found | Open a new terminal, so that it loads the new `PATH` |
| The `lnxdev` tools are missing | Start a new conversation, then check `claude mcp list` or `codex mcp list` |
| The server does not connect over SSH | It must not ask for a password. Copy your key, as in [PC to Server](mcp-server.md#pc-to-server) |
| Claude Code finds the server only in one project | `claude mcp add` registers it for the current project. Add `--scope user` for all projects |

!!! success "Next"
    Install the server in [Install and Connect](mcp-server.md), then check the [workspace](workspace.md#check-after-the-installation). Prepare the Sub Agent in [Local LLM](tools/local-llm.md#setup).
