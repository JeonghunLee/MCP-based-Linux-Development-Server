# Local LLM

<br/>

!!! abstract "Local LLM"
    **All easy work** goes to a local LLM served by [Ollama](https://ollama.com): summaries, extraction, drafts, simple code, and tests.
    The local LLM is a **tool that the agent controls**, not an agent. It cannot call tools or reach a device.

```mermaid
flowchart LR
    AGENT["AI Agent <br/> plans and reviews"] -->|ask_local_llm| MCP["MCP Server"]
    AGENT -->|meanwhile| WORK["Other work <br/> code, build, boards"]
    FILES["Logs and files"] --> MCP
    MCP -->|one part at a time| LLM["Local LLM <br/> Ollama"]
    LLM -->|get_local_llm_result| AGENT
    LLM -->|output_file| WT["project-ollama"]
    WT -->|review the diff| AGENT

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT,FILES entry
    class MCP,WORK,WT result
    class LLM focus
```

## Configure

<br/>

1. Install a model on the machine that runs Ollama.

    ```bash
    ollama pull deepseek-r1:7b
    ```

2. Add it to `~/.config/linux-dev-mcp/devices.toml`.

    ```toml
    [local_llm]
    url = "http://127.0.0.1:11434"
    model = "deepseek-r1:7b"
    context_tokens = 8192
    timeout_seconds = 300
    parallel_jobs = 1
    think = false
    output_dir = "~/workspace/project-ollama"
    ```

| Setting | Default | Meaning |
|---|---|---|
| **`model`** | required | Any model that `ollama list` shows; one call can name another |
| `url` | `http://127.0.0.1:11434` | Address of Ollama, on this or another machine |
| `context_tokens` | `8192` | Input and answer together; more needs more GPU memory |
| `timeout_seconds` | `300` | Longest time for one job |
| `parallel_jobs` | `1` | Jobs that run at the same time; Ollama also needs `OLLAMA_NUM_PARALLEL` and enough GPU memory |
| `think` | `false` | Let the model reason first: slower, sometimes better |
| `output_dir` | none | The only directory that it may write files to, such as the `project-ollama` worktree |

!!! tip "Change the model at any time"
    Edit the file. The next call uses the new settings, without a restart.

!!! note "Models that always reason"
    `deepseek-r1` can reason even with `think = false`, which takes time and context. A model without reasoning answers faster.

## Division of Work

<br/>

| Local LLM | AI agent |
|---|---|
| Summarize, extract, and classify logs | Find the root cause and decide on the fix |
| Draft comments, documentation, and commit messages | Architecture and changes that span several files |
| Write simple functions, tests, and repetitive code | Difficult code, and review of every draft |
| Convert and reformat text | Hardware operations, Git, and pull requests |

!!! info "Agents know this rule"
    The MCP server sends it to every agent that connects, and `AGENTS.md` describes it in detail.

## Delegate Work

<br/>

!!! example "Prompt"
    Let the local LLM list every warning and error in /home/me/logs/build.log, then check the important ones yourself.

| Behavior | Detail |
|---|---|
| Background | `ask_local_llm` returns a job number at once; the agent works on and collects the answers later |
| Several jobs | Wait for their turn; `parallel_jobs` sets how many run at the same time |
| End | Jobs end when the agent disconnects |
| Files | The server reads them, so the agent does not spend its own context on them |
| Files to write | `output_file` replaces a file in `output_dir`; the agent reviews the diff instead of retyping the text |
| Long input | Split at line ends; every part gets its own answer with its line numbers. Input for `output_file` must fit at once |
| Time limit | Finished answers are kept, and `unprocessed` lists the parts that are left |
| Limits | Text files up to 1 MiB and 50 parts per job |

!!! warning "Answers are drafts"
    A small model can miss lines or invent details. The agent checks important facts at the source.

!!! danger "Files are sent to the configured address"
    Use an Ollama server that you trust. Hidden files and directories, such as `.env` and `.ssh`, are refused.

## Ollama on Windows, Server in WSL

<br/>

By default, WSL cannot reach an Ollama that listens on `127.0.0.1` of Windows. On Windows 11, let both share one network:

1. Add this to `%USERPROFILE%\.wslconfig`.

    ```ini
    [wsl2]
    networkingMode=mirrored
    ```

2. Run `wsl --shutdown` in PowerShell, then open WSL again. This stops everything that runs in WSL.

3. Check the connection from WSL.

    ```bash
    curl http://127.0.0.1:11434/api/version
    ```

!!! success "Next"
    See every tool in [Tool Overview](overview.md).
