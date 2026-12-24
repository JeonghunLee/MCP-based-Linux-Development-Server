# MCP-based Linux Development Server

## 1. System Architecture

<!-- --8<-- [start:architecture] -->
```mermaid
flowchart TD
    subgraph Agent["AI Agent"]
        A1[Codex]
        A2[Claude Code]
        A3[Local LLM Agent]
    end

    subgraph Network["Remote Connection"]
        N1[SSH + STDIO]
        N2[Streamable HTTP]
    end

    subgraph Linux["Linux Development Server"]
        MCP[MCP Server]

        B1[Build & Toolchain]
        B2[Debug & Profiling]
        B3[Test & Validation]
        B4[Hardware Control]
        B5[Git & Workspace]
        B6[System Monitoring]

        CLI[Linux Native Tools]

        MCP --> B1 & B2 & B3 & B4 & B5 & B6
        B1 & B2 & B3 & B4 & B5 & B6 --> CLI
    end

    subgraph Target["Embedded Target & Equipment"]
        T1[Embedded SoC]
        T2[MCU / RTOS]
        T3[FPGA]
        T4[Test Equipment]
    end

    A1 & A2 & A3 --> N1 & N2
    N1 & N2 --> MCP
    CLI --> T1 & T2 & T3 & T4

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A1,A2,A3 entry
    class MCP focus
    class T1,T2,T3,T4 result
```
<!-- --8<-- [end:architecture] -->

## 2. Development Environment

<!-- --8<-- [start:environment] -->
| Category | Tools |
| :--- | :--- |
| OS | Ubuntu / Linux |
| AI Agent | Codex / Claude Code / Local LLM Agent |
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
Embedded Target / Test Equipment
```

## 4. MCP Tool Interface (Proposed)

`get_system_info`, `get_devices`, `lock_device`, `unlock_device`, `flash_firmware`, `reset_target`, `read_uart_log`, `read_register`, and `get_crash_dump` are implemented. The other tools are proposed. The target and debug tools currently support a virtual QEMU board only.

| Category | MCP Tool |
| :--- | :--- |
| System | `get_system_info` |
| System | `get_devices` |
| Build | `build_project` |
| Build | `get_build_status` |
| Target | `flash_firmware` |
| Target | `reset_target` |
| Target | `read_uart_log` |
| Debug | `read_register` |
| Debug | `get_crash_dump` |
| Test | `get_test_list` |
| Test | `run_test` |
| Test | `get_test_result` |
| Equipment | `measure_voltage` |
| Equipment | `measure_current` |
| Equipment | `capture_waveform` |
| Profiling | `get_cpu_profile` |
| Profiling | `get_memory_usage` |
| FPGA | `run_rtl_simulation` |
| FPGA | `get_waveform` |
| Resource | `lock_device` |
| Resource | `unlock_device` |

## 5. Linux Native Tool vs MCP Tool

<!-- --8<-- [start:native-tools] -->
| Function | Interface |
| :--- | :--- |
| Source Code Analysis | AI Agent |
| Source Code Modification | AI Agent |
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
| AI Agent | Development / Planning / Analysis |
| Linux Native Tools | Execution |
| MCP | Integration / Remote Control |
| Test Framework | Test / Validation |
| Hardware Interface | Target / Equipment Control |
<!-- --8<-- [end:roles] -->
