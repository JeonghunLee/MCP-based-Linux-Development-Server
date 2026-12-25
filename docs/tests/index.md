# Test Results

<br/>

!!! abstract "Test Results"
    The results of the development servers, each on a **DB Branch**: a Git branch that stores only test results, like a database.
    [Pipeline reports](../tools/pipeline.md#reports) · [Repeat tests with GitHub issues](../tools/repeat-tests.md)

## Result Pages

<br/>

| Page | Shows |
|---|---|
| **[Pytest Results](pytest-results.md)** | Tests of the boards and instruments, by Test ID |
| **[Pipeline Results](pipeline-results.md)** | Several steps in order, such as build, flash, and test, by pipeline |

## Results by DB Branch

<br/>

<!-- result-tabs -->

!!! note "Only on the website"
    The results are not on `main`, so `mkdocs serve` shows none.

## Get the Results of a Server

<br/>

| | DB Branch | `scp` |
|---|---|---|
| **What** | Report and SVG captures | Everything: logs, CSV, MAT |
| Who moves it | The server pushes it to GitHub | You copy it |
| Use it to | Keep a history, and compare several servers | Analyze one job in detail |

```bash
scp -r dev-server:workspace/result/<job_id> .
```

```mermaid
flowchart LR
    A["Server A"] -->|git push| DB[("DB Branch <br/> db_result_00")]
    B["Server B"] -->|git push| DB
    DB --> SITE["Result page <br/> on this site"]
    SITE --> ISSUE["Comment in the <br/> GitHub issue"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class A,B entry
    class SITE,ISSUE result
    class DB focus
```

## DB Branches

<br/>

| DB Branch | State |
|---|---|
| **The highest number** | Active: new results go here |
| Lower numbers | Archived: the site still shows them |

After 1000 jobs, the next number starts by itself. Every server has its own folder, `docs/tests/<server>/`, so servers never change the same report.

| Reason for a branch of its own | Otherwise |
|---|---|
| **Only source commits on `main`** | One more commit for each job |
| `git push` works as usual | `git pull` before almost every push |
| The working folder stays small | It grows with every result |

!!! warning "Keep these branches"
    Do not merge, edit, or delete them. They hold the results, and comments in issues link to them.

## Set Up

<br/>

1. Create a fine-grained token on GitHub for this repository, with **Contents: Read and write**, and save it as described in [GitHub Token](../agent-setup.md#github-token). It is the same token as for the issues.

2. Add the repository to `~/workspace/mcp/configs/server.toml`. Give every server another name.

    ```toml
    [db_branch]
    repository = "owner/name"
    server = "server-a"
    site = "https://owner.github.io/name"
    ```

3. Turn it on for a pipeline, or in `pipeline_runner.toml` for all. Jobs for GitHub issues need no setting.

    ```toml
    report = ["db-branch"]
    ```

| Behavior | Detail |
|---|---|
| The site | Is built again after every job, from the latest release and all DB Branches; this needs one or two minutes |
| Comment in an issue | Waits until the page can be opened, and then links to it |
| GitHub cannot be reached | The result of the pipeline stays the same, and the report is in `result/<job_id>` as always |

!!! danger "The results can be public"
    Published are the names of the pipeline, board, and steps, times, measured values, the tested commit, and all SVG files of the job. Error lines and the summary are only published with `publish_details = true`; that hides the home directory, account, host name, and IP addresses, but not other internal details.
