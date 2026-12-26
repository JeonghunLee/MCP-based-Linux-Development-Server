# Main MCP

<br/>

!!! abstract "Main MCP"
    The **Master**: the only entry for AI agents and the only part that decides what runs. It always runs, also while no agent is connected.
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
| **`get_mcp_status`** | Which Sub MCPs are free, used by a pipeline, or have an error |
| **`get_job_status`** | What runs now, with the current step and the expected end |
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
| Devices and pipeline runs | Registered; a device and a pipeline are used only once at a time; they survive a restart | Assigning several devices at once |
| Status | `get_job_status`, `get_mcp_status` | Reports from Sub MCPs that are processes of their own |
| Time estimate | End of a pipeline run, from at least 5 earlier runs | Start of waiting jobs |
| Connection | Each connection starts its own `lnxdev-agent_mcp` with all tools, locally or through SSH; `run_pipeline` ends with it, `lnxdev-pipeline` does not | One STDIO connector to the Main MCP |
| **Queues** | A request and response queue for building, profiling, the local LLM, and each reserved board or instrument | A pair for every other Sub MCP, scheduler |
| One agent for each project | A rule for the agents | Checked by the Main MCP |
| Monitor MCP | Missing tools and cables are shown; the Main MCP restarts every Sub MCP that is a process when it ends or hangs | Checks and restarts all Sub MCPs |

!!! warning "The rest of this page is the plan"
    It describes how the finished Main MCP works. [Pipelines](#what-a-pipeline-is) and [results](#results) already work as described. The other parts are different today:

    | Section | Today |
    |---|---|
    | [How agents connect](#how-agents-connect) | SSH and STDIO work, but each connection starts a whole server, `lnxdev-agent_mcp`, and no small connector |
    | [Request queue](#request-queue) and [response queue](#response-queue-and-job-status) of all agents | Not there. The same pipeline in the same folder is refused while it runs; it is not joined |
    | [One agent for each project](#one-agent-for-each-project) | Only a rule; nobody is refused |
    | [Status](#status-and-scheduler) | Calculated when you ask, from what is registered. The Sub MCPs report nothing themselves, and nothing is sent to the agent |
    | [Scheduler](#what-the-scheduler-decides) | Not there. Who comes first gets the device; `lock_device` fails at once instead of waiting |
    | [Time estimates](#time-estimates) | Only the end of a pipeline run or test, from 5 to 30 passed runs |
    | [Priority of a pipeline](#priority-of-a-pipeline) | None: a device that an agent has locked is not given to a pipeline |
    | [Watchdog](#watchdog) | `systemd` restarts the Main MCP, and pipeline runs go on. **The Sub MCPs end together with it**, and start again with the next job. A single job that was running is lost, and its agent gets an error |

## Remote Access

<br/>

--8<-- "docs/index.md:diagram-remote-access"

--8<-- "README.md:transport"

### How Agents Connect

--8<-- "README.md:agents-connect"

### The Same Queues for All Connections

--8<-- "README.md:shared-queues"

### One Agent for Each Project

--8<-- "README.md:one-agent"

### Request Queue

--8<-- "README.md:request-queue"

### Response Queue and Job Status

--8<-- "README.md:response-queue"

### What Agents See of the Sub MCPs

--8<-- "README.md:agents-sub-status"

## Status and Scheduler

<br/>

### One Place for Every Status

--8<-- "README.md:status-place"

### How a Status Arrives

--8<-- "README.md:status-path"

### What the Scheduler Decides

--8<-- "README.md:scheduler"

### When a Job Starts

--8<-- "README.md:job-start"

### What Runs in Parallel

--8<-- "README.md:job-order"

### No Deadlock

--8<-- "README.md:no-deadlock"

## Queues and Time Estimates

<br/>

### Job Queues

--8<-- "README.md:job-queues"

### After a Restart

--8<-- "README.md:queues-restart"

### Time Estimates

--8<-- "README.md:time-estimates"

## Pipelines and Single Jobs

<br/>

### Two Ways of Working

--8<-- "README.md:two-ways"

### What a Pipeline Is

--8<-- "README.md:pipeline-macro"

### Priority of a Pipeline

--8<-- "README.md:pipeline-first"

### No Separate Device Lock

--8<-- "README.md:no-device-lock"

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
