# GitHub MCP

<br/>

!!! abstract "GitHub MCP"
    Reads and writes the **issues** of the repository, for the AI agents and for [Repeat Tests](repeat-tests.md).
    It is the [official GitHub MCP](https://github.com/github/github-mcp-server); this project only installs it and limits what it may do.

```mermaid
flowchart LR
    AG["AI Agent"] --> LD["linux-dev-mcp <br/> boards, pipelines"]
    AG --> GH["GITHUB MCP <br/> official <br/> issues"]
    RUN["linux-dev-mcp-issues <br/> repeats pipelines"] --> GH
    GH --> WEB["GitHub issues"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class AG,RUN entry
    class GH focus
    class LD mcp
    class WEB result
```

| | GitHub MCP | The other [Sub MCPs](sub-mcp.md) |
|---|---|---|
| **Work** | Issues; pull requests only if you allow them | Boards, instruments, builds, logs |
| Who wrote it | GitHub | This project |
| Connected to | The AI agent and the issue runner directly | The [Main MCP](main-mcp.md) |
| Status in `get_mcp_status` | No | Yes |
| Lock and queue | Not needed: it uses no board | Yes |

## Set Up

<br/>

| Step | Command |
|---|---|
| **1. Install it** into `mcp/tools/` | `~/.local/bin/linux-dev-github-mcp install` |
| 2. Create a token | On GitHub: **Settings**, **Developer settings**, **Fine-grained tokens**; only this repository, **Issues: Read and write**; for the [Test Results](../tests/index.md) also **Contents: Read and write** |
| 3. Save it | `install -m 600 /dev/null ~/.config/linux-dev-mcp/github-token`, then paste it with an editor |
| 4. Connect an agent | Like `linux-dev`, with the command `~/.local/bin/linux-dev-github-mcp` |

Without a token, an agent can still use it: GitHub then asks you to log in with the browser, again after each start.

**Pull requests are off.** Turn them on in `server.toml` only if you want them; the token then also needs **Pull requests: Read and write**:

```toml
[github]
toolsets = ["issues", "pull_requests"]
```

!!! danger "Keep the token out of files that are shared"
    Never write it into `mcp/configs/`, a repository, or the settings of an agent. The file must be readable only by you, or it is refused.

!!! success "Next"
    Start tests from an issue with [Repeat Tests](repeat-tests.md).
