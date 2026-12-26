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
    | **Settings** | This software: its version, and what it is allowed to do, such as tests from issues and the local LLM |
    | **Setup Target Board** | Each board of the server, real or virtual, with its settings |
    | **Setup Equipment** | Each instrument, whether it is connected, and its settings |
    | **Setup Interface** | Each connection to a board, what it goes through, and whether it works |
    | **Installed Programs** | The programs that the tests and pipelines use, by kind: build, debug, test tools, and others |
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

!!! example "Screen: the page of a server"
    Select a server in the list or in the menu.

    ![Page of Server-JH with the software version as links, the operating system, and the menu of the sections](imgs/server.png)

    | On the screen | Select it to see |
    |---|---|
    | **`v0.12.0`** | The release that the server is based on |
    | **`+ 7 commits`** | What was changed since this release |
    | **`19c7f6a`** | Exactly the source that is installed |
    | `described on` | When the server sent this page. Later changes are not in it |
    | **On this page**, on the right | The other sections: settings, boards, equipment, interfaces, tests, pipelines, and programs |

## Settings of a Server

<br/>

The page of each server has four sections for its settings, with the values that are in use there: **Settings** for this software, then **Setup Target Board**, **Setup Equipment**, and **Setup Interface**.

!!! question "Why is this important"
    | Setting | What it explains |
    |---|---|
    | **`hil`** is `off` | A test with real hardware from an issue does not start |
    | **`allow_outputs`** is `off` | Tests that drive pins are left out, to protect the board |
    | **`most_repeats`** is 100 | An issue cannot ask for 500 runs |
    | **`queue_limit`** is reached | The agent does the work itself instead of the local LLM |

| Section on the page | File on the server, in `mcp/configs/` | Change |
|---|---|---|
| **Settings**: Tests From GitHub Issues | `server.toml`, `[issues]` | See [Setup GitHub](../github-setup.md) |
| **Settings**: Results on This Site | `server.toml`, `[db_branch]` | See [Test Results](index.md#setup) |
| **Settings**: Local LLM | `server.toml`, `[local_llm]` | See [Local LLM](../tools/local-llm.md) |
| **Settings**: GitHub MCP | `server.toml`, `[github]` | See [GitHub MCP](../tools/github-mcp.md) |
| **Setup Target Board** | `devices.toml` | See [Target Board](../target-board.md) |
| **Setup Equipment** | `pytest.test_equipments.<name>.toml` | See [Test Equipment](../test-framework/test-equipment.md) |
| **Setup Interface** | `devices.toml`: `serial`, `openocd`, `ssh`, and `power` of a board | See [Test Interface](../test-framework/test-interface.md) |

After a change, run `lnxdev-config --server --publish`, so that the page shows it.

!!! danger "Never on the page"
    Tokens, addresses, account names, serial numbers, and ports. The page shows only settings from a fixed list, so a new setting is not published by accident.

## Manage Servers

<br/>

Nobody writes these pages. **Each server describes itself**, and sends this with every published result. The site then adds it to this list and to the menu below **Remote Server**.

```mermaid
flowchart LR
    A["Server-JH <br/> describes itself"] -->|server.json| DA[("db_result_00")]
    B["Next server <br/> describes itself"] -->|server.json| DB[("db_result_01")]
    DA --> PAGE["REMOTE SERVER <br/> one row and one <br/> page for each"]
    DB --> PAGE

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A,B entry
    class DA,DB result
    class PAGE focus
```

| Goal | Do this on the server |
|---|---|
| **Add a server** | Give it a new name with `server = "Server-JH"` in `[db_branch]` of `server.toml`, then run `lnxdev-config --server --publish`. Add the name to the form, so that [issues can choose it](../tools/repeat-tests.md#choose-the-server) |
| **Rename a server** | Change `server`, and write the old name into `former_names = ["server-a"]`. The site then shows the old results under the new name |
| See what would be sent | `lnxdev-config --server` |
| Update it at once, for example after an installation | `lnxdev-config --server --publish` |
| Update it later | Nothing: the next published result does it |
| Take the saved settings, for example after a new installation | `lnxdev-config --restore Server-JH`, see [Saved Settings](#saved-settings) |
| Add a pipeline | Create its folder in `mcp/pipeline_runner` |
| Add a board or an instrument | Add it to `mcp/configs`, for example with `lnxdev-config --write` |

!!! warning "One name for each server"
    Two servers with the same name replace the description of each other. Without `former_names`, an old name stays in the list as a server of its own.

!!! danger "These pages can be public"
    Host names, IP addresses, account names, serial numbers, and ports are never sent. The names and descriptions of boards and instruments in `mcp/configs` are, and the [saved settings](#saved-settings), so do not write secrets there.

## Saved Settings

<br/>

Each server also saves its **settings files and its own pipelines** on its own [DB Branch](index.md#db-branches), in `docs/tests/<server>/settings/`. After a new installation, one command brings them back.

```mermaid
flowchart LR
    OLD["Server-JH <br/> mcp/configs"] -->|"without private values"| DB[("db_result_00 <br/> settings")]
    DB -->|"lnxdev-config --restore"| NEW["New installation <br/> mcp/configs"]
    YOU["You"] -->|"private values"| NEW

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class OLD,YOU entry
    class DB focus
    class NEW result
```

1. Install the server, for example [through SSH](../mcp-server.md#install-from-the-repository).

2. Look at the saved settings. This changes nothing.

    ```bash
    lnxdev-config --restore Server-JH --repository JeonghunLee/MCP-based-Linux-Development-Server
    ```

3. Take them, then set the private values that the command names.

    ```bash
    lnxdev-config --restore Server-JH --repository JeonghunLee/MCP-based-Linux-Development-Server --write
    lnxdev-config --check
    ```

| Setting | On the DB Branch |
|---|---|
| Boards, instruments, channels, limits, local LLM, folders | **Saved** |
| Serial port, `serial_number`, `ssh`, network addresses | **Only the name**, such as `# private: serial`. A serial port is found again if the board names its instrument in `equipments` and it is connected |
| `allow_outputs`, and `hil` of `[issues]` | **Only the name**: decide again on the new server whether programs may drive pins and use real boards |
| **Own pipelines**: settings, steps, and README | **Saved** with `publish_details = true`, because each server has other ones. Those of the repository come with the installation |
| A pipeline with an address, an account, or a password in its files | Not saved; `lnxdev-config --server` names it |
| Comments in the settings, tokens, SSH keys | Never |

!!! note "Nothing is lost"
    A private value that the server already has stays. A file that changes is kept next to it as `<name>.before-restore`. If the result is not valid, everything stays as it was.

!!! warning "Not saved yet"
    Own tests in `mcp/pytest`, other files in the folder of a pipeline, the entry in `cron`, installed programs, and the GitHub token. See [Version Control](../workspace.md#version-control) and [Install Tools](../install-tools.md).
