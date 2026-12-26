# Local LLM

<br/>

!!! abstract "Local LLM"
    Claude Code and Codex **command and analyze**. A local LLM served by [Ollama](https://ollama.com) does **all easy work** in parallel: CI/CD/CT, Git, and logs.
    All agents share its queue, and it reports who asked, when, what, and every result.

## What Is the Local LLM

<br/>

The local LLM is a language model that runs **on your own machine** instead of in the cloud. Here it is the **Sub Agent**: it does the easy work that Claude Code or Codex gives it, and reports back.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    AGENT["AI Agent"]
    MAIN["MAIN MCP <br/> registers, reports"]
    subgraph Link["Local LLM MCP"]
        RQ["REQUEST QUEUE <br/> FIFO or Priority"]
        RS["RESPONSE QUEUE <br/> FIFO"]
        ST["STATUS <br/> idle, busy, error"]
    end
    LLM["LOCAL LLM: Sub Agent <br/> plans the work <br/> sorts and summarizes"]
    PIPE["1. PIPELINE RUNNER <br/> CI / CD / CT <br/> repeated tests"]
    SUB["2. SUB MCP <br/> single jobs: Git, <br/> logs, profiles"]
    TOOLS["Linux native tools"]
    AGENT -->|request| MAIN
    AGENT a1@<-->|response, status| MAIN
    MAIN -->|request| RQ --> LLM
    %% Drawn from left to right for the layout, with only the left arrowhead
    MAIN b1@<-->|plan, report| RS
    RS b2@<--> LLM
    MAIN b3@<-->|status| ST
    ST b4@<--> LLM
    MAIN <-->|registered plan| PIPE & SUB
    PIPE & SUB <--> TOOLS

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    classDef back marker-end:none
    class AGENT,LLM entry
    class MAIN,PIPE,SUB focus
    class RQ,RS,ST mcp
    class TOOLS native
    class a1,b1,b2,b3,b4 back
    style Link fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

| | Direction | Content | Today |
|---|---|---|---|
| **Request** | AI agent to local LLM | What to run, how often, and which logs to read | `delegate_work`, `collect_logs`, `ask_local_llm` |
| **Response** | Local LLM to AI agent | The result, the failure rate, and a summary | `get_delegated_work`, `get_local_llm_result`, `get_local_llm_report` |
| **Status** | Local LLM to AI agent, at any time | `idle`, `busy`, or `error` when Ollama does not answer or the model is missing; the waiting jobs | `get_mcp_status`, `get_local_llm_jobs` |

!!! info "What works today"
    The two queues and the Local LLM MCP, a process of its own, work as in the picture: every text that the model reads or writes goes through them. The pipelines, commits, and logs of a job are still started by the server that the agent is connected to.

### Why Use It

| Reason | What it means |
|---|---|
| **Fewer tokens** | Claude Code and Codex read a short report instead of long logs |
| **Work in parallel** | It repeats tests and collects logs while the AI agent writes code |
| Data stays local | The model reads the logs on your machine; only what the AI agent opens goes to the cloud |
| No cost for each request | Repeated work can go on during the night |

!!! warning "Its answers can be wrong"
    A small model makes more mistakes. The AI agent checks important facts and finds the root cause itself.

### Division of Work

| Local LLM (Ollama) | AI agent (Claude Code / Codex) |
|---|---|
| Run and repeat pipelines: build, deploy, flash, test | Decide what to run, and find the root cause of failures |
| Collect UART logs, `/proc`, and `/sys` | Analyze what the errors and warnings point to |
| Commit, push, and write pull requests | Decide when to commit, check the diff, and merge |
| Summaries, documentation, simple code and tests | Architecture, difficult code, and review |

!!! info "Agents know these rules"
    The MCP server sends them to every agent that connects, and `AGENTS.md` describes them in detail.

!!! note "The model never chooses a command"
    Programs run the pipeline, Git, and the log collection. The model writes only texts, such as summaries and commit messages, so a wrong answer cannot start a wrong command.

### Place in the System

The local LLM has the same **two ways** to the tools as an AI agent, and no third one:

| | **1. Pipeline** | 2. Sub MCP |
|---|---|---|
| For | Known steps, often repeated: CI, CD, CT | A single job: commit, push, read a log, take a profile |
| Native tools are used by | The [Pipeline Runner](pipeline.md), directly | The [Sub MCP](sub-mcp.md) of the area |
| Today | `delegate_work` starts the pipeline | `collect_logs` reads the UART through the Target Board MCP, and files itself. Commit and push run inside the server `lnxdev-agent_mcp`, because the Git MCP is only planned |

The local LLM is not an MCP server. It is the Sub Agent of the AI agents, and the Local LLM MCP, a [Sub MCP](sub-mcp.md), only connects it. In the finished system it also registers pipelines:

--8<-- "README.md:local-llm"

## Setup

<br/>

### Install a Model

1. Install a model on the machine that runs Ollama.

    ```bash
    ollama pull qwen3.5:4b
    ```

2. Set it in `~/workspace/mcp/configs/server.toml`.

    ```toml
    [local_llm]
    url = "http://127.0.0.1:11434"
    model = "qwen3.5:4b"
    context_tokens = 8192
    timeout_seconds = 300
    parallel_jobs = 1
    queue = "fifo"
    queue_limit = 3
    think = false
    output_dir = "~/workspace/result/drafts"
    ```

### Settings

| Setting | Default | Meaning |
|---|---|---|
| **`model`** | required | Any model that `ollama list` shows; one call can name another |
| `url` | `http://127.0.0.1:11434` | Address of Ollama, on this or another machine |
| `context_tokens` | `8192` | Input and answer together; more needs more GPU memory |
| `timeout_seconds` | `300` | Longest time for one job |
| `parallel_jobs` | `1` | Jobs that run at the same time; Ollama also needs `OLLAMA_NUM_PARALLEL` and enough GPU memory |
| `queue` | `"fifo"` | `"fifo"`: in the order of the requests. `"priority"`: high, then normal, then low |
| `queue_limit` | `3` | With this many waiting jobs, new ones are refused and the agent does the work itself |
| `think` | `false` | Let the model reason first: slower, sometimes better |
| `output_dir` | none | The only directory that it may write files to, such as `result/drafts` in the [workspace](../workspace.md) |

!!! tip "Change the model at any time"
    Edit the file. The next call uses the new settings, without a restart.

### Which Model

Three models had the same four tasks of this server: one summary of errors, and three commit messages. The graphics card had 6 GB of memory.

| Model | Size | Summary | Commit message | Right form |
|---|---|---|---|---|
| **`qwen3.5:4b`** | 3.3 GB | 26 s, of which 16 s to load | **3 to 4 s** | **3 of 3** |
| `qwen2.5-coder:7b` | 4.7 GB | 28 s, of which 16 s to load | 3 to 5 s | 2 of 3 |
| `deepseek-r1:7b` | 4.7 GB | 55 s, of which 12 s to load | 17 to 24 s | 2 of 3 |

`deepseek-r1` reasons even with `think = false`, which takes time and context, and easy work gains little from it.

!!! warning "None of them counts well"
    All three gave wrong counts in the summary. Use the numbers in `report.md`, which a program has counted. Four tasks are a small sample: with other hardware or texts, compare again.

### Ollama on Windows, Server in WSL

By default, WSL cannot reach an Ollama that listens on `127.0.0.1` of Windows. On Windows 11, let both share one network:

1. Add this to `%USERPROFILE%\.wslconfig`.

    ```ini
    [wsl2]
    networkingMode=mirrored
    ```

2. Run `wsl --shutdown` in PowerShell, then open WSL again.

    !!! danger "Only in WSL: this stops everything"
        Running tests, the Main MCP, and the connections to the boards end. See [Commands That Only WSL Needs](../why-linux.md#commands-that-only-wsl-needs).

3. Check the connection from WSL.

    ```bash
    curl http://127.0.0.1:11434/api/version
    ```

## Use It

<br/>

### Delegate Work

| Tool | Work |
|---|---|
| `delegate_work` | Run a [pipeline](pipeline.md) once or many times, summarize its logs, and optionally commit and push; with `continuous`, it only tests again while the source stays the same |
| `collect_logs` | Read the UART log of a locked board, or listen to its serial port; read `/proc`, `/sys`, and log files, and check them |
| `ask_local_llm` | Any other easy task on text or files |

!!! example "Prompt"
    Let the local LLM run the hello pipeline, and commit it if everything passes.

!!! example "Prompt"
    Let the local LLM list every warning and error in /home/me/logs/build.log, then check the important ones yourself.

### Behavior and Limits

| Behavior | Detail |
|---|---|
| Background | `ask_local_llm` returns a job number at once; the agent works on and collects the answers later |
| Device | The job locks it, waits while it is in use, and releases it after the runs |
| End | Jobs end when the agent disconnects |
| Files | The server reads them, so the agent does not spend its own context on them |
| Files to write | `output_file` replaces a file in `output_dir`; the agent reviews the diff instead of retyping the text |
| Long input | Split at line ends; every part gets its own answer with its line numbers. Input for `output_file` must fit at once |
| Time limit | Finished answers are kept, and `unprocessed` lists the parts that are left |
| Limits | Text files up to 1 MiB and 50 parts per job |

!!! tip "Find failures that happen only sometimes"
    Ask for repeated runs, for example 50. The result has the failure rate, its likely range (95 % confidence), and the failures of each step.
    No failure in 50 runs still means a rate of up to about 7 %.

!!! warning "Commits"
    `delegate_work` commits the changes that were there when it started, only if every run passed, and never on `main`. It refuses files that look like secrets, such as `.env` and private keys.

!!! warning "Answers are drafts"
    A small model can miss lines or invent details. The agent checks important facts at the source.

!!! danger "Files are sent to the configured address"
    Use an Ollama server that you trust. Hidden files and directories, such as `.env` and `.ssh`, are refused.

### Write Pull Requests

`lnxdev-mcp-pr` gives the commits and the diff of the current branch to Ollama, which writes the title and the summary.

1. Write a draft. The first line of the file is the title.

    ```bash
    lnxdev-mcp-pr --issue 12 --output /tmp/pr.md
    ```

2. Review it. Correct mistakes and fill in the verification.

3. Push the branch and open a draft pull request. This needs the GitHub CLI and `gh auth login`.

    ```bash
    lnxdev-mcp-pr --create --from-file /tmp/pr.md
    ```

!!! note "Large changes"
    Only the start of a long diff fits into the context, so the summary relies on the commit messages.

## Queue and Reports

<br/>

### Queue

All AI agents share one queue. Its order is the setting [`queue`](#settings).

| Queue | What happens |
|---|---|
| Short | The job waits for its turn, and the agent does other work in parallel |
| Long (`queue_limit` jobs waiting) | The call fails at once, and the agent does the task itself |
| Agent disconnects | Its open jobs are recorded as interrupted and leave the queue; the model stops working on them |
| Local LLM MCP ends or hangs | The Main MCP starts it again and repeats the request once |
| Main MCP restarts | No request is lost: the clients submit again what has no response yet |

Pipelines do not wait for the model. They wait only while another job uses the same [device](device-locks.md#who-locks); the texts that the model writes wait in the queue.

### Reports

`get_local_llm_report` returns the request and every result with its time. The logs in it are unchanged.

```text
A. AI Agent: codex
B. Date and Time: 2026-01-15 10:00:01 +0900
C. Request
   1. Request: check the serial log and the memory of the server
   1. Request Time: 2026-01-15 10:00:00 +0900
D. Result (finished)
   1. Result: UART log of board-a
      boot
      ERROR i2c timeout
   1. Result Time: 2026-01-15 10:00:01 +0900
   2. Result: /proc/meminfo
      MemTotal:       16314232 kB
   2. Result Time: 2026-01-15 10:00:01 +0900
```

With `result_dir`, reports are also saved in `result/reports`. A result keeps its last 4000 characters.

!!! example "Prompt"
    Let the local LLM check its serial log, /proc/meminfo, and /proc/interrupts for problems.

!!! warning "Check the answers"
    Results named "Answer about ..." are written by the model and can be wrong. In a test it took a process ID in `/proc/loadavg` for the available memory. Compare important values with the unchanged log above the answer.

!!! success "Next"
    See every tool in [MCP Overview](overview.md).
