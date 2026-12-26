# Main MCP

<br/>

!!! abstract "Main MCP"
    The **Master**: it knows the status of every board and instrument, and gives each one to only one job at a time. It always runs, also while no agent is connected.
    [Sub MCP](sub-mcp.md) · [System Architecture](../index.md#main-mcp)

## What Is the Main MCP

<br/>

The Main MCP is the **control center** of the server. It knows which boards and instruments are in use and what runs now, and it decides who may start. It does not build, flash, or test: the [Pipeline Runner](pipeline.md) and the [Sub MCPs](sub-mcp.md) do that.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    IN["Pipeline, test, <br/> or AI agent"]
    subgraph Main["MAIN MCP: Master"]
        STATUS["STATUS <br/> who uses which board <br/> and instrument"]
        LINE@{ shape: das, label: "WAITING LINE <br/> first come, first served" }
        STAT["LATEST RESULTS <br/> time estimate"]
    end
    PR["PIPELINE RUNNER"]
    SUB["SUB MCP <br/> single job"]
    IN --> STATUS
    STATUS -->|in use| LINE
    LINE -->|free: the first one| STATUS
    STATUS ==>|1. free: go| PR
    STATUS -->|2. free: single job| SUB
    STAT -->|time left| STATUS

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    class IN entry
    class STATUS,LINE,PR focus
    class STAT,SUB mcp
    style Main fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

### Why Use a Main MCP

| Reason | Without it |
|---|---|
| **One user for each board** | Two agents flash the same board, and both results are wrong |
| **One place for the status** | Every agent has to ask every part what is free |
| No duplicate runs | The same pipeline runs twice at the same time |
| Time estimate | Nobody knows when a run ends |
| Always on | What is in use is forgotten when an agent disconnects |

### Tools

| Tool | Purpose |
|---|---|
| **`get_mcp_status`** | Which Sub MCPs are free, used by a pipeline, or have an error, and who waits for them |
| **`get_job_status`** | What runs now: the current step, how long already, and how long it still takes |
| **`get_job_results`** | The latest results of all pipelines, no matter who started them |
| `get_devices` | The devices and who uses them |
| `lock_device`, `unlock_device` | Reserve a device for your own work, see [Device Locks](device-locks.md) |
| `get_system_info` | OS, CPU, memory, and disk of the server |

!!! abstract "Status `pipeline`"
    When a pipeline starts, **every Sub MCP that it uses gets the status `pipeline`** and names the pipeline, the run, and the step, until the run ends. This includes the adapter that the board is connected through, because it is the same hardware. All others stay `idle`.

```text
Sub MCPs:
  pipeline  Build MCP
            used by pipeline/Board-ESP32 in ~/workspace/mcp/pipeline_runner/Board-ESP32/firmware, run-001, test.tick
  idle      Target Board MCP sim-1
  pipeline  Target Board MCP Board-ESP32 (same hardware as ft2232)
            used by pipeline/Board-ESP32 in ~/workspace/mcp/pipeline_runner/Board-ESP32/firmware, run-001, test.tick
  pipeline  Equipment MCP ft2232 (same hardware as Board-ESP32)
            used by pipeline/Board-ESP32 in ~/workspace/mcp/pipeline_runner/Board-ESP32/firmware, run-001, test.tick
```

In a terminal, `lnxdev-main_mcp status` shows the same status, and `lnxdev-main_mcp use` reserves a device for a command.

### Available Now

| Part | Today | Planned |
|---|---|---|
| **Service** | `lnxdev-main_mcp` always runs; `systemd` is its watchdog | - |
| **[Status](#one-place-for-every-status)** | Every board, instrument, pipeline, and test in use; it survives a restart | - |
| **[Waiting line](#who-gets-a-device)** | Pipelines, tests, and the Sub Agent wait for a device in the order in which they came; the start of the next one is estimated | - |
| [Time estimate](#time-estimates) | How long a run already lasts, and how long it still takes, from at least 5 earlier runs | - |
| Local LLM | The only [queue for jobs](local-llm.md), `fifo` or `priority` | - |
| [One agent for each project](#one-agent-for-each-project) | A rule for the agents | Checked by the Main MCP |
| [Monitor MCP](#monitor-mcp) | The Main MCP starts dead Sub MCPs again; missing tools and cables are shown | A Sub MCP of its own |

!!! abstract "Status, waiting line, and queue"
    | Term | Meaning |
    |---|---|
    | **Status** | Who uses a device now: `idle`, `pipeline`, `busy`, or `error` |
    | **Waiting line** | The jobs that wait until the status of a device is `idle` again |
    | **Queue** | Jobs that all go to the same worker, one after another. Only the local LLM has one |

!!! question "Why is there no queue for every Sub MCP?"
    A single job, such as reading a register, takes a moment, so nobody has to stand in line for it. What takes long is a pipeline or a repeated test, and it does not wait for a Sub MCP but for a **board**. So the line is at the device. The local LLM is different: one answer can take a minute, and all agents share one model.

## Remote Access

<br/>

--8<-- "docs/index.md:diagram-remote-access"

--8<-- "README.md:transport"

### How Agents Connect

--8<-- "README.md:agents-connect"

### One Agent for Each Project

--8<-- "README.md:one-agent"

## Status and Waiting Line

<br/>

### One Place for Every Status

--8<-- "README.md:status-place"

### What Agents See

--8<-- "README.md:agents-sub-status"

### Who Gets a Device

--8<-- "README.md:scheduler"

### What a Lock Is

--8<-- "README.md:no-device-lock"

### No Deadlock

--8<-- "README.md:no-deadlock"

### Time Estimates

--8<-- "README.md:time-estimates"

## Pipelines and Single Jobs

<br/>

### Two Ways of Working

--8<-- "README.md:two-ways"

### What a Pipeline Is

--8<-- "README.md:pipeline-macro"

## Monitor and Watchdog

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

### Monitor MCP

--8<-- "README.md:monitor-mcp"

### Watchdog

--8<-- "README.md:watchdog"

## Results

<br/>

--8<-- "docs/index.md:diagram-results"

### Folder of a Job

--8<-- "README.md:result-folder"

### What People Read

--8<-- "README.md:result-forms"

### What Is Never Published

--8<-- "README.md:result-safety"

!!! success "Next"
    See who does the single jobs in [Sub MCP](sub-mcp.md).
