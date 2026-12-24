# MCP-based Linux Development Server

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
    subgraph Agent["AI Agent: command"]
        A1["Claude Code"]
        A2["Codex"]
    end

    MCP["MCP Server <br/> linux-dev-mcp"]

    subgraph LLM["Sub Agent, Local LLM (Ollama): all easy work"]
        QUEUE["Queue <br/> FIFO or priority"]
        LOCK["Device lock <br/> one job for each board"]
        LOGS["Collect logs <br/> UART, /proc, /sys"]
        GIT["Git <br/> commit, push, pull request"]
        subgraph Pipeline["CI / CD / CT"]
            CI["CI <br/> Build"]
            CD["CD <br/> Deploy, then flash"]
            C1["CT <br/> Target test"]
            C2["CT <br/> Equipment test"]
            C3["CT <br/> Linux debug, profiler"]
            RATE["Repeat <br/> failure rate"]
            CI --> CD --> C1 & C2 & C3 --> RATE
        end
        QUEUE --> LOCK & LOGS & GIT
        LOCK --> CI
    end

    subgraph Interface["Test Interface"]
        I1["UART / USB / Ethernet"]
        I2["JTAG / SWD"]
        I3["SPI / I2C / GPIO"]
        I4["VISA / SCPI"]
    end

    subgraph Target["Embedded Target"]
        T1["SoC"]
        T2["MCU / RTOS"]
        T3["FPGA"]
    end

    subgraph Equipment["Test Equipment"]
        E1["Oscilloscope <br/> Logic Analyzer"]
        E2["Power Supply <br/> Multimeter"]
    end

    REPORT["Report <br/> who, when, request, results"]
    ANALYSIS["AI Agent <br/> analysis, review, next command"]

    A1 & A2 -->|command| MCP
    MCP --> QUEUE
    C1 --> I1 & I2 & I3
    C2 --> I4
    I1 & I2 & I3 --> Target
    I4 --> Equipment
    Equipment -.->|power / measure| Target
    LOGS & GIT & RATE --> REPORT
    REPORT --> ANALYSIS

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A1,A2,ANALYSIS entry
    class MCP,LOCK,REPORT focus
    classDef target fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class QUEUE,LOGS,GIT,CI,CD,C1,C2,C3,RATE result
    class I1,I2,I3,I4,T1,T2,T3,E1,E2 target
    style Agent fill:#1c7ed611,stroke:#1c7ed6,stroke-dasharray:5 5
    style LLM fill:#2f9e4411,stroke:#2f9e44,stroke-dasharray:5 5
    style Pipeline fill:#2f9e4411,stroke:#2f9e44,stroke-dasharray:5 5
    style Interface fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
    style Target fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
    style Equipment fill:#7048e811,stroke:#7048e8,stroke-dasharray:5 5
```
<!-- --8<-- [end:architecture] -->

## 2. Development Environment

<!-- --8<-- [start:environment] -->
| Category | Tools |
| :--- | :--- |
| OS | Ubuntu / Linux |
| AI Agent | Codex / Claude Code |
| Sub Agent | Local LLM (Ollama) |
| Remote Access | SSH / VPN / Tailscale |
| IDE | VS Code Remote SSH |
| Session Management | tmux |
| Version Control | Git / Git Worktree |
| Build | GCC / Clang / Make / CMake / Ninja |
| Cross Compilation | Cross Toolchain / Yocto / Buildroot |
| Debug | GDB / OpenOCD / JTAG |
| Profiling | perf / ftrace / Nsight Systems |
| Simulation | QEMU / Verilator / Icarus Verilog |
| Test Framework | pytest / unittest / cocotb |
| Waveform Analysis | GTKWave / Python |
| Container | Docker / Dev Container |
| Automation | systemd / cron / GitHub Actions |
<!-- --8<-- [end:environment] -->

## 3. MCP Transport

<!-- --8<-- [start:transport] -->
| Transport | Interface |
| :--- | :--- |
| STDIO | Local Process |
| SSH + STDIO | Remote Process |
| Streamable HTTP | HTTP / HTTPS |
<!-- --8<-- [end:transport] -->

### 3.1 Remote MCP (SSH + STDIO)

```text
AI Agent (MCP Client)
    |
    | STDIO
    |
SSH Client
    |
    | Ethernet / VPN
    |
Remote SSH Server
    |
    | STDIO
    |
MCP Server
    |
Linux Native Tools
    |
Test Interface
    |
