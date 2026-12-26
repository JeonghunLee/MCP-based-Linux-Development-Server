# Target Board

<br/>

!!! abstract "Target Board"
    How work really reaches the board. There are **two ways**, and both start at the [Main MCP](tools/main-mcp.md): **1. Main MCP → Pipeline** and **2. Main MCP → Sub MCP**.
    Claude Code, Codex, and the [Local LLM](tools/local-llm.md) all use the same two ways.

## What Is the Target Board

<br/>

The target board is the hardware that runs your firmware or Linux. A **real board (HIL)** is connected with cables, and a **virtual board (MOCK)** runs in QEMU. Both are used in the same way, and their results are reported apart.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    AGENT["AI Agent <br/> or Local LLM"]
    MAIN["MAIN MCP <br/> who may use <br/> the board"]
    PIPE["1. PIPELINE RUNNER <br/> known steps, <br/> repeated"]
    SUB["2. SUB MCP <br/> one job <br/> at a time"]
    subgraph Tools["Linux native tools"]
        T1["pyserial: UART"]
        T2["ssh"]
        T3["openocd, gdb"]
        T4["QEMU"]
    end
    subgraph Boards["Target Board"]
        HIL["HIL <br/> real board"]
        MOCK["MOCK <br/> virtual board"]
    end
    AGENT <--> MAIN
    MAIN <--> PIPE & SUB
    PIPE --> Tools
    SUB --> Tools
    T1 & T2 & T3 --> HIL
    T4 --> MOCK

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef native fill:#0c859933,stroke:#0c8599,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class AGENT entry
    class MAIN,PIPE,SUB focus
    class T1,T2,T3,T4 native
    class HIL,MOCK target
    style Tools fill:#0c859911,stroke:#0c8599,stroke-dasharray:5 5
    style Boards fill:#e6498011,stroke:#e64980,stroke-dasharray:5 5
```

### Boards in Use

| Board | Real or virtual | What it does here | Connection |
|---|---|---|---|
| **ESP32** | Real | The board that is tested: `Board-ESP32` | USB-UART and USB-JTAG through an [FTDI adapter](test-framework/test-equipment.md#ftdi) |
| **ESP32-S3** (DevKitC-1) | Real | The [Wi-Fi sniffer](test-framework/test-equipment.md#wi-fi-sniffer): it listens to the ESP32 | Its own USB port |
| **ESP32**, imitated | Virtual | The same firmware without hardware: `Sim-ESP32` | QEMU |
| **Cortex-M3** | Virtual | A small example: `sim-1` | QEMU |

!!! info "The ESP32-S3 is a board and an instrument"
    It is a real board with its own firmware. In a test it **measures** another board, so its settings are in the test equipment, and the ESP32 is the **Target Board** of the result.

## Main MCP to Pipeline

<br/>

For **known steps that repeat**. The Main MCP reserves the board once, and then the steps run without it and without any AI in between.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    A1["1. AI AGENT <br/> lnxdev-pipeline <br/> run hello"]
    M1["2. MAIN MCP <br/> reserves the board <br/> status: pipeline"]
    subgraph Run["PIPELINE RUNNER: no AI, no MCP in between"]
        CI["3. CI <br/> build"] --> CD["4. CD <br/> deploy, flash"] --> CT["5. CT <br/> UART, then <br/> SSH, GDB"]
    end
    M2["6. MAIN MCP <br/> board is free <br/> status: idle"]
    A2["7. REPORT <br/> errors, warnings, <br/> failure rate"]
    B["Target Board"]
    A1 --> M1 --> CI
    CT -->|repeat| CT
    CT --> M2 --> A2
    CD --> B
    CT <-->|logs| B

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class A1 entry
    class M1,M2 mcp
    class CI,CD,CT focus
    class A2 result
    class B target
    style Run fill:#f08c0011,stroke:#f08c00,stroke-dasharray:5 5
```

| Step | What happens |
|---|---|
| **2** | Only one run can have the board. Another agent sees who uses it and when the run usually ends |
| **3, 4** | Only for a new build. With `--continuous`, the same build is only tested again |
| 5 | The UART comes first, because it also works when the network does not. `get_job_status` shows the current run and step |
| 6 | The board is also released when the pipeline fails or is stopped |
| **7** | The agent reads one report and analyzes only what failed |

## Main MCP to Sub MCP

<br/>

For **one new question**, for example why the board crashed. The agent looks at every answer and then decides on the next job.

```mermaid
---
config:
  layout: elk
  flowchart:
    curve: step
---
flowchart LR
    A1["1. AI AGENT <br/> lock_device"]
    M1["2. MAIN MCP <br/> reserves the board <br/> status: busy"]
    S1["3. TARGET BOARD MCP <br/> read_uart_log"]
    A2["4. AI AGENT <br/> sees a fault, <br/> decides"]
    S2["5. DEBUG MCP <br/> get_crash_dump"]
    A3["6. AI AGENT <br/> finds the cause, <br/> unlock_device"]
    M2["7. MAIN MCP <br/> board is free <br/> status: idle"]
    B["Target Board"]
    A1 --> M1 --> S1 --> A2 --> S2 --> A3 --> M2
    S1 <-->|log| B
    S2 <-->|registers| B

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0066,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#f08c0033,stroke:#f08c00,stroke-width:2px
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class A1,A2,A3 entry
    class M1,M2 mcp
    class S1,S2 focus
    class B target
```

| Step | What happens |
|---|---|
| **1, 2** | The agent reserves the board for its own work. While it has the board, no pipeline can start on it |
| 3 | The **Target Board MCP** reads the boot log and returns it as its response |
| **4** | The difference to a pipeline: the agent looks at the answer and chooses the next job |
| 5 | The **Debug MCP** reads the registers and the stack of the same board. It explains only a Cortex-M; for an ESP32, use `run_gdb` instead |
| 6, 7 | The process of the board ends, and the board is free again. This also happens at the time limit or when the connection closes |

!!! info "Today and later"
    Every reserved board has a **Target Board MCP**, a process of its own. Each job goes through its request and response queue in the Main MCP. Only one process can hold the connection to a board, so its GDB and firmware profiling jobs run there as well; a Debug MCP of its own is planned.
    Boards of a Main MCP that runs in another Linux account are used directly by the server of the agent.

!!! warning "A job that was cut off is never repeated"
    If the Target Board MCP ends during a job, the job fails with the reason, because it may already have changed the board. Check the state of the board first. A virtual board has to be flashed again; the log of a serial port starts again.

## Which Way

<br/>

| | **1. Pipeline** | 2. Sub MCP |
|---|---|---|
| Question | Does it still work? How often does it fail? | Why does it fail? |
| Board reserved by | The pipeline itself | The agent, with `lock_device` |
| Who decides on the next step | Nobody: the order is fixed | The agent, after each answer |
| Runs at night | Yes | No |
| Result | One report with the failure rate | One answer for each job |

They belong together: the pipeline finds the failure, the agent finds the cause through the Sub MCPs, corrects the code, and starts the pipeline again.

!!! danger "Real boards"
    Flashing, resetting, and switching the power change a real board. The agent asks for approval first. A virtual board needs none.

!!! success "Next"
    Connect a board in [Pipeline Runner](tools/pipeline.md#connect-the-board), or try both ways without hardware on the [Virtual Board](tools/virtual-board.md).
