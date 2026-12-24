# Tool Overview

<br/>

!!! abstract "Tool Overview"
    The tools that agents can call today. Each one that works on a device needs its [lock](device-locks.md) first.

```mermaid
flowchart LR
    LIST["get_devices"] --> LOCK["lock_device"]
    LOCK --> FLASH["flash_firmware"]
    FLASH --> UART["read_uart_log"]
    UART --> OK{"Works?"}
    OK -->|yes| UNLOCK["unlock_device"]
    OK -->|no| DUMP["get_crash_dump"]
    DUMP -->|fix and rebuild| FLASH

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class LIST,LOCK entry
    class FLASH,UART,UNLOCK result
    class DUMP focus
```

## Tools

<br/>

| Group | Tool | Purpose | Needs lock |
|---|---|---|---|
| System | `get_system_info` | OS, kernel, CPU, memory, root disk, and uptime | No |
| Device | `get_devices` | Shared devices and who has locked them | No |
| Device | `lock_device` | Lock a device for exclusive use, or extend the lock | No |
| Device | `unlock_device` | Release a device; a virtual board stops | Yes |
| Target | `flash_firmware` | Load an ELF file onto a device and start it | Yes |
| Target | `reset_target` | Reset a device and restart its firmware | Yes |
| Target | `read_uart_log` | UART output since the last flash or reset | Yes |
| Debug | `read_register` | A core register, peripheral register, or memory word | Yes |
| Debug | `get_crash_dump` | Fault type, cause, failing instruction, registers, and stack | Yes |

!!! danger "Tools that change device state"
    `flash_firmware` and `reset_target` replace or restart the running firmware.
    On real hardware, agents must ask for approval first.

!!! note "Reading can have side effects"
    Some peripheral registers change when `read_register` reads them, for example flags that clear on read.

!!! success "Next"
    Register your boards in [Device Locks](device-locks.md), or start without hardware on the [Virtual Board](virtual-board.md).
