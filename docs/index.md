# System Architecture

<br/>

!!! abstract "System Architecture"
    An introduction, the whole system in one picture, and then each area in a picture of its own.
    [Main MCP](tools/main-mcp.md) · [Sub MCP](tools/sub-mcp.md) · [Pipeline Plan](pipeline-plan.md)

## Introduction

<br/>

This project is the **upgrade of AI-driven-CI-CT**: the same tests, now on a Linux server that several AI agents share.

### First: AI-driven-CI-CT

<br/>

[AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/) is a **test framework for embedded software**. Every test has a **Test ID**, such as `CT-UART-001`, and runs in one of two modes: `mock` without hardware, or `hil` with real hardware.

```mermaid
flowchart LR
    VS["VS Code"] --> RUN["Tests with a Test ID <br/> mock or hil"]
    AI["AI Agent <br/> local MCP"] --> RUN
    GH["GitHub <br/> issue, self-hosted runner"] --> RUN
    RUN --> RES["Report <br/> with MkDocs"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class VS,AI,GH entry
    class RES result
    class RUN focus
```

It tells **whether** a test passes. Two needs were left open: many agents that share the same boards, and the search for the **cause** of a failure.

### The Upgrade: This Project

<br/>

This server takes over the tests, with the same Test IDs, and adds what is around them:

| | AI-driven-CI-CT | This project |
|---|---|---|
| **What it is** | The tests and their framework | The server that runs them for AI agents |
| Runs on | A PC with Windows, Linux, or macOS, or a runner | One Linux development server, always on |
| Used by | A person, an agent, or a GitHub workflow | Several agents at the same time, which share boards with [locks](tools/device-locks.md) and queues |
| Steps | Tests | Build, deploy, flash, tests, and checks after a failure, in a [pipeline](tools/pipeline.md) |
| Tools | Interfaces, instruments, and fixtures | The same, and [Test Tools](test-framework/test-tools.md) such as GDB and `tcpdump`, and a [Profiler](test-framework/profiler.md) |
| Result | Pass or fail, with a report | Also how likely a failure is, and what points to its cause |

See [Pytest](pytest_framework.md) for all tests that came from there.

