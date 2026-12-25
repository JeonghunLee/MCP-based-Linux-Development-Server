# Agents and Queue

<br/>

!!! abstract "Agents and Queue"
    **AI Agents** (Claude Code, Codex) command and analyze. The **Sub Agent**, a local LLM, does the easy work that waits in a shared **Queue**.
    Set up the Sub Agent in [Local LLM](tools/local-llm.md#set-up).

```mermaid
flowchart LR
    CL["AI Agent <br/> Claude Code"] -->|request| QUEUE["Queue <br/> FIFO or priority"]
    CX["AI Agent <br/> Codex"] -->|request| QUEUE
    QUEUE --> SUB["Sub Agent <br/> Local LLM"]
    SUB --> REPORT["Report <br/> results and failure rate"]
    REPORT -.->|analysis| CL
    REPORT -.->|analysis| CX

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class CL,CX entry
    class SUB,REPORT result
    class QUEUE focus
```

## Check After the Installation

<br/>

| Check | How | You should see |
|---|---|---|
| **The Main MCP runs** | On the server: `linux-dev-main status` | `The Main MCP is running` |
| It starts again by itself | On the server: `systemctl --user is-enabled linux-dev-main` | `enabled` |
| **The agent is connected** | Ask it: "Show the devices of linux-dev" | Your boards and `sim-1` |
| The local LLM is ready, if you use it | Ask it: "Is the local LLM ready?" | The configured model is installed |
| The queue is empty | Ask it: "Who uses the local LLM now?" | No waiting job |

## Who Does What

<br/>

| | AI Agent | Sub Agent |
|---|---|---|
| Who | Claude Code, Codex | Local LLM (Ollama) |
| Task | Command, analysis, difficult development, review | All easy work: CI/CD/CT, repeated tests, Git, logs |
| Works on | What the errors and warnings point to | One request from the queue at a time |
| Decides | What to do, and what a result means | Nothing; it reports results unchanged |

## Roles of the AI Agents

<br/>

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

## Queue

<br/>

All AI Agents share one queue, so the Sub Agent works in parallel with them.

| Order | Next request |
|---|---|
| `fifo` | The oldest one |
| `priority` | `high`, then `normal`, then `low`; the oldest one first within each |

| Queue | What the AI Agent does |
|---|---|
| Short | Hands the work over and continues with its own |
| Long | Gets the answer that the Sub Agent is busy, and does the task itself |

!!! info "Boards"
    The Sub Agent also locks the board. If two agents ask for tests on the same board, the second job waits for its turn. See [Device Locks](tools/device-locks.md#who-locks).

`get_local_llm_jobs` shows the queue. Every request keeps the agent, the time, the request, and each result with its time:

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
```

!!! success "Next"
    Look at all tools in the [Tool Overview](tools/overview.md), and hand over work with the [Local LLM](tools/local-llm.md) tools.
