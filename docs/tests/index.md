# Test Results

<br/>

!!! abstract "Test Results"
    The results of the development servers. Each server has its own **DB Branch**: a Git branch that stores only test results, like a database.
    [Pipeline reports](../tools/pipeline.md#reports) · [Repeat tests with GitHub issues](../tools/repeat-tests.md)

## Result Pages

<br/>

| Page | Shows |
|---|---|
| **[Pytest Results](pytest-results.md)** | Tests of the Target Board and its instruments, by Test ID |
| **[Pipeline Results](pipeline-results.md)** | Several steps in order, such as build, flash, and test, by pipeline |
| **[Remote Server](remote-server.md)** | Operating system, installed programs, interfaces, and equipment of the server that ran the tests |

Each result names its **Target Board**, the equipment, the mode (`mock` or `hil`), and the tested commit, and leads back to these pages.

## Results by DB Branch

<br/>

<!-- result-tabs -->

## Get the Results of a Server

<br/>

| | DB Branch | `scp` |
|---|---|---|
| **What** | Report, JSON, SVG captures, and the end of the logs | Everything: whole logs of all runs, CSV, MAT |
| Who moves it | The server pushes it to GitHub | You copy it |
| Use it to | Keep a history, and compare several servers | Analyze one job in detail |

```bash
scp -r dev-server:workspace/result/<job_id> .
```

```mermaid
flowchart LR
    A["Server-JH"] -->|git push| DA[("DB Branch <br/> db_result_00")]
    B["Next server"] -->|git push| DB[("DB Branch <br/> db_result_01")]
    DA --> SITE["Result page <br/> on this site"]
    DB --> SITE
    SITE --> ISSUE["Comment in the <br/> GitHub issue"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A,B entry
    class SITE,ISSUE result
    class DA,DB focus
```

## DB Branches

<br/>

**Each server has its own DB Branch**, and no other server writes there. You set nothing: a new server takes the next free number with its first result.

| DB Branch | Belongs to |
|---|---|
| `db_result_00` | **Server-JH**, also with the results of its former name `server-a` |
| `db_result_01` | The next server that publishes a result |

After 1000 jobs, a server takes another free number and goes on there. The site still shows its older branch.

What a job stores on the branch, in `docs/tests/<server>/`:

| File | Content |
|---|---|
| `<job_id>.md` | **Report**: the result page |
| `<job_id>.json` | **JSON**: the summary of the report, for programs |
| `<job_id>/*.svg` | **Captures**: the pictures of the last run |
| `<job_id>/*.log` | **Log**: the related logs of the last run and of the first failed run, the last 300 lines of each. Only with `publish_details = true` |
| `settings/` | The [settings files](remote-server.md#saved-settings) and own pipelines of the server, without private values |
| `server.json` | What the server says about itself, see [Remote Server](remote-server.md) |

!!! info "Log and JSON on a result page"
    A **log** is what a step has written, such as the output of pytest or the text of the USB-UART. It shows why a run has failed. The **JSON** has the same numbers as the page, in a form that a program can read. Both are closed boxes at the end of each result page: click one to open it.

| Reason for a branch of its own | Otherwise |
|---|---|
| **Only source commits on `main`** | One more commit for each job |
| `git push` works as usual | `git pull` before almost every push |
| The working folder stays small | It grows with every result |

!!! warning "Keep these branches"
    Do not merge, edit, or delete them. They hold the results, and comments in issues link to them.

## Setup

<br/>

1. Create the token and `[db_branch]`, see [Result Site](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/blob/main/docs/github-setup.md#result-site).

2. Turn it on for a pipeline, or in `pipeline_runner.toml` for all. Jobs for GitHub issues need no setting.

    ```toml
    report = ["db-branch"]
    ```

| Behavior | Detail |
|---|---|
| The site | Is built again after every job, from the latest release and all DB Branches; this needs one or two minutes |
| Comment in an issue | Waits until the page can be opened, and then links to it |
| GitHub cannot be reached | The result of the pipeline stays the same, and the report is in `result/<job_id>` as always |

!!! danger "The results can be public"
    Published are the [saved settings](remote-server.md#saved-settings) of the server without private values, the names of the pipeline, board, and steps, times, measured values, the tested commit, and all SVG files of the job. Logs, error lines, the summary, and own pipelines are only published with `publish_details = true` in `[db_branch]`; that hides the home directory, account, host name, IP and MAC addresses, and the serial numbers in `/dev/serial/by-id`, but not other internal details.