Give AI agents such as **Claude Code** and **Codex** controlled access to a Linux development server over **MCP**. The agents give commands and analyze; a **Sub Agent**, the local LLM Ollama, does the easy work. A **virtual QEMU board** makes all of this work without hardware.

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
    Real boards support locks, UART, and SSH, and with [OpenOCD](tools/serial-and-gdb.md#openocd) also flash, reset, registers, GDB, and the crash dump of a Cortex-M. Firmware profiling needs the virtual board. OpenOCD was tried with a real ESP32: reset, stop, and registers work; flashing a real board was not tried yet.

### More Than a Self-Hosted Runner

<br/>

A self-hosted runner of GitHub Actions runs fixed steps on a computer with boards and reports pass or fail. This server is made for what comes after that: **finding out why**.

| | Self-hosted runner | This server |
|---|---|---|
| Result | Pass or fail, and a log | Also the cause: errors and warnings, crash analysis, profiles |
| After a failure | The job ends | `on_failure` measures at once, and the agent can keep the board and debug it with GDB |
| Next step | Fixed in the workflow | The agent decides from the result |
| Rare failures | One run for each start | Repeats only the tests, and tells how likely the failure is |
| Linux tools | What the workflow has written down | `perf`, Valgrind, `strace`, GDB, `tcpdump`, `/proc`, see [Test Tools](test-framework/test-tools.md) and [Profiler](test-framework/profiler.md) |
| Boards | One job for each runner | Several agents and commands share them with [locks](tools/device-locks.md) |

### Where to Start

<br/>

| Goal | Documentation |
|---|---|
| Install Claude Code or Codex | [Setup AI Agents](agent-setup.md) |
| **Install the server and connect an agent** | [Install and Connect](mcp-server.md) |
| Let the server work with GitHub issues and results | [Setup GitHub](github-setup.md) |
| Give each AI agent a role | [Roles of the AI Agents](agent-setup.md#roles-of-the-ai-agents) |
| Create the folders for projects, tools, and results | [Check the Workspace](workspace.md) |
| Find your way in the source code | [Source Structure](source-structure.md) |
| See every tool | [Tool Overview](tools/overview.md) |
| Share boards between agents | [Device Locks](tools/device-locks.md) |
| Run firmware without hardware | [Virtual Board](tools/virtual-board.md) |
| Use a serial port or GDB | [Serial and GDB](tools/serial-and-gdb.md) |
| Find out why firmware crashed | [Crash Analysis](tools/crash-analysis.md) |
| Find slow code | [Profiler](test-framework/profiler.md) |
| Build, flash, and test in one go | [Pipeline Runner](tools/pipeline.md) |
| Repeat tests from a GitHub issue | [Repeat with GitHub Issues](tools/repeat-tests.md) |
| **See how work reaches the board** | [Target Board](target-board.md) |
| Hand work to a local LLM | [Local LLM](tools/local-llm.md) |
| Understand the parts | [Main MCP](tools/main-mcp.md), [Sub MCP](tools/sub-mcp.md), [Pipeline Plan](pipeline-plan.md) |


## Overall Architecture

<br/>

The local LLM and all MCP servers run on the **Linux development server**; the AI agents are remote. The **Main MCP** (Master) decides what runs. Most of the work is a **pipeline**, which runs without MCP. Single jobs go to the **Sub MCPs** (Slaves).

!!! info "Planned system"
    The picture shows the whole plan. What works today is listed in [Main MCP](tools/main-mcp.md#available-now) and [Sub MCP](tools/sub-mcp.md#available-now).

--8<-- "README.md:architecture"

| Color | Area |
|---|---|
| Blue | [AI agents](#remote-access) and the [local LLM](#local-llm) |
| **Orange** | [Main MCP](#main-mcp), [Pipeline Runner](#pipeline-runner), [Sub MCPs](#sub-mcp), and [monitoring](#monitoring) |
| Teal | Linux native tools |
| Purple | [Test interface and test equipment](#target-and-test-equipment) |
| Pink | [Boards](#target-and-test-equipment), virtual and real |
| Green | [Results](#results) |

## Architecture by Area

The same system, one area at a time.

### Remote Access

<br/>

<!-- --8<-- [start:diagram-remote-access] -->
```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    subgraph Agent["Remote AI Agent"]
        A1["Claude Code"]
        A2["Codex"]
    end
    subgraph Way["Way to the server"]
        W1["SSH"]
        W2["HTTP gateway <br/> planned"]
    end
    CON["STDIO connector"]
    subgraph Queue["Shared by SSH and HTTP"]
        Q1["REQUEST QUEUE <br/> FIFO"]
        Q2["RESPONSE QUEUE <br/> FIFO"]
    end
    MAIN["MAIN MCP"]
    A1 & A2 --> W1 & W2
    W1 & W2 -->|STDIO| CON
    CON --> Q1 --> MAIN
    %% Responses go back: drawn from left to right for the layout, with only the left arrowhead
    CON b1@<-->|status, result| Q2
    Q2 b2@<--> MAIN
    classDef back marker-end:none
    class b1,b2 back

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class A1,A2 entry
    class W1,W2,CON native
    class Q1,Q2 mcp
    class MAIN focus
    style Agent fill:#1c7ed611,stroke:#1c7ed6,stroke-dasharray:5 5
    style Way fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
    style Queue fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```
<!-- --8<-- [end:diagram-remote-access] -->

| Rule | Detail |
|---|---|
| One way in | Agents talk only to the Main MCP, never to a Sub MCP |
| Two queues | SSH and HTTP share them, so the same request runs only once |
| One agent for each project | A second agent is refused, not queued |

### Main MCP

<br/>

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    IN["Request"]
    subgraph Main["MAIN MCP: Master"]
        JOBS["JOB LIST <br/> duplicates <br/> devices in use"]
        STATUS["JOB STATUS <br/> runs, Sub MCPs"]
        STAT["STATISTICS <br/> time estimate"]
        SCHED["SCHEDULER <br/> what runs next"]
    end
    PR["PIPELINE RUNNER"]
    subgraph Pair["For each Sub MCP"]
        Q["Request queue"]
        P["Response queue"]
    end
    SUB["SUB MCP"]
    IN --> JOBS --> SCHED
    STATUS -->|who is idle| SCHED
    STAT -->|time| SCHED
    SCHED -->|1. go or wait| PR
    SCHED -->|2. single job| Q
    Q --> SUB --> P

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    class IN entry
    class SCHED,STATUS,PR focus
    class JOBS,STAT,Q,P,SUB mcp
    style Main fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style Pair fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

The **Main MCP** is the only part that decides. It knows every job, every device in use, and the status of every Sub MCP. Details: [Main MCP](tools/main-mcp.md).

### Pipeline Runner

<br/>

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    START["lnxdev-pipeline <br/> run hello"]
    REG["Register at <br/> the Main MCP"]
    subgraph Steps["Pipeline: strictly one after another"]
        S1["CI <br/> build"] --> S2["CD <br/> deploy, flash"] --> S3["CT <br/> UART, SSH, GDB <br/> equipment"]
    end
    REP["Report <br/> failure rate"]
    CHECK["Checks <br/> find the cause"]
    START --> REG --> S1
    S3 -->|passed| REP
    S3 -->|failed| CHECK --> REP
    S3 -->|"--continuous: only CT again"| S3

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    class START entry
    class REG,CHECK mcp
    class S1,S2,S3 focus
    class REP result
    style Steps fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

A pipeline is a macro that repeats fast. It needs **no MCP** and goes before single jobs. Details: [Why Use a Pipeline](tools/pipeline.md#why-use-a-pipeline), [Pipeline Runner](tools/pipeline.md), and [Pipeline Plan](pipeline-plan.md).

### Sub MCP

<br/>

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    MAIN["MAIN MCP"]
    subgraph Sub["SUB MCP: Slaves"]
        M1["Build MCP"]
        M2["Profiling MCP"]
        M3["Target Board MCP <br/> one for each board"]
        M4["Debug MCP"]
        M5["Equipment MCP <br/> one for each instrument"]
        M6["Git MCP"]
        M7["Local LLM MCP"]
        M8["GitHub MCP <br/> official"]
    end
    subgraph Native["Linux native tools"]
        N1["make, gcc, pytest"]
        N2["perf, trace-cmd, tshark"]
        N3["ssh, openocd, pyserial, QEMU"]
        N4["gdb-multiarch, openocd"]
        N5["PyVISA, sigrok-cli, SDKs"]
        N6["git, gh"]
        N7["ollama"]
        N8["github-mcp-server"]
    end
    AGENT["AI Agent"]
    MAIN --> M1 & M2 & M3 & M4 & M5 & M6 & M7
    M1 --> N1
    M2 --> N2
    M3 --> N3
    M4 --> N4
    M5 --> N5
    M6 --> N6
    M7 --> N7
    AGENT -->|directly| M8 --> N8

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class MAIN focus
    class M1,M2,M3,M4,M5,M6,M7,M8 mcp
    class N1,N2,N3,N4,N5,N6,N7,N8 native
    class AGENT entry
    style Sub fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style Native fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
```

Each **Sub MCP** does the single jobs of one area with the Linux native tools and keeps its own status. While a pipeline uses its area, its status is `pipeline`. The [GitHub MCP](tools/github-mcp.md) is the official one of GitHub, which the agent uses directly. Details: [Sub MCP](tools/sub-mcp.md).

### Monitoring

<br/>

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    WD["WATCHDOG <br/> systemd"]
    MAIN["MAIN MCP"]
    MON["MONITOR MCP <br/> a Sub MCP, planned"]
    subgraph Checked["Checked"]
        SUB["Other Sub MCPs"]
        RUN["Pipeline runs"]
        DEV["Devices, cables"]
    end
    WD -->|restart when dead| MAIN & MON
    MON -->|check| RUN & DEV
    MON -->|check, restart| SUB
    MON -->|status| MAIN

    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class WD,MON focus
    class MAIN,SUB,RUN mcp
    class DEV target
    style Checked fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

A part that is dead cannot report it itself, so another one checks it. The watchdog of the Main MCP works today; missing cables and tools are shown by `get_mcp_status`.

### Local LLM

<br/>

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

The local LLM takes a **request** and reports back a **response** and its **status**. Its main work is repeated tests. It never uses the native tools itself: it goes **1. through a pipeline** or **2. through a Sub MCP**. Details: [Queue](tools/local-llm.md#queue) and [Local LLM](tools/local-llm.md).

### Target and Test Equipment

<br/>

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    WHO["Pipeline Runner <br/> or Sub MCP"]
    subgraph Interface["Test Interface"]
        I1["UART / Ethernet"]
        I2["JTAG / SWD"]
        I3["SPI / I2C / GPIO <br/> FTDI"]
        I4["SCPI / VISA <br/> Digilent, Saleae SDK"]
    end
    subgraph Mock["MOCK: virtual board"]
        T0["QEMU"]
    end
    subgraph Hil["HIL: real board"]
        T1["SoC / MCU / FPGA"]
    end
    subgraph Equipment["Test Equipment"]
        E1["Power Supply <br/> Multimeter"]
        E2["Oscilloscope <br/> Logic Analyzer"]
    end
    WHO --> T0
    WHO --> I1 & I2 & I3 & I4
    I1 & I2 & I3 --> T1
    I4 --> E1 & E2
    E1 & E2 -.->|power, measure| T1

    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef testing fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class WHO focus
    class I1,I2,I3,I4,E1,E2 testing
    class T0,T1 target
    style Interface fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
    style Equipment fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
    style Mock fill:#e6498011,stroke:#e64980,stroke-dasharray:5 5
    style Hil fill:#e6498011,stroke:#e64980,stroke-dasharray:5 5
```

Results of **MOCK** and **HIL** are always reported apart.

--8<-- "README.md:interfaces"

### Results

<br/>

<!-- --8<-- [start:diagram-results] -->
```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    RUN["Pipeline run"]
    subgraph Store["result / job ID"]
        R1["report.json <br/> statistics"]
        R2["report.md <br/> MOCK or HIL"]
        R3["Logs, unchanged"]
    end
    subgraph People["For people"]
        P1["Markdown report"]
        P2["GitHub Issue"]
        P3["MkDocs pages <br/> planned"]
    end
    AI["AI Agent <br/> analysis"]
    RUN --> R1 & R2 & R3
    R2 --> P1 & P2 & P3
    R1 & R3 --> AI

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class RUN focus
    class R1,R2,R3 result
    class P1,P2,P3,AI entry
    style Store fill:#2f9e4411,stroke:#2f9e44,stroke-dasharray:5 5
    style People fill:#1c7ed611,stroke:#1c7ed6,stroke-dasharray:5 5
```
<!-- --8<-- [end:diagram-results] -->

Everything about one job is in one folder. A summary never replaces its log. Details: [Check the Workspace](workspace.md).

## Component Roles

<br/>

--8<-- "README.md:roles"

!!! success "Next"
    [Setup AI Agents](agent-setup.md), then [Install and Connect](mcp-server.md)
