# Introduction

<br/>

!!! abstract "MCP-based Linux Development Server"
    Give AI agents such as **Claude Code** and **Codex** controlled access to a Linux development server over **MCP**.
    Agents share boards through **device locks**, flash and reset firmware, use UART and GDB, profile code, and explain crashes.
    The agents give commands and analyze; a **Sub Agent**, the local LLM Ollama, does the easy work.
    A **virtual QEMU board** makes all of this work without hardware.

```mermaid
flowchart LR
    AGENT["AI Agent <br/> Claude Code / Codex"] -->|command| MCP["MCP Server"]
    MCP --> LLM["Sub Agent <br/> Local LLM, queue"]
    LLM --> CI["CI / CD / CT <br/> build, flash, test"]
    LLM --> GIT["Git <br/> commit, pull request"]
    LLM --> LOGS["Logs <br/> UART, /proc, /sys"]
    CI & GIT & LOGS --> REPORT["Report"]
    REPORT -.->|analysis| AGENT

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT entry
    class LLM,CI,GIT,LOGS result
    class MCP,REPORT focus
```

<br/>

| Area | Role |
|---|---|
| MCP server | Runs on Linux and serves agents over STDIO, locally or through SSH |
| Device locks | Give one agent at a time exclusive use of a board or instrument |
| Virtual board | Runs Cortex-M3 firmware in QEMU, with flash, reset, and UART |
| Crash analysis | Reports the fault type, its cause, and the instruction that failed |
| Serial and GDB | Connect to real and virtual boards |
| Profiling | Shows where firmware and Linux processes spend their time |
| Pipeline | Builds, deploys, flashes, and tests one step after another, with or without MCP, and reports errors and warnings |
| Local LLM | Runs pipelines, collects logs, commits, and writes pull requests on command of an agent |

!!! note "Current state"
    Real boards support locks, UART, and GDB. Flash, reset, crash dumps, and firmware profiling need the virtual board.

## Where to Start

<br/>

| Goal | Documentation |
|---|---|
| Install Claude Code or Codex | [Set Up AI Agents](agent-setup.md) |
| **Install the server and connect an agent** | [Install and Connect](mcp-server.md) |
| Understand AI Agents, the Sub Agent, and the queue | [Agents and Queue](agents.md) |
| Set up the folders for projects, tools, and results | [Workspace](workspace.md) |
| Find your way in the source code | [Source Structure](source-structure.md) |
| See every tool | [Tool Overview](tools/overview.md) |
| Share boards between agents | [Device Locks](tools/device-locks.md) |
| Run firmware without hardware | [Virtual Board](tools/virtual-board.md) |
| Use a serial port or GDB | [Serial and GDB](tools/serial-and-gdb.md) |
| Find out why firmware crashed | [Crash Analysis](tools/crash-analysis.md) |
| Find slow code | [Profiling](tools/profiling.md) |
| Build, flash, and test in one go | [Pipeline](tools/pipeline.md) |
| Repeat tests from a GitHub issue | [Repeat Tests](tools/repeat-tests.md) |
| Hand work to a local LLM | [Local LLM](tools/local-llm.md) |
| Understand the system | [System Architecture](architecture.md), [Pipeline Plan](pipeline-plan.md) |

## Links

<br/>

| Link | Address |
|---|---|
| :fontawesome-brands-github: **GitHub** | <https://github.com/JeonghunLee/MCP-based-Linux-Development-Server> |
| :fontawesome-solid-user: **My Profile** | <https://jeonghunlee.github.io/project_ai.html#mcp-based-linux-development-server> |