Embedded Target / Test Equipment
```

## 4. MCP Tool Interface (Proposed)

`get_system_info`, `get_devices`, `lock_device`, `unlock_device`, `flash_firmware`, `reset_target`, `read_uart_log`, `write_uart`, `read_register`, `get_crash_dump`, `run_gdb`, `profile_firmware`, `get_cpu_profile`, `get_memory_usage`, `get_local_llm`, `ask_local_llm`, `get_local_llm_result`, `delegate_work`, `get_delegated_work`, `collect_logs`, `get_local_llm_jobs`, `get_local_llm_report`, `get_pipelines`, `run_pipeline`, and `get_pipeline_result` are implemented. The other tools are proposed. The UART tools and `run_gdb` also support real boards; the other target and debug tools and `profile_firmware` support a virtual QEMU board only.

| Category | MCP Tool |
| :--- | :--- |
| System | `get_system_info` |
| System | `get_devices` |
| Build | `build_project` |
| Build | `get_build_status` |
| Target | `flash_firmware` |
| Target | `reset_target` |
| Target | `read_uart_log` |
| Target | `write_uart` |
| Debug | `read_register` |
| Debug | `get_crash_dump` |
| Debug | `run_gdb` |
| Test | `get_test_list` |
| Test | `run_test` |
| Test | `get_test_result` |
| Equipment | `measure_voltage` |
| Equipment | `measure_current` |
| Equipment | `capture_waveform` |
| Profiling | `profile_firmware` |
| Profiling | `get_cpu_profile` |
| Profiling | `get_memory_usage` |
| FPGA | `run_rtl_simulation` |
| FPGA | `get_waveform` |
| Resource | `lock_device` |
| Resource | `unlock_device` |
| Pipeline (CI / CD / CT) | `get_pipelines` |
| Pipeline (CI / CD / CT) | `run_pipeline` |
| Pipeline (CI / CD / CT) | `get_pipeline_result` |
| Local LLM | `get_local_llm` |
| Local LLM | `ask_local_llm` |
| Local LLM | `get_local_llm_result` |
| Local LLM | `delegate_work` |
| Local LLM | `get_delegated_work` |
| Local LLM | `collect_logs` |
| Local LLM | `get_local_llm_jobs` |
| Local LLM | `get_local_llm_report` |

## 5. Linux Native Tool vs MCP Tool

<!-- --8<-- [start:native-tools] -->
| Function | Interface |
| :--- | :--- |
| Source Code Analysis | AI Agent |
| Source Code Modification | AI Agent |
| Command / Analysis | AI Agent |
| Easy Tasks (Summaries / Drafts / Simple Code) | Local LLM |
| CI / CD / CT Execution | Local LLM / MCP |
| Commit / Push / Pull Request | Local LLM / Git CLI / GitHub CLI |
| Log Collection (UART / proc / sys) | Local LLM / MCP |
| File Management | Linux CLI |
| Git Management | Git CLI |
| Build | Make / CMake / CLI |
| Remote Target Access | SSH |
| Debugging | GDB CLI |
| Unit Test | pytest / unittest CLI |
| Hardware Control | Python API / MCP |
| Test Equipment Control | MCP |
| Hardware Validation | Test Framework / MCP |
| Shared Resource Management | MCP / Resource Lock |
| External Service Integration | MCP |
<!-- --8<-- [end:native-tools] -->

## 6. Embedded Target Interface

<!-- --8<-- [start:interfaces] -->
| Interface | Function |
| :--- | :--- |
| Ethernet | TCP/IP / SSH / Network Test |
| USB | USB Device / Serial / Debug |
| UART | Serial Console / Firmware Log |
| JTAG | SoC / MCU / FPGA Debug |
| SWD | ARM MCU Debug |
| SPI | Peripheral Control |
| I2C | Sensor / PMIC / Peripheral Control |
| GPIO | Hardware Control / Signal Monitoring |
| VISA / SCPI | Test Equipment Control |
<!-- --8<-- [end:interfaces] -->

## 7. Test Framework

- Test Framework
    - pytest
    - unittest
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

```text
project/
├── AGENTS.md
├── CLAUDE.md
├── src/
├── include/
├── tests/
├── configs/
└── docs/
```

### CLAUDE.md

```markdown
@AGENTS.md
```

### Workspace

<!-- --8<-- [start:workspace] -->
```text
~/workspace/
├── project-main/          # integration and release, kept clean
├── project-codex/         # Codex worktree
├── project-claude/        # Claude Code worktree
├── project-ollama/        # worktree for work done by the local LLM
├── common/
│   ├── mcp_server/        # the installed MCP server that all agents use
│   ├── toolchains/
│   ├── test_interfaces/   # for example OpenOCD configurations
│   ├── test_equipment/    # for example instrument drivers and scripts
│   └── resource_manager/  # devices.toml and the lock files
└── artifacts/             # written by run_pipeline
    ├── build/
    ├── deploy/
    ├── test/
    ├── debug/             # GDB output and crash dumps
    ├── profiling/
    ├── logs/              # UART output
    └── reports/           # result of each run as JSON
```

| Workspace | AI Agent | Role |
| :--- | :--- | :--- |
| `project-main` | - | Integration / Release |
| `project-codex` | Codex | Development / CI/CD/CT |
| `project-claude` | Claude Code | Development / CI/CD/CT |
| `project-ollama` | Sub Agent (Local LLM, Ollama) | Development / CI/CD/CT / Analysis |

The local LLM works on command of Claude Code or Codex: it runs the pipelines, collects the logs, commits, and writes the pull requests. Its drafts go to `project-ollama`. The agents analyze its reports.
<!-- --8<-- [end:workspace] -->

## 9. Security & Resource Management

- SSH Key Authentication
- VPN
- TLS / Client Authentication
- MCP Tool Permission
- Hardware Access Permission
- Hardware Resource Lock
- Resource Timeout
- Agent Workspace Isolation
- Command Execution Logging
- Test Result Logging

## 10. Project Structure

| Project | Role |
| :--- | :--- |
| local-ai-agent-mcp | Linux Development MCP Server |
| AI-driven-CI-CT | Embedded Test & Validation Framework |

## 11. Component Roles

<!-- --8<-- [start:roles] -->
| Component | Role |
| :--- | :--- |
| AI Agent (Codex / Claude Code) | Command / Analysis / Difficult development / Review |
| Sub Agent (Local LLM, Ollama) | All easy work: CI / CD / CT, repeated tests, Git, and logs |
| Linux Native Tools | Execution |
| MCP | Integration / Remote Control |
| Test Framework | Test / Validation |
| Test Interface | Connection to targets and equipment |
| Embedded Target | Device under test |
| Test Equipment | Power / Measurement |
<!-- --8<-- [end:roles] -->
