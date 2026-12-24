# Introduction

<br/>

!!! abstract "MCP-based Linux Development Server"
    Give AI agents such as **Claude Code** and **Codex** controlled access to a Linux development server over **MCP**.
    Agents share boards through **device locks**, flash and reset firmware, use UART and GDB, profile code, and explain crashes.
    All easy work goes to a **local LLM** that the agent controls.
    A **virtual QEMU board** makes all of this work without hardware.

```mermaid
flowchart LR
    AGENT["AI Agent <br/> Claude Code / Codex"] --> MCP["MCP Server"]
    MCP -->|easy work| LLM["Local LLM <br/> Ollama"]
    MCP --> CI["CI <br/> Build"]
    CI --> CD["CD <br/> Deploy, flash"]
    CD --> CT["CT <br/> Parallel tests"]
    CT --> ISSUES["Errors and <br/> warnings"]
    ISSUES -.->|analyze and fix| AGENT

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class AGENT,LLM entry
    class CI,CD,CT result
    class MCP,ISSUES focus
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
| Pipeline | Builds, deploys, flashes, and tests in parallel, and reports errors and warnings |
| Local LLM | Does the easy work for the agent, using Ollama |

!!! note "Current state"
    Real boards support locks, UART, and GDB. Flash, reset, crash dumps, and firmware profiling need the virtual board.

## Where to Start

<br/>

| Goal | Documentation |
|---|---|
| **Install the server and connect an agent** | [Install and Connect](mcp-server.md) |
| Let several agents work in parallel | [Workspace](workspace.md) |
| See every tool | [Tool Overview](tools/overview.md) |
| Share boards between agents | [Device Locks](tools/device-locks.md) |
| Run firmware without hardware | [Virtual Board](tools/virtual-board.md) |
| Use a serial port or GDB | [Serial and GDB](tools/serial-and-gdb.md) |
| Find out why firmware crashed | [Crash Analysis](tools/crash-analysis.md) |
| Find slow code | [Profiling](tools/profiling.md) |
| Build, flash, and test in one go | [Pipeline](tools/pipeline.md) |
| Repeat tests from a GitHub issue | [Repeat Tests](tools/repeat-tests.md) |
| Hand work to a local LLM | [Local LLM](tools/local-llm.md) |
| Understand the system | [System Architecture](architecture.md) |

## Links

<br/>

| Link | Address |
|---|---|
| :fontawesome-brands-github: **GitHub** | <https://github.com/JeonghunLee/MCP-based-Linux-Development-Server> |
| :fontawesome-solid-user: **My Profile** | <https://jeonghunlee.github.io/project_ai.html#mcp-based-linux-development-server> |
