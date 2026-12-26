# Remote Server

<br/>

!!! abstract "Remote Server"
    The Linux servers that ran the tests. Select a server to see its software version, operating system, interfaces, equipment, and the tests and pipelines that it can run.
    Go Back to the [Test Results](index.md) · [Pytest Results](pytest-results.md) · [Pipeline Results](pipeline-results.md)

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Remote Server** | A Linux computer with boards. You and the AI agents work on it from another PC |
    | **Version** | The release of this software on the server, and how many commits it is ahead of it |
    | **Supported Test IDs** | The tests that can run there. `mock` needs no hardware; `hil` needs the instrument |
    | **Supported Pipelines** | The [pipelines](../tools/pipeline.md) that are set up there |
    | **Interface** | The connection to the Target Board: UART, JTAG, USB, or network |
    | **Equipment** | An instrument that measures or controls the board, such as an oscilloscope |
    | WSL | Linux inside Windows. USB devices have to be attached to it first |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **A result belongs to its server** | A test can fail only because a program is missing or has another version |
    | **You see where a test can run** | Only a server with the instrument can measure |
    | **Servers are different** | Each one has its own instruments, tests, pipelines, and version |
    | You can compare servers | The same test passes on one and fails on the other |

## Servers

<br/>

<!-- result-tabs -->

## Manage Servers

<br/>

Nobody writes these pages. **Each server describes itself**, and sends this with every published result. The site then adds it to this list and to the menu below **Remote Server**.

```mermaid
flowchart LR
    A["Server-JH <br/> describes itself"] -->|server.json| DB[("DB Branch")]
    B["Next server <br/> describes itself"] -->|server.json| DB
    DB --> PAGE["REMOTE SERVER <br/> one row and one <br/> page for each"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A,B entry
    class DB result
    class PAGE focus
```

| Goal | Do this on the server |
|---|---|
| **Add a server** | Give it a new name with `server = "Server-JH"` in `[db_branch]` of `server.toml`, then run `lnxdev-config --server --publish` |
| See what would be sent | `lnxdev-config --server` |
| Update it at once, for example after an installation | `lnxdev-config --server --publish` |
| Update it later | Nothing: the next published result does it |
| Add a pipeline | Create its folder in `mcp/pipeline_runner` |
| Add a board or an instrument | Add it to `mcp/configs`, for example with `lnxdev-config --write` |

!!! warning "One name for each server"
    Two servers with the same name replace the description of each other. After a new name, the old one stays in the list with its results.

!!! danger "These pages can be public"
    Host names, IP addresses, account names, serial numbers, and ports are never sent. The names and descriptions of instruments in `mcp/configs` are, so do not write secrets there.
