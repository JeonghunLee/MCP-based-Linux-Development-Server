# MCP-based Linux Development Server

This project continues [AI-driven-CI-CT](https://jeonghunlee.github.io/AI-driven-CI-CT/), a test framework for embedded
software: each test has a Test ID, such as `CT-UART-001`, and runs without hardware (`mock`) or with it (`hil`).
This server runs the same tests for AI agents on one Linux computer, and adds shared boards, pipelines, repeated runs,
and the search for the cause of a failure.

## 1. System Architecture

<!-- --8<-- [start:architecture] -->
```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart TD
    subgraph Agent["REMOTE AI Agent: command, analysis, review"]
        A1["Claude Code"]
        A2["Codex"]
    end

    subgraph Server["Linux Development Server"]
        subgraph Access["Remote access to STDIO"]
            C1["SSH server"]
            C3["STDIO connector <br/> one for each connection"]
            subgraph Shared["SHARED by all connections"]
                Q0@{ shape: das, label: "REQUEST QUEUE, FIFO <br/> same request runs once" }
                Q8@{ shape: das, label: "RESPONSE QUEUE, FIFO <br/> job status, MCP status" }
            end
        end

        subgraph Main["MASTER"]
            MCP["MAIN MCP <br/> lnxdev-main_mcp <br/> one, always running"]
            REPORT["Report <br/> collect and save"]
            JOBS["JOB LIST <br/> waiting, running, ended <br/> duplicates, devices in use <br/> one AI Agent for each project"]
            SCHED["SCHEDULER, planned <br/> knows status, queues, duplicates, devices <br/> decides what runs next"]
            STAT["STATISTICS <br/> time estimate"]
            subgraph Status["JOB STATUS in memory, real time: pipeline runs and each Sub MCP"]
                J8["PIPELINE <br/> each run"]
                J1["Build"]
                J2["Profiling"]
                J3["Target Board <br/> each board"]
                J4["Debug"]
                J5["Equipment <br/> each instrument"]
                J7["Git"]
                J6["Local LLM"]
            end
            subgraph Queues["JOB QUEUES in memory: a pair for each Sub MCP"]
                subgraph W1["Build"]
                    Q1@{ shape: das, label: "Request <br/> FIFO" }
                    P1@{ shape: das, label: "Response <br/> FIFO" }
                end
                subgraph W2["Profiling"]
                    Q2@{ shape: das, label: "Request <br/> FIFO" }
                    P2@{ shape: das, label: "Response <br/> FIFO" }
                end
                subgraph W3["Target Board, for each board"]
                    Q3@{ shape: das, label: "Request <br/> FIFO" }
                    P3@{ shape: das, label: "Response <br/> FIFO" }
                end
                subgraph W4["Debug"]
                    Q4@{ shape: das, label: "Request <br/> FIFO" }
                    P4@{ shape: das, label: "Response <br/> FIFO" }
                end
                subgraph W5["Equipment, for each instrument"]
                    Q5@{ shape: das, label: "Request <br/> FIFO" }
                    P5@{ shape: das, label: "Response <br/> FIFO" }
                end
                subgraph W7["Git"]
                    Q7@{ shape: das, label: "Request <br/> FIFO" }
                    P7@{ shape: das, label: "Response <br/> FIFO" }
                end
                subgraph W6["Local LLM"]
                    Q6@{ shape: das, label: "Request <br/> FIFO or Priority" }
                    P6@{ shape: das, label: "Response <br/> FIFO" }
                end
            end
            MCP --> JOBS & Status & STAT & REPORT
            JOBS -->|"duplicates <br/> free devices"| SCHED
            Status -->|who is idle| SCHED
            STAT -->|time| SCHED
            SCHED <-->|"jobs / queue state"| Queues
        end

        WD["WATCHDOG, systemd <br/> restarts the MAIN MCP <br/> when it is dead"]

        PR["PIPELINE RUNNER <br/> command, no MCP <br/> most of the work <br/> steps one after another <br/> fast repetition"]

        subgraph Mon["MONITOR MCP: planned, no queue"]
            S8["CHECK Sub MCPs, runs <br/> alive, progress, device <br/> RESTART when dead"] --> N8["systemctl <br/> /proc, /sys"]
        end

        subgraph Sub["SLAVE: each Sub MCP keeps its own STATUS and runs Linux native tools"]
            subgraph M1["Build MCP"]
                S1["STATUS <br/> CI: build, unit test <br/> RTL simulation"] --> N1["make, cmake, ninja <br/> gcc, pytest <br/> iverilog, cocotb"]
            end
            subgraph M2["Profiling MCP"]
                S2["STATUS <br/> Evaluate profile <br/> CPU, memory, packets"] --> N2["perf, valgrind <br/> strace, tcpdump"]
            end
            subgraph M3["Target Board MCP: one for each board"]
                S3["STATUS <br/> CD: deploy, flash, reset <br/> CT: target test <br/> Collect logs"] --> N3["ssh, openocd <br/> pyserial <br/> cat /proc, /sys <br/> qemu-system"]
            end
            subgraph M4["Debug MCP: planned, today in the Target Board MCP"]
                S4["STATUS <br/> GDB, registers <br/> crash dump"] --> N4["gdb-multiarch <br/> openocd"]
            end
            subgraph M5["Equipment MCP: one for each instrument"]
                S5["STATUS <br/> CT: equipment test <br/> voltage, current, waveform"] --> N5["SCPI <br/> WaveForms SDK <br/> Logic 2 API"]
            end
            subgraph M7["Git MCP: planned"]
                S7["STATUS <br/> commit, push <br/> pull request"] --> N7["git, gh"]
            end
            subgraph M6["Local LLM MCP"]
                S6["STATUS <br/> jobs, reports"] --> N6["ollama"]
            end
            subgraph M8["GitHub MCP: official, no queue"]
                S9["Issues <br/> pull requests, if allowed"] --> N9["github-mcp-server"]
            end
        end

        subgraph Virtual["MOCK: virtual board"]
            T4["QEMU <br/> Cortex-M3 <br/> firmware"]
            T5["QEMU <br/> ESP32 <br/> ESP-IDF, FreeRTOS"]
        end

        subgraph LLM["SUB AGENT"]
            L1["Local LLM, Ollama <br/> plan and register <br/> sort failures <br/> report to AI Agent"]
        end

        subgraph Store["Result storage: result / job ID"]
            R1[("Reports <br/> MOCK and HIL apart <br/> who, when, results")]
            R2[("Logs, unchanged <br/> UART <br/> profile")]
            R3[("Local LLM <br/> analysis summary")]
        end
    end

    subgraph View["FOR PEOPLE: read the results"]
        V1["MkDocs <br/> pages, pictures, history"]
        V2["GitHub Issue <br/> failure, summary"]
        V3["Report <br/> Markdown, HTML, Word"]
    end

    subgraph Interface["Test Interface"]
        I1["UART / USB / Ethernet"]
        I3["SPI / I2C / GPIO"]
        I5["FTDI (USB) <br/> UART / JTAG <br/> SPI / I2C"]
        I2["JTAG / SWD"]
        I4["SCPI <br/> Digilent / Saleae SDK"]
    end

    subgraph Target["HIL: real board, Embedded Target"]
        T1["SoC"]
        T2["MCU / RTOS"]
        T3["FPGA"]
    end

    subgraph Equipment["Test Equipment"]
        E1["Oscilloscope <br/> Logic Analyzer <br/> Digilent, Saleae"]
        E2["Power Supply <br/> Multimeter"]
    end

    Agent <-->|"SSH <br/> command / report"| C1
    C1 <-->|STDIO| C3
    Agent ==>|"1. PIPELINE <br/> through SSH"| PR
    C3 -->|"2. SUB MCP <br/> request"| Q0
    Agent -->|"GitHub MCP <br/> directly, through SSH"| S9
    N9 <-->|issues| V2
    Q0 -->|new request| MCP
    %% Responses go up: drawn from top to bottom for the layout, with only the upper arrowhead
    C3 up1@<-->|response| Q8
    Q8 up2@<-->|"job ID, status <br/> time estimate"| MCP
    WD <-->|"alive / restart"| MCP
    Status up3@<-->|check result| S8
    Status up4@<-->|"STATUS <br/> at once and at an interval"| Sub
    Mon -->|check, restart| Sub
    SCHED ==>|"register: go or wait"| PR
    Status up5@<-->|"run status, result"| PR
    PR ==> Virtual
    PR ==> Interface
    PR -->|save each run| Store
    Q1 --> S1
    P1 re1@<--> S1
    Q2 --> S2
    P2 re2@<--> S2
    Q3 --> S3
    P3 re3@<--> S3
    Q4 --> S4
    P4 re4@<--> S4
    Q5 --> S5
    P5 re5@<--> S5
    Q7 --> S7
    P7 re7@<--> S7
    Q6 --> S6
    P6 re6@<--> S6
    N6 <-->|jobs / results| L1
    REPORT -->|save| R1 & R2 & R3
    Store -->|publish| V1 & V2 & V3
    N3 & N4 --> Virtual
    N3 --> I1 & I3 & I5
    N4 --> I2 & I5
    N5 --> I4
    I1 & I2 & I3 & I5 --> Target
    I4 --> Equipment
    Equipment -.->|power / measure| Target

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef testing fill:#7048e833,stroke:#7048e8,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class A1,A2,L1 entry
    class N1,N2,N3,N4,N5,N6,N7,N8,N9 native
    class R1,R2,R3,V1,V2,V3 result
    class MCP,SCHED,JOBS,J1,J2,J3,J4,J5,J6,J7,J8,Q0,Q8,Q6,S8,WD,PR focus
    class Q1,Q2,Q3,Q4,Q5,Q7,P1,P2,P3,P4,P5,P6,P7,STAT,REPORT,S1,S2,S3,S4,S5,S6,S7,S9 mcp
    classDef access fill:#868e9633,stroke:#868e96,stroke-width:2px
    class C1,C3 access
    classDef up marker-end:none
    class up1,up2,up3,up4,up5,re1,re2,re3,re4,re5,re6,re7 up
    class I1,I2,I3,I4,I5,E1,E2 testing
    class T1,T2,T3,T4,T5 target
    style Agent fill:#1c7ed611,stroke:#1c7ed6,stroke-width:3px
    style Access fill:#868e9611,stroke:#868e96,stroke-width:2px
    style Server fill:#868e9611,stroke:#868e96,stroke-width:3px
    style LLM fill:#1c7ed611,stroke:#1c7ed6,stroke-width:3px
    style Store fill:#2f9e4411,stroke:#2f9e44,stroke-width:2px
    style View fill:#2f9e4411,stroke:#2f9e44,stroke-width:3px
    style MCP fill:#f08c0088,stroke-width:6px,font-size:22px
    style PR fill:#f08c0088,stroke-width:6px,font-size:18px
    style J8 fill:#f08c0088
    style Main fill:#f08c0022,stroke:#f08c00,stroke-width:4px
    style Sub fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
    style Mon fill:#f08c0022,stroke:#f08c00,stroke-width:3px
    style Shared fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style Q0 fill:#f08c0066,stroke-width:4px
    style Q8 fill:#f08c0066,stroke-width:4px
    style Q1 fill:#f08c0066,stroke-width:3px,font-weight:bold
    style P1 fill:#f08c0033,stroke-width:3px,font-weight:bold
    style W1 fill:#f08c0011,stroke:#f08c00,stroke-width:1px
    style Q2 fill:#f08c0066,stroke-width:3px,font-weight:bold
    style P2 fill:#f08c0033,stroke-width:3px,font-weight:bold
    style W2 fill:#f08c0011,stroke:#f08c00,stroke-width:1px
    style Q3 fill:#f08c0066,stroke-width:3px,font-weight:bold
    style P3 fill:#f08c0033,stroke-width:3px,font-weight:bold
    style W3 fill:#f08c0011,stroke:#f08c00,stroke-width:1px
    style Q4 fill:#f08c0066,stroke-width:3px,font-weight:bold
    style P4 fill:#f08c0033,stroke-width:3px,font-weight:bold
    style W4 fill:#f08c0011,stroke:#f08c00,stroke-width:1px
    style Q5 fill:#f08c0066,stroke-width:3px,font-weight:bold
    style P5 fill:#f08c0033,stroke-width:3px,font-weight:bold
    style W5 fill:#f08c0011,stroke:#f08c00,stroke-width:1px
    style Q7 fill:#f08c0066,stroke-width:3px,font-weight:bold
    style P7 fill:#f08c0033,stroke-width:3px,font-weight:bold
    style W7 fill:#f08c0011,stroke:#f08c00,stroke-width:1px
    style Q6 fill:#f08c0066,stroke-width:4px
    style P6 fill:#f08c0033,stroke-width:3px,font-weight:bold
    style W6 fill:#f08c0011,stroke:#f08c00,stroke-width:1px
    style Status fill:#f08c0022,stroke:#f08c00,stroke-width:4px
    style Queues fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M1 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M2 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M3 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M4 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M5 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M6 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M7 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style M8 fill:#f08c0022,stroke:#f08c00,stroke-width:2px
    style Interface fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
    style Virtual fill:#e6498011,stroke:#e64980,stroke-width:3px,stroke-dasharray:5 5
    style Target fill:#e6498011,stroke:#e64980,stroke-width:3px
    style Equipment fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
```
<!-- --8<-- [end:architecture] -->

### 1.1 Main MCP and Sub MCP

This is the whole plan. What already works is listed in "Available Now" of [Main MCP](docs/tools/main-mcp.md#available-now) and [Sub MCP](docs/tools/sub-mcp.md#available-now).

<!-- --8<-- [start:mcp-servers] -->
| MCP Server | Role | Area | Linux native tools |
| :--- | :--- | :--- | :--- |
| **Main MCP** | Master | Entry point for all agents, request queue, **response queue with the status of jobs and Sub MCPs**, **job status of each Sub MCP in real time**, statistics and time estimates, **scheduler that knows the status, all queues, and all jobs**, **a request and a response queue for each Sub MCP**, pipelines, reports, system information | - |
| **Pipeline Runner** (a command, not an MCP server) | Runner | **Most of the work**: runs a defined pipeline directly, fast and repeatedly | The tools of its steps |
| **Monitor MCP** | Slave, monitor | Checks every other Sub MCP and its devices, reports to the Main MCP, and **restarts a Sub MCP that is dead** | **Planned**; the Main MCP does it today |
| **Watchdog** (`systemd`, not an MCP server) | Watchdog | Restarts the Main MCP when it crashes or hangs; later also the Monitor MCP | `systemd` |
| Build MCP | Slave | **CI**: build and unit test. RTL simulation runs as the tests `CT-FPGA-*`; tools of its own are **planned** | What the pipeline calls, such as `make`, `cmake`, `ninja`, `gcc`, `pytest`; `iverilog` with cocotb |
| Profiling MCP | Slave | **Evaluate profile**: CPU, functions, memory, calls of the kernel, packets. `ftrace` and Wireshark are **planned** | Its MCP tools: `perf`, `/proc`. In a pipeline or a test also `valgrind`, `strace`, `ltrace`, `gprof`, `uftrace`, `vmstat`, `tcpdump` |
| Target Board MCP, one for each board | Slave | **CD**: deploy, flash, reset. **CT**: target test. **Collect logs of the board**: UART log, commands on the UART console and through SSH, `/proc`, `/sys` | `ssh`, `openocd`, `cat` for `/proc` and `/sys`, `qemu-system-arm` and `qemu-system-xtensa` for virtual boards; Python: pyserial |
| Debug MCP | Slave | GDB, registers, crash dump. Its jobs run in the Target Board MCP; a process of its own is **planned** | `gdb-multiarch`, `openocd` |
| Equipment MCP, one for each instrument | Slave | **CT**: equipment test with oscilloscope, logic analyzer, power supply, multimeter | SCPI over the network or a serial port, built in; Digilent WaveForms SDK. A Saleae is used only by the tests; MCP tools for it are **planned** |
| Git MCP | Slave | Commit, push, pull request. **Planned**; the local LLM does it today | `git`, `gh` |
| GitHub MCP, the official one of GitHub | Slave; the agent uses it directly, without the Main MCP and its queues | Issues, and pull requests if allowed | `github-mcp-server` |
| Local LLM MCP | Slave | Jobs of the local LLM, the pipelines that it registers, and its reports | `ollama` |
<!-- --8<-- [end:mcp-servers] -->

<!-- --8<-- [start:agents-connect] -->
The AI agents are **remote**. The local LLM, the Main MCP, and the Sub MCPs run on the Linux development server.

**One Main MCP runs all the time** as a service. It holds the queues, registers every pipeline run, and knows which job uses which device, also while no agent is connected.

The agents speak only **STDIO** with it. Every connection starts a small **STDIO connector**, which passes the messages to the Main MCP through a local Unix socket and decides nothing itself. A remote agent reaches the connector through **SSH**: it runs `ssh`, which starts the connector on the server and carries its STDIO. SSH also does the login and the encryption, so the server opens no other port. There is no HTTP transport.

AI agents connect only to the Main MCP, never to a Sub MCP. The local LLM connects only to the Local LLM MCP.
<!-- --8<-- [end:agents-connect] -->

<!-- --8<-- [start:shared-queues] -->
**All connections share the same two queues**, one for requests and one for responses. There is no separate queue for each connection, because two queues could accept the same work or give the same board to two jobs.

- An agent has one agent ID, which belongs to its SSH key, not to the connection. After it connects again, it is the same agent and has lost no job and no status.
- Only the one Main MCP changes the queues, one request after another, so several connections can use both queues at the same time without a conflict.
<!-- --8<-- [end:shared-queues] -->

<!-- --8<-- [start:one-agent] -->
**Only one AI agent can use a project at a time.** The projects are `project-main` for the target board and `MCP-based-Linux-Development-Server`, the source of this server. So two agents never change, build, or test the same files at once:

- The first request of an agent for a project reserves it. The Main MCP keeps the owner in the job list and refuses requests of every other agent for this project, with the name of the owner. It does not queue them.
- This counts for each connection, not only for each agent ID: a second session of the same agent is also refused while the first one is connected. After a lost connection, the same agent can connect again and goes on.
- The project becomes free when the agent releases it, or when it has been disconnected for a short time. It stays reserved while one of its jobs is waiting or running.
- The local LLM works in a project only for the agent that owns it. Its own drafts are in `result/drafts`.
- Other agents can still read the reports and the status, and they take over the project when it is free.
- The Main MCP can refuse only requests that go through it. It cannot stop an agent that edits the files directly through SSH, so an agent changes files only while it owns the project.
<!-- --8<-- [end:one-agent] -->

<!-- --8<-- [start:request-queue] -->
**One request queue (FIFO) is at the entry**, shared by all connections, so that nothing runs twice. Requests are taken one at a time, and the scheduler checks each one against its job list before it becomes a job:

- **Same request ID:** the agent sent it again, for example after a lost connection. It gets the ID of the existing job, or its result if the job has ended.
- **Same work:** a job with the same project, command, commit, uncommitted changes, and device is still waiting or running. The request joins that job and gets the same job ID and report. Jobs of different projects are never joined, and code that was changed after the first request is new work.
- **New request:** it gets a new job ID and enters the job list.
- The check and the registration are one step in the one Main MCP, so two connections cannot register the same work at the same moment. FIFO alone gives only the order; this check is what prevents duplicates.
- A request leaves this queue as soon as it is registered, not when its job ends, so a long job does not block other agents. Requests that only read, such as a status or a report, do not wait in it.
- To run the same work several times on purpose, an agent sets the number of runs in one request.
<!-- --8<-- [end:request-queue] -->

<!-- --8<-- [start:response-queue] -->
**One response queue (FIFO) is next to it**, also shared by all connections. The Main MCP reports every job to the remote agents through it, from the registration to the end:

| Status | Meaning | Sent with it |
| :--- | :--- | :--- |
| `queued` | Registered, waits for its turn or for a device | Job ID, position, reason for waiting, expected start |
| `running` | A Sub MCP or a pipeline run works on a step | Step, for example 2 of 3, Sub MCP or pipeline, expected end |
| `passed` / `failed` | Ended | Result, errors, where the report and the logs are |
| `cancelled` / `timeout` / `interrupted` | Ended early | Reason |

- The Main MCP adds an entry at every change of status, and at a fixed interval while a step runs, so that a long job is not mistaken for a stalled one. Sub MCPs report to the Main MCP, never to the agent.
- Every entry has a number and the IDs of the agents that it is for. Reading does not remove an entry: the queue remembers the last number that each agent has read. So no agent takes the status of another, and an entry for all agents, such as the status of a Sub MCP, reaches each of them. An entry is removed when all its agents have read it.
- A tool call returns the job ID at once and does not wait for the job. The status then reaches the agent in two ways: the Main MCP **sends** it as an MCP notification over the open connection, and the agent can **ask** for it with `get_job_status`. Asking is always possible, because some agents do not act on notifications.
- The Main MCP also keeps the current status of every job, so `get_job_status` answers at once, also for all jobs together.
- After a lost connection, the entries stay in the queue, and the agent gets them when it connects again.
- A slow agent never stops the Main MCP: when the queue is full, older `running` entries of the same job are dropped, but never the last status of a job.
- The queue holds only short entries. Logs and reports stay in `result/`.
<!-- --8<-- [end:response-queue] -->

<!-- --8<-- [start:agents-sub-status] -->
**The remote agents also see the status of every Sub MCP**, so that they can plan their work. The Main MCP sends it through the response queue when it changes, to all agents, and `get_mcp_status` returns it for all Sub MCPs at any time:

| Field | Content |
| :--- | :--- |
| State | `idle`, `pipeline` (in use by a pipeline), `busy`, `waiting` (for a device), `error`, `stalled`, `offline`, or `unknown` |
| Updated | Time of the last report of the Sub MCP and of the last check by the Monitor MCP |
| Now | Job ID, step, and time since its start; **the pipeline and the run that use it** |
| Queue | Number of waiting jobs |
| Time estimate | When the current job ends, and when a new job could start |
| Statistics | Number of runs, usual time (median), slow time (90 % of the runs are faster), and success rate |
<!-- --8<-- [end:agents-sub-status] -->

<!-- --8<-- [start:sub-mcp-status] -->
- **Every Sub MCP always keeps its own status**, from its start to its end, also while no job runs. It is the only one that writes it:

    | Status | The Sub MCP sets it when |
    | :--- | :--- |
    | `idle` | It has started, found its tools, and has no job; only now it can get work |
    | `pipeline` | A pipeline run uses its board, instrument, or tools; it does nothing itself and refuses jobs until the run ends |
    | `busy` | It has accepted a job; with the job ID, the step, the progress, and the time of the last sign of life |
    | `waiting` | Its step waits for a device, for example until the board has started |
    | `error` | It cannot work, for example because a tool or a device is missing; with the reason |

    - **Every board has its own Target Board MCP, and every instrument its own Equipment MCP**, each a separate process with its own status and its own pair of queues. So a pipeline on board A does not block the instruments of board B. Board B can get work while board A is `busy`, and a restart for board A does not stop the test on board B.
    - It changes the status **before** it starts a step and right after the step ends, so that the status is never ahead of or behind the work.
    - It answers a question about its status at any time, also during a long step, because the native tools run as separate processes.
    - After a restart it first ends processes that are left from the old job, and only then becomes `idle`.
<!-- --8<-- [end:sub-mcp-status] -->

<!-- --8<-- [start:status-place] -->
**The Main MCP keeps one job status for each Sub MCP and each pipeline run, next to its job queues.** So the state of the whole system is known in real time, without asking any Sub MCP:

| In the Main MCP | Holds | When something new arrives |
| :--- | :--- | :--- |
| Job queue | All jobs and responses that wait | It is added at the end |
| **Job status** | Only the current state: status, job ID, step, progress, board, time of the last report | It **replaces** the old value |

- The status of a pipeline run holds the pipeline, the run, for example 37 of 100, the step, the failures so far, and Mock or HIL. The runner reports it in the same way as a Sub MCP.
- The scheduler, `get_mcp_status`, and the reports to the agents all read this one place, so they never show different states.
- The status is written by the Sub MCP and corrected by the Monitor MCP when the Sub MCP is dead. The scheduler only reads it.
- Every change of the state goes to the agents at once through the shared response queue. Progress is sent at an interval, so that it does not fill the queue.
<!-- --8<-- [end:status-place] -->

<!-- --8<-- [start:status-path] -->
**The status takes its own path**, not a queue, so the newest report always replaces the old one:

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    M["SUB MCP, <br/> PIPELINE RUNNER"]
    O["MONITOR MCP"]
    U["JOB STATUS <br/> only the newest"]
    S["SCHEDULER"]
    G["get_mcp_status"]
    A["AI Agent"]
    M -->|"at every change <br/> and at an interval"| U
    O -->|"when a Sub MCP is dead"| U
    U --> S
    U --> G --> A

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class M,O,G mcp
    class U,S focus
    class A entry
```

**Every Sub MCP reports its status directly to the Main MCP, not through a queue:**

- In a queue, a status would wait behind older entries. On its own path the newest report replaces the last one.
- It reports **at once** when the status changes, which makes the job status real time, and in addition at a fixed interval, also when nothing has changed, as a sign of life.
- **The Main MCP gives every Sub MCP a start number.** A Sub MCP registers with the Main MCP each time it starts and gets a new, higher number. It puts this number and a report number, which begins at 1, into every status report and every response.
- The Main MCP accepts only the newest start number, and within it only a higher report number. So a late report from before the restart never replaces a newer one, and the first report after the restart is never taken for an old one.
- The Main MCP saves the last start number in the small file with the job list, so that it goes on counting after its own restart.
- When several reports in a row are missing, the Main MCP sets the status to `unknown` and gives no more jobs, until a report arrives or the Monitor MCP has restarted the Sub MCP.
<!-- --8<-- [end:status-path] -->

<!-- --8<-- [start:scheduler] -->
**The scheduler decides from what the Main MCP knows**, and starts a job only when every answer is yes:

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    subgraph Know["What the MAIN MCP knows"]
        J["JOB LIST <br/> duplicates, projects, <br/> devices in use"]
        U["JOB STATUS <br/> each Sub MCP <br/> and pipeline run"]
        W["JOB QUEUES <br/> order, waiting time"]
        T["STATISTICS <br/> times"]
    end
    S["SCHEDULER"]
    N{"New work, <br/> Sub MCP idle, <br/> devices free?"}
    G["START <br/> the job"]
    X["WAIT <br/> with the reason, <br/> decide again at a change"]
    E["JOIN <br/> the same job"]
    J & U & W & T --> S --> N
    N -->|yes| G
    N -->|not free| X
    N -->|not new| E

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class J,U,W,T,N mcp
    class S focus
    class G result
    class X native
    class E entry
    style Know fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

**The scheduler knows everything that it needs for a decision.** It is the only part that puts jobs into queues and starts them:

| It knows | From | It decides |
| :--- | :--- | :--- |
| **Status** of every Sub MCP and board | Job status | Who can take a job now |
| **State of every queue**: number of jobs, their order, how long they wait, responses that are not processed yet | Request and response queues | Which job is next, and which one has waited too long |
| **Duplicates** | Job list: all waiting and running jobs, and the recently ended ones | Whether a request is new or joins an existing job |
| **Projects in use** | Job list: every project with the agent that owns it | Whether the request comes from the owner |
| **Devices in use** | Job list: every running job with its devices | Whether all devices of the job are free |
| Times | Statistics | What can run in parallel, and when it ends |

- **Every new job is checked for duplicates**, no matter where it comes from: an agent, or a plan of the local LLM. So a job that Claude Code asked for and the local LLM also planned runs only once.
- It checks again right before the start, because a job can be cancelled, or its result can become available, while it waits.
- Each run of a repeated test has its own run number, so the runs are not duplicates of each other.
- It decides again whenever something changes: a new job, a new status, a response, or a device that became free. It handles one change after another, so two decisions never use the same free Sub MCP or board.
- It reads the information at one moment for each decision. If the status of a Sub MCP is too old, it counts as `unknown` and gets no job.
- When a job cannot start, the scheduler records the reason, for example "waits for board A" or "Build MCP is offline". The agents see it with `get_job_status`.
<!-- --8<-- [end:scheduler] -->

<!-- --8<-- [start:two-ways] -->
```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    A["AI Agent"]
    subgraph Many["1. PIPELINE: known steps that repeat, most of the work"]
        R["PIPELINE RUNNER"] --> B["build"] --> D["deploy, flash"] --> T["test"] --> K["Report"]
        T -->|"next run"| B
    end
    subgraph One["2. SUB MCP: a single new question"]
        M["MAIN MCP"] --> S["One Sub MCP"] --> K2["One answer"]
    end
    A ==> R
    A --> M

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class A entry
    class R focus
    class M,S mcp
    class B,D,T native
    class K,K2 result
    style Many fill:#f08c0022,stroke:#f08c00,stroke-width:3px
    style One fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

**An AI agent works in two ways: 1. through a pipeline, 2. through the Sub MCPs.** It uses a pipeline for known steps that repeat, and a Sub MCP for a single new question. It chooses or defines the pipeline and analyzes the report, but takes no part in the steps.
<!-- --8<-- [end:two-ways] -->

<!-- --8<-- [start:pipeline-macro] -->
**A pipeline is a macro**: a list of steps that is defined before and repeats fast. Most of the work of the AI agents is a pipeline, a ready one or one that they have defined themselves:

- A whole run is **one job**. The **Pipeline Runner** runs it directly with the Linux native tools, and it does not go step by step through the Sub MCPs and their queues.
- **Its steps run strictly one after another**, in the defined order, with a pause before a step where it is needed (`--pause`). So the order is the same in every run, and no two steps use the board at the same time.
- Runs on the same board also follow one after another. Runs on different boards can go in parallel.
- **It needs no MCP.** The order is fixed, so no AI has to choose a tool in between. The runner is a command that an AI agent, a person, `cron`, or GitHub Actions can start. It only registers with the Main MCP and reports its status; the steps do not go through MCP.
- The MCP tools `run_pipeline`, `stop_pipeline`, and `get_pipeline_result` do the same with the same code, for example for an agent that has no shell. Such a run ends when the agent disconnects; a run of the command does not.
- It uses only the board and the tools of its own steps. The other Sub MCPs stay free.
- The Sub MCPs are for single jobs, for example when an agent looks deeper into a failure.
<!-- --8<-- [end:pipeline-macro] -->

<!-- --8<-- [start:pipeline-first] -->
**A pipeline has priority over single jobs** that need the same board or instrument, because its runs are short and repeat:

- At the start of a run, the runner tells the Main MCP what it uses. **All Sub MCPs that belong to the pipeline change their status to `pipeline`**, hand over the board and the instruments, and refuse other jobs until the run ends. The status names the pipeline and the run.
- This status is the only protection that is needed, because the Main MCP always runs and every run registers there before its first step. If another run uses the same board, the new one waits.
- While the watchdog restarts the Main MCP, which takes a few seconds, a run that has started goes on to its end, the Sub MCPs take no new work, and no new run starts.
- The queues stay FIFO: the scheduler keeps a single job in the job list and puts it into the queue only when no pipeline needs the Sub MCP.
- A job that already runs is not interrupted. A single job that has waited too long gets one turn between two runs.
<!-- --8<-- [end:pipeline-first] -->

<!-- --8<-- [start:no-device-lock] -->
**There is no separate device lock.** All work goes through the one scheduler, so it is enough that the job list shows which running job uses which device:

- The status of a Sub MCP alone is not enough, because several of them use the same board: while the Target Board MCP tests board A, the Debug MCP is `idle` but must not halt board A.
- An agent that wants to work on a board itself, for example to debug it, reserves it with `lock_device`. This is a job like every other: it waits in the queue, has a time limit, and ends with `unlock_device`.
- A person who works in a terminal, for example with `openocd`, also reserves the board first. Work that nobody has registered is not in the job list, and the Main MCP cannot see it.
<!-- --8<-- [end:no-device-lock] -->

<!-- --8<-- [start:mock-hil] -->
- **A board is either virtual (Mock) or real (HIL), and the results are always reported apart:**

    | | **Mock** | **HIL** (hardware in the loop) |
    | :--- | :--- | :--- |
    | Board | Virtual board in QEMU, on the server | Real board through the test interfaces |
    | Finds | Errors in the logic, the boot, and crashes of the firmware | Also errors in timing, power, drivers, peripherals, and wiring |
    | Cannot test | Exact timing, power, test equipment, peripherals of the board | - |
    | User approval | Not needed | Needed before the board is changed |
    | In parallel | Several virtual boards at the same time | One job for each board |

    - Every virtual board has its own Target Board MCP, like a real one. So queues, status, pipelines, and reports work in the same way, and the whole system can be tried without hardware.
    - There are two kinds of virtual boards:

        | Virtual board | Runs | Tests |
        | :--- | :--- | :--- |
        | Cortex-M3 (`qemu-mps2-an385`) | Firmware without an operating system | Boot, UART, GDB, crash dump, profile |
        | ESP32 (`qemu-esp32`) | Firmware of ESP-IDF with FreeRTOS | Boot, UART, GDB |

    - A virtual board with Linux does not exist. Test applications for Linux on a real board through SSH.
    - **The Main MCP sets the type from the settings of the board:** one with `target = "qemu-..."` in `devices.toml` is Mock, every other one is HIL. Neither an agent nor the local LLM can choose or change it.
    - Every job, status, log, report, summary, and GitHub issue shows `MOCK` or `HIL`. Pass rates, statistics, and time estimates are calculated for each type and **never added together**.
    - **A test with `hil` first runs once with `mock`.** If that fails, the hardware is not touched, so a real board is not used for an error that is already known. A pipeline runs only on the board in its settings, for example `Sim-ESP32` on the virtual one and `Board-ESP32` on the real one.
    - **A Mock that passed does not mean that the hardware was tested.**
    - Comparing the results of both gives a first hint, not a proof:

        | Mock | HIL | Look first at |
        | :--- | :--- | :--- |
        | Failed | Failed or not run | The logic of the firmware |
        | Passed | Failed | Timing, drivers, power, wiring, or the board itself |
        | Failed | Passed | The virtual board, which may lack a peripheral, or the test |
<!-- --8<-- [end:mock-hil] -->

<!-- --8<-- [start:job-start] -->
**The Main MCP gives work only by this status:**

1. The scheduler takes the next job of a queue only when its Sub MCP is `idle`, the result of its last job has been processed, and the devices are free.
2. The Main MCP sends the job. The Sub MCP compares it with its own status and either accepts it and becomes `busy`, or refuses it with the reason. Both answers come through its response queue.
3. A refused job stays first in its request queue. So a status that changed at the last moment never leads to two jobs at once.
<!-- --8<-- [end:job-start] -->

<!-- --8<-- [start:monitor-mcp] -->
**The Monitor MCP is a Sub MCP that finds another one that is dead and restarts it.** A Sub MCP that crashed cannot report it itself. The Monitor MCP therefore checks every other Sub MCP at a short interval and sends the result to the Main MCP:

| Check | Finds | State | Action |
| :--- | :--- | :--- | :--- |
| Is the process alive, and does it answer? | A Sub MCP that crashed or hangs | `offline` | **Restart** |
| Does the running step make progress? | A step without output or a sign of life for too long | `stalled` | None; the step ends at its time limit |
| Are its devices connected? | A board, debug adapter, or instrument that is unplugged | `error`, with the device | None; a person must connect it |

- **Restart in this order:**
    1. The Sub MCP misses several checks in a row, or its process is gone. One late answer is not enough.
    2. The Monitor MCP reports `offline` to the Main MCP, which gives it no more jobs, ends the running job as `failed`, and gives its devices to no other job yet.
    3. The Monitor MCP restarts the Sub MCP with `systemctl restart`. This also ends the native tools that it had started.
    4. The Sub MCP registers with the Main MCP, gets a new start number, checks its tools and devices, and reports `idle`. The Main MCP then marks the devices as free and gives it the next job.
- The failed job does not start again by itself. The waiting jobs stay in the request queue, because the queues are in the Main MCP.
- It restarts only the Sub MCP and **never resets the board**. After a crash during a flash, the state of the board is unknown, so the Main MCP marks the board, and the next job must flash it first.
- After several restarts in a short time it stops trying. The state becomes `error`, and the agents are told, because a restart does not repair the cause.
- It also checks the process of every pipeline run. If it dies, the run ends as `failed`; it is not restarted.
- It has no job queue: a check that waits behind a long job would come too late.
- It never opens a UART or uses an instrument, because that would disturb the running test. It checks only that the device is there.
- The watchdog restarts the Monitor MCP if it crashes or hangs. While the results of the Monitor MCP are too old, the Main MCP says so in the status.
<!-- --8<-- [end:monitor-mcp] -->

<!-- --8<-- [start:watchdog] -->
**A watchdog restarts the Main MCP when it is dead.** The Main MCP cannot check itself, and the Monitor MCP only checks the Sub MCPs. So `systemd`, which always runs, is the watchdog:

- The Main MCP sends a sign of life to `systemd` at a short interval (`WatchdogSec`). It sends it from the loop of the scheduler, so a scheduler that hangs is found too, not only a process that has ended.
- When the sign of life is missing, `systemd` ends the Main MCP and starts it again. After several restarts in a short time it stops trying, and the STDIO connector tells the agents that the Main MCP is down.
- **A running pipeline goes on without the Main MCP.** The runner is its own process. It finishes the current run, keeps the result until the Main MCP has confirmed it, and observes the time limit itself.
- **The Sub MCPs go on too.** Each one finishes only its current step, because a flash that is cut off can damage the firmware on the board. It keeps the result until the Main MCP has confirmed it, and takes no new work.
- **After its restart the Main MCP starts in this order:**
    1. It reads the job list from the small file and gives no work yet.
    2. Every Sub MCP and every running pipeline registers again, gets a new start number, and reports its status, its current job, and the results that were not confirmed.
    3. The Main MCP saves these results and reports the single jobs that were running as `interrupted`. It starts none of their next steps. A pipeline run is not interrupted, and a repeated test goes on with the next run.
    4. A device becomes free only when no Sub MCP and no pipeline uses it any more. Devices of a Sub MCP that does not answer stay reserved until the Monitor MCP has restarted it.
    5. Only then the scheduler goes on with the waiting jobs, so a board that is just being flashed is never given to another job. The STDIO connectors connect again by themselves.
<!-- --8<-- [end:watchdog] -->

<!-- --8<-- [start:job-queues] -->
**A single job goes through a pair of queues**, and its time goes into the statistics:

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    A["AI Agent"]
    S["SCHEDULER <br/> which job <br/> is next"]
    subgraph Pair["A pair for each Sub MCP, in the MAIN MCP"]
        Q@{ shape: das, label: "Request <br/> FIFO" }
        P@{ shape: das, label: "Response <br/> FIFO" }
    end
    M["SUB MCP <br/> one job <br/> at a time"]
    D["MAIN MCP <br/> job status"]
    O["AI Agent <br/> status, result, estimate"]
    T[("STATISTICS <br/> time of each step")]
    A -->|request| S --> Q --> M --> P --> D
    D --> O & T

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class A,O entry
    class S focus
    class Q,P,M,D mcp
    class T result
    style Pair fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

**The job queues are in the Main MCP, always as a pair for each Sub MCP:**

| Queue | Direction | Order | Content |
| :--- | :--- | :--- | :--- |
| **Request** | Main MCP to Sub MCP | FIFO; for the local LLM FIFO or priority | Jobs that wait for the Sub MCP |
| **Response** | Sub MCP to Main MCP | **Always FIFO** | Accepted or refused, finished steps, and results, each with the job ID; not the status of the Sub MCP |

- The scheduler puts each job into the request queue of its area. The job leaves the queue when the Sub MCP accepts it.
- A response is never sorted by priority, also not for the local LLM: the result of a job must not arrive before the steps that led to it.
- A Sub MCP puts its response into the queue and goes on, without waiting for the Main MCP. The Main MCP never waits for one queue: it takes the next response from whichever queue has one. So neither side can block the other.
- An entry is removed only after the Main MCP has processed it. No entry is ever dropped; the queue stays short, because a Sub MCP has only one job at a time and progress is part of the status.
- The Main MCP updates the job and the statistics from each response, starts the next job, and passes what concerns an agent on to the shared response queue at the entry.
- Every Target Board MCP and every Equipment MCP has its own pair, so that a busy board or instrument does not delay another one.
- Pipelines do not use these queues. They are only for single jobs.
<!-- --8<-- [end:job-queues] -->

<!-- --8<-- [start:queues-restart] -->
The queues are in the **memory** of the Main MCP. They hold only requests, jobs, status entries, and the IDs of recent requests, never logs or results. The Main MCP also saves the list of jobs in a small file. After a restart by the watchdog, it reports the single jobs that were running as `interrupted` and does not start them again by itself, because the state of the board is unknown.
<!-- --8<-- [end:queues-restart] -->

<!-- --8<-- [start:time-estimates] -->
**A time estimate** comes only from earlier runs that passed:

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    R[("Reports of earlier runs")]
    F{"Same work, <br/> same device, <br/> passed?"}
    N{"Enough <br/> runs?"}
    E["ESTIMATE <br/> usual time to slow time"]
    U["unknown"]
    S["Success rate only"]
    W["START OF A WAITING JOB <br/> rest of the running job <br/> + jobs before it"]
    L["Longer than the slow time: <br/> reported as slow"]
    R --> F -->|yes, the latest| N -->|yes| E
    F -->|failed| S
    N -->|no| U
    E --> W & L

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    class R,S result
    class F,N mcp
    class E focus
    class W,L entry
    class U native
```

**The time estimates come from statistics of earlier runs**, not from the local LLM:

- The Pipeline Runner measures the time of every step and saves it in the report. The statistics are calculated from these reports, so they survive a restart of the server.
- Only passed runs of the same work on the same device count, for example the same pipeline step on the same board, and only the latest ones, because the build time changes with the code. Failed runs count only for the success rate.
- An estimate is a range from the usual time to the slow time, with the number of runs behind it. With too few runs, the status says `unknown` instead of a guess.
- The start of a waiting job is estimated from the rest of the running job and the usual times of the jobs before it, also those in other queues that need the same device.
- A step that takes longer than the slow time is reported as `slow`. It ends only at its time limit.
<!-- --8<-- [end:time-estimates] -->

<!-- --8<-- [start:sub-mcp-tools] -->
- A Sub MCP does its work with the **Linux native tools** of its area. It starts them with an argument list, never with a shell command string.
<!-- --8<-- [end:sub-mcp-tools] -->

<!-- --8<-- [start:local-llm] -->
- **The local LLM is the Sub Agent of Claude Code and Codex.** It does not only take commands: every **request** gets a **response**, and its **status** (`idle`, `busy`, or `error`) goes to the Main MCP at every change, so that the AI agents can read it at any time. It works in three steps:
    1. **Take a job:** an AI agent gives a command, which waits in the queue of the local LLM (FIFO or priority).
    2. **Plan and register:** the local LLM returns a plan through its response queue, and the Main MCP checks and registers it. Then it is free for the next job while the work runs. It runs nothing itself and never uses a native tool directly. Like an AI agent, it has two ways:
        - **1. Pipeline**, for known steps that repeat: it chooses the pipeline, the board, and the number of runs. The Pipeline Runner uses the native tools directly.
        - **2. Sub MCP**, for a single job such as a commit, a log, or a profile: the Main MCP puts the job into the request queue of that Sub MCP. The Local LLM MCP never calls another Sub MCP itself.
    3. **Sort and report:** when the pipeline or the job ends, the Main MCP puts a new job into the request queue of the local LLM. The local LLM reads the logs of the failed runs, sorts them into groups of the same failure, summarizes the results, and reports to the AI agent that gave the command. The report has the job ID, so that the agent can check the logs. The agent reads it with `get_local_llm_report`, analyzes it, and decides what to do next.
<!-- --8<-- [end:local-llm] -->

<!-- --8<-- [start:job-order] -->
Jobs in one request queue run one after another, and different queues run in parallel. From the waiting jobs and the statistics of earlier runs, the scheduler predicts what can run in parallel and when it ends: about as long as the longest queue, not the sum of all queues.
<!-- --8<-- [end:job-order] -->

<!-- --8<-- [start:no-deadlock] -->
**No deadlock:** a job names all devices that it needs, such as a board and an oscilloscope, when it is registered. The scheduler starts it only when all of them are free and assigns them all at once, so no job holds one device while it waits for another.

- A run keeps its devices until its last step ends, so no other job can flash the board between its flash and its test. The only exception is the pause between two runs of a repeated test. The steps use the devices of the run and do not ask for them again.
- Jobs for the same device never overlap, even from different queues, and the scheduler counts them as one after another.
- A job that has waited too long goes next, but never into a pipeline run that has started. So no job waits forever.
- Every job has a time limit. A pipeline goes on when the agent disconnects, so that a repeated test can run overnight; it ends by itself, at its time limit, or with `stop_pipeline`. A device that an agent reserved for its own work becomes free when the agent does not connect again within a short time.
<!-- --8<-- [end:no-deadlock] -->

<!-- --8<-- [start:result-folder] -->
Every pipeline, test, and build has its own folder `result/<job_id>/`, outside Git. The Pipeline Runner saves its runs there itself. A single tool such as `read_register` only returns its answer; waveforms are in `result/captures/`, and reports of the local LLM in `result/reports/`. Each folder has three separate parts:

| Part | Folder | Content |
| :--- | :--- | :--- |
| Report | `report.json`, `run-001/reports/` | The board with `MOCK` or `HIL`, the pipeline, the failure rate, and each step with its result and time. Who asked is only in the reports of the local LLM |
| Log | `run-001/build/`, `test/`, `logs/`, `profiling/` | Output of each step, UART, and profiles, unchanged |
| Analysis summary | At the end of `report.md` | What the local LLM found, marked as unverified. Only with `report = ["local-llm"]` or `delegate_work` |
<!-- --8<-- [end:result-folder] -->

<!-- --8<-- [start:result-forms] -->
People do not have to read `result/` directly. There are three forms for them:

| Form | For | Content |
| :--- | :--- | :--- |
| MkDocs | Browsing all results | [This site](https://jeonghunlee.github.io/MCP-based-Linux-Development-Server/tests/index.html): a page for each published job with its pictures, and lists of all jobs with `mock` or `hil` |
| GitHub Issue | Asking for a test and reading the answer | A comment of `lnxdev-mcp-issues`: each test, how often it failed, and a link to its page. The labels have `mode:mock` or `mode:hil` |
| Report | Sharing one job | One file: `report.md`, or HTML and Word with `lnxdev-report` |
<!-- --8<-- [end:result-forms] -->

<!-- --8<-- [start:result-safety] -->
**Nothing is published by itself.** A result goes to GitHub, and with it to the public site, only with `--publish`, with `report = ["db-branch"]`, or for a GitHub issue. Before that, network addresses, account names, host names, and the serial numbers of adapters are removed. The end of the logs is published only with `publish_details = true`, whole logs never. No program can find every secret, so do not write one into a test or a script.

A summary never replaces its log: it can be wrong, so AI agents check important facts in the log.
<!-- --8<-- [end:result-safety] -->

<!-- --8<-- [start:sub-mcp-limits] -->
- A Sub MCP takes jobs only from its request queue and returns its results only through its response queue. Only its status goes to the Main MCP directly. Sub MCPs never call each other directly, and only the Local LLM MCP can propose new jobs to the Main MCP. The Monitor MCP only checks and restarts Sub MCPs and never gives them work. The watchdog only restarts the Main MCP and the Monitor MCP.
<!-- --8<-- [end:sub-mcp-limits] -->

## 2. Development Environment

<!-- --8<-- [start:environment] -->
| Category | Tools |
| :--- | :--- |
| OS | Ubuntu / Linux |
| AI Agent | Codex / Claude Code |
| Sub Agent | Local LLM (Ollama) |
| Remote Access | SSH |
| IDE | VS Code Remote SSH |
| Version Control | Git |
| Build | What your project uses, such as GCC, Make, CMake, Ninja |
| Cross Compilation | GCC for ARM / ESP-IDF for the ESP32 |
| Debug | GDB / OpenOCD |
| Profiling | perf / Valgrind / strace / gprof / uftrace, see [Profiler](https://jeonghunlee.github.io/MCP-based-Linux-Development-Server/test-framework/profiler.html) |
| Simulation | QEMU / Icarus Verilog / ngspice |
| Circuit Board | KiCad / Gerbv / FastHenry / FastCap / openEMS / GNU Radio / Xyce |
| Test Framework | pytest / cocotb |
| Waveform Analysis | GTKWave / Python / Digilent WaveForms / Saleae Logic 2 |
| Packets | tcpdump; Wireshark is **planned** |
| Automation | systemd / cron / GitHub Actions |
<!-- --8<-- [end:environment] -->

## 3. MCP Transport

<!-- --8<-- [start:transport] -->
| Transport | Interface |
| :--- | :--- |
| STDIO | The connector to the Main MCP, on the development server |
| SSH + STDIO | Remote agent: SSH starts the connector and carries its STDIO |
<!-- --8<-- [end:transport] -->

### 3.1 Remote AI Agent and STDIO

This is the plan. Today each connection starts its own server `lnxdev-agent_mcp` with all tools, which registers what it uses with the Main MCP. The connector and the two queues at the entry are not there yet.

```text
Remote AI Agent (MCP Client)
    |
    | SSH
    |
SSH Server on the Linux Development Server
    |
    | STDIO
    |
STDIO Connector (one for each connection)
    |
    | Unix socket
    |
Request Queue (FIFO, same request runs once) / Response Queue (FIFO, status), shared by all connections
    |
Main MCP (Master, one, always running)
    |
Pipeline Runner (most of the work) or Sub MCP (Slave, single jobs)
    |
Linux Native Tools
    |
Test Interface
    |
Embedded Target / Test Equipment
```

## 4. MCP Tool Interface

`get_system_info`, `get_job_status`, `get_job_results`, `get_mcp_status`, `get_devices`, `get_usb_adapters`, `lock_device`, `unlock_device`, `flash_firmware`, `reset_target`, `read_uart_log`, `write_uart`, `read_register`, `get_crash_dump`, `run_gdb`, `profile_firmware`, `get_cpu_profile`, `get_memory_usage`, `get_local_llm`, `ask_local_llm`, `get_local_llm_result`, `delegate_work`, `get_delegated_work`, `collect_logs`, `get_local_llm_jobs`, `get_local_llm_report`, `get_pipelines`, `build_project`, `get_build_status`, `measure_voltage`, `measure_current`, `capture_waveform`, `get_test_list`, `run_test`, `get_test_result`, `stop_test`, `run_pipeline`, `get_pipeline_result`, and `stop_pipeline` are implemented. `run_rtl_simulation` and `get_waveform` are proposed. The UART tools (pyserial) and `run_gdb` also support real boards. The other target and debug tools support a virtual QEMU board, or a real board with OpenOCD. With a real ESP32, flash, reset, registers, a breakpoint with GDB, and `profile_firmware` work. `get_crash_dump` explains only a Cortex-M, and was not tried with a real one.

| MCP | Tool |
| :--- | :--- |
| **Main MCP** | `get_system_info` |
| **Main MCP** | `get_devices` |
| **Main MCP** | `get_usb_adapters` |
| **Main MCP** | `get_job_status` |
| **Main MCP** | `get_job_results` |
| **Main MCP** | `get_mcp_status` |
| Build MCP | `build_project` |
| Build MCP | `get_build_status` |
| Target Board MCP | `flash_firmware` |
| Target Board MCP | `reset_target` |
| Target Board MCP | `read_uart_log` |
| Target Board MCP | `write_uart` |
| Debug MCP | `read_register` |
| Debug MCP | `get_crash_dump` |
| Debug MCP | `run_gdb` |
| Target Board MCP | `get_test_list` |
| Target Board MCP | `run_test` |
| Target Board MCP | `get_test_result` |
| Target Board MCP | `stop_test` |
| Equipment MCP | `measure_voltage` |
| Equipment MCP | `measure_current` |
| Equipment MCP | `capture_waveform` |
| Profiling MCP | `profile_firmware` |
| Profiling MCP | `get_cpu_profile` |
| Profiling MCP | `get_memory_usage` |
| Build MCP | `run_rtl_simulation` (proposed) |
| Build MCP | `get_waveform` (proposed) |
| **Main MCP** | `lock_device` |
| **Main MCP** | `unlock_device` |
| Pipeline Runner | `get_pipelines` |
| Pipeline Runner | `run_pipeline` |
| Pipeline Runner | `get_pipeline_result` |
| Pipeline Runner | `stop_pipeline` |
| Local LLM MCP | `get_local_llm` |
| Local LLM MCP | `ask_local_llm` |
| Local LLM MCP | `get_local_llm_result` |
| Local LLM MCP | `delegate_work` |
| Local LLM MCP | `get_delegated_work` |
| Local LLM MCP | `collect_logs` |
| Local LLM MCP | `get_local_llm_jobs` |
| Local LLM MCP | `get_local_llm_report` |

## 5. Linux Native Tool vs MCP Tool

### 5.1 Linux Native Tools

<!-- --8<-- [start:native-tools] -->
| Work | Linux native tools |
| :--- | :--- |
| Files and source code | `grep`, `find`, an editor |
| Version control | `git`, `gh` |
| Build | `make`, `cmake`, `ninja`, `gcc` |
| Unit test | `pytest` |
| Debug a program of the server | `gdb`, `strace`, `valgrind` |
| Reach a remote target | `ssh`, `scp` |
<!-- --8<-- [end:native-tools] -->

### 5.2 MCP Tools

<!-- --8<-- [start:mcp-work] -->
| Work | Why MCP |
| :--- | :--- |
| Hardware control: flash, reset, UART, registers | Only one user for each board |
| Test equipment | Only one user for each instrument |
| Validation with real hardware | The run locks what it uses |
| Shared resources and their status | One place knows what is in use |
| Work for the local LLM: CI / CD / CT, logs, profiles, summaries | One queue for all agents |
| External services, such as GitHub issues | The token stays on the server |
<!-- --8<-- [end:mcp-work] -->

## 6. Embedded Target Interface

<!-- --8<-- [start:interfaces] -->
| Interface | Function | Tried with real hardware |
| :--- | :--- | :--- |
| **USB-UART** | Console of the board, log of the firmware | **Yes**, ESP32 |
| **USB-JTAG** | Flash, reset, registers, GDB, through OpenOCD | **Yes**, ESP32 |
| SWD | The same for an ARM processor, through OpenOCD | No |
| Network, SSH | Commands on a board with Linux | No |
| USB | Transfer data with the board | No, only `mock` |
| SPI, I2C, GPIO | Tests of an FTDI adapter and a Digilent; not a connection to a board yet | Only the loopback inside the FTDI chip |
| SCPI | Power supply and multimeter | No |
| Digilent WaveForms SDK | Oscilloscope, logic analyzer, waveform generator | **Yes**, only its inputs |
| Saleae Logic 2 Automation API | Logic analyzer | No |
<!-- --8<-- [end:interfaces] -->

## 7. Test Framework

- Test Framework
    - pytest
    - cocotb
- Test Interface
    - Target Interface
    - Communication Interface
    - Hardware Abstraction
- Test Equipment
    - Oscilloscope
    - Logic Analyzer
    - Power Supply
    - Digital Multimeter
- Test Fixtures
    - Environment Setup
    - Target Initialization
    - Resource Lock
    - Environment Cleanup
- Test Validation
    - Expected Result
    - Measurement Tolerance
    - Pass / Fail Criteria
    - Regression Test
- Test Report
    - Test Result
    - Test Log
    - Measurement Data
    - Waveform Data

## 8. AI Agent Configuration

The rules for all agents are in `AGENTS.md`. Claude Code loads it through `CLAUDE.md`.

### CLAUDE.md

```markdown
@AGENTS.md
```

### Workspace

<!-- --8<-- [start:workspace] -->
```text
~/workspace/
├── project-main/              # the project for the target board (Git)
├── mcp/                       # everything that automates the boards
│   ├── configs/               # devices.toml: boards; <board>.cfg: OpenOCD; pytest.test_equipments.<name>.toml: instruments; server.toml: the server
│   ├── pipeline_runner/       # settings for all pipelines, and one folder for each pipeline
│   │   └── <name>/            # <name>.toml: settings; <name>.sh: steps; README.md
│   ├── tools/                 # programs that they use, such as toolchains and OpenOCD
│   ├── pytest/                # tests of the boards
│   │   ├── fixtures/          # combinations of interfaces and instruments
│   │   ├── test_interfaces/   # communication: uart/, usb/, jtag/, and network/, with mock/ and hil/
│   │   ├── test_equipments/   # instruments: ftdi/, digilent/, saleae/, fpga/, thermal_camera/, and wifi_sniffer/, with mock/ and hil/
│   │   └── test_cases/        # tests: test_fixture_001_uart_timing.py
│   ├── main_mcp/              # Main MCP: its socket, what is in use, and the latest results
│   └── sub_mcp/               # Sub MCPs
│       ├── build/             # Build MCP: log
│       ├── boards/            # Target Board MCP: one folder with a log for each board
│       ├── debug/             # Debug MCP (planned; its jobs run in the Target Board MCP)
│       ├── profiling/         # Profiling MCP: log
│       ├── equipment/         # Equipment MCP: one folder with a log for each instrument
│       ├── git/               # Git MCP (planned; its jobs run through the local LLM)
│       ├── monitor/           # Monitor MCP: checks the other Sub MCPs (planned)
│       └── local-llm/         # Local LLM MCP: log, queue, and history
└── result/
    ├── <job_id>/              # for example 20260115-100000-hello
    │   ├── report.json        # statistics of all runs; report.md is for people
    │   └── run-001/           # one folder for each run
    │       ├── build/
    │       ├── deploy/
    │       ├── test/
    │       ├── debug/         # GDB output and crash dumps
    │       ├── profiling/
    │       ├── logs/          # UART output
    │       └── reports/       # result of the run as JSON
    ├── reports/               # reports of the local LLM and of GitHub issues
    ├── reviews/               # reviews by the AI agents
    ├── captures/              # recorded waveforms: .svg, .csv, .mat for MATLAB, and .vcd for GTKWave
    └── drafts/                # files written by the local LLM
```

| Who | Works in | Role |
| :--- | :--- | :--- |
| AI Agent: Claude Code or Codex | `project-main` **or** the source of this server, on a work branch | Development / Analysis |
| Sub Agent (Local LLM, Ollama) | The project of the AI agent that it works for; drafts in `result/drafts` | CI/CD/CT / Logs / Git |

There are **two projects**: `project-main` in the workspace, and the source of this server, which is only in its own repository. **Each one has one AI agent at a time**. So Claude Code can work on the target while Codex works on the MCP server. In the same project the agents take turns: the next one starts when the one before has committed its work.

Each folder has **one kind of author**:

| Folder | Filled by | Why it is separate |
| :--- | :--- | :--- |
| `project-main/` | Developers and AI agents | It keeps its own structure. Its tests belong to the commit of the firmware, so an old version is tested with its own tests. With several boards, each project has its own folder next to it |
| `mcp/configs/` | The user | Internal details of the boards and instruments, so it is never in Git |
| **`mcp/pipeline_runner/`** | The user and AI agents | One folder for each pipeline, with its settings and its steps |
| `mcp/tools/` | The user | Programs that pipelines and MCPs use; they are installed, not written |
| `mcp/pytest/` | The user and AI agents | Tests of the boards that the pipelines run, and the fixtures that connect the interfaces and instruments |
| `mcp/main_mcp/`, `mcp/sub_mcp/` | The running MCPs | Nobody edits them by hand |
| `result/<job_id>/` | Pipelines and jobs | Everything about one job is in one place, also when it repeats 100 times |

The local LLM works on command of Claude Code or Codex: it runs the pipelines, collects the logs, commits, and writes the pull requests. Its drafts go to `result/drafts`. The agents analyze its reports.
<!-- --8<-- [end:workspace] -->

## 9. Security & Resource Management

| Part | Today |
| :--- | :--- |
| Login | SSH key. The server opens no port of its own |
| Hardware reservation | The Main MCP gives each device to one process at a time |
| Time limits | Every lock and every step has one |
| Outputs of instruments | Tests drive pins only with `allow_outputs = true` |
| Approval for real hardware | `--approved` in a terminal, `hil = true` for issues. An AI agent has to ask the user: the server marks the tools that change something, but does not refuse them |
| Commands | Started with an argument list, never as a shell command string. GDB allows only a fixed list |
| Logs | Pipelines and tests keep the output of each step, and the local LLM keeps its jobs. Single MCP calls are not logged |
| One agent for each project | A rule for the agents; a check by the Main MCP is **planned** |

## 10. Project Structure

| Project | Role |
| :--- | :--- |
| MCP-based-Linux-Development-Server | Linux Development MCP Server |
| AI-driven-CI-CT | Embedded Test & Validation Framework |

## 11. Component Roles

<!-- --8<-- [start:roles] -->
| Component | Role |
| :--- | :--- |
| AI Agent (Codex / Claude Code) | Command / Analysis / Difficult development / Review |
| Sub Agent (Local LLM, Ollama) | Takes jobs from its queue, registers pipelines, sorts failures, and reports to the AI agent: repeated tests, CI / CD / CT, Git, logs, and profiles |
| Linux Native Tools | Execution |
| Main MCP (Master) | **Today:** knows who uses which board, instrument, and pipeline / Status of each Sub MCP / Latest results / Request and response queues of the Sub MCPs that are processes of their own, which it starts again when they are dead. **Planned:** single entry point with a request queue for all agents / Only one AI agent at a time for each project / Status through a response queue / Scheduler |
| Pipeline Runner | A command without MCP that does most of the work: runs a defined pipeline directly with the Linux native tools, repeats it fast, saves the reports and logs with Mock and HIL apart, publishes them if asked, and reports to the Main MCP |
| Monitor MCP | **Planned**; the Main MCP does a part of it today. Checks every other Sub MCP and its devices, reports to the Main MCP, and restarts a Sub MCP that is dead |
| Watchdog (`systemd`) | Restarts the Main MCP when it crashes or hangs, later also the Monitor MCP |
| Sub MCP (Slave) | Runs the single jobs of one area: build, profiling, target board (one Sub MCP for each board), debug, equipment (one for each instrument), Git, local LLM. A status that each one reports itself is **planned** |
| Test Framework | Test / Validation |
| Test Interface | Connection to targets and equipment |
| Embedded Target | Device under test |
| Test Equipment | Power / Measurement |
<!-- --8<-- [end:roles] -->

## License

Copyright © 2026 Jeonghun Lee. This project is licensed under the [GNU General Public License v3.0](LICENSE) (`GPL-3.0-only`).

The firmware [wifisniffer](https://github.com/JeonghunLee/wifisniffer) is a separate project of the same author. It is not part of this repository and has its own license, the [Apache License 2.0](https://github.com/JeonghunLee/wifisniffer/blob/main/LICENSE).
