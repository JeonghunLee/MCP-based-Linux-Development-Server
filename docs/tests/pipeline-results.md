# Pipeline Results

<br/>

!!! abstract "Pipeline Results"
    Results of the **pipelines**: at least two steps in order, such as build, flash, and test. Select a pipeline to see its Target Board and the result of each step.
    Go Back to the [Test Results](index.md) · [Pytest Results](pytest-results.md) · [What Is a Pipeline](../tools/pipeline.md)

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Pipeline** | Several steps that run one after another by themselves |
    | **Step** | One of them, such as `build.build` or `deploy.flash` |
    | **CI, CD, CT** | Build the software, put it on the board, and test it |
    | **Target Board** | The board that was tested |
    | **Mode** | `hil` (hardware in the loop) uses the real board, `mock` only imitates it. `-` means that the pipeline has no choice |
    | **Failed runs** | How many of the runs failed. One is enough for the result `failed` |
    | **Server** | The [server](remote-server.md) that ran the pipeline |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **The first failed step shows where the cause is** | In the source, in the connection to the board, or in the firmware. After it, there is nothing useful to test any more |
    | **One failed run counts** | 1 of 10 is a real problem that happens only sometimes |

## Results

<br/>

<!-- result-tabs -->

!!! tip "Publish the results of a pipeline"
    Set `report = ["db-branch"]` in its TOML file, or in `pipeline_runner.toml` for all pipelines. Pipelines started from a GitHub issue need no setting.

## GitHub Remote

<br/>

!!! abstract "GitHub Remote"
    Pipelines that somebody asked for with a [GitHub Issue](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues), from anywhere and without a login on the server. The server reads the issue, runs it, and answers there. See [Repeat with GitHub Issues](../tools/repeat-tests.md).

<!-- issue-table -->

!!! note "Issue"
    Select the **number** to see the request and the answer of the server, and the **Pipeline** to see the measurements of each step. These results are also in **All Results** above.

## Read a Result

<br/>

| On the page of a result | Meaning |
|---|---|
| **Runs** | `1 of 10 runs failed`, and in brackets the range in which the real failure rate probably is. More runs make it smaller |
| **Target Board**, **Equipment** | What was tested, and through which device |
| **Failed steps** | Where to look first |
| **Steps of the Last Run** | Each step in its order, with its result, seconds, and values |
| **Execution ID** | The folder on the server with all logs: `result/<Execution ID>` |
