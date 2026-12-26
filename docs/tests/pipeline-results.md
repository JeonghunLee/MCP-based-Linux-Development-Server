# Pipeline Results

<br/>

!!! abstract "Pipeline Results"
    Results of the **pipelines**: at least two steps in order, such as build, flash, and test.
    Go Back to the [Test Results](index.md) · [Pytest Results](pytest-results.md) · [What Is a Pipeline](../tools/pipeline.md)

    | Section | What it shows |
    |---|---|
    | **[GitHub Issue](#github-issue)** | Started by a request on GitHub |
    | **[Local Pipeline Result](#local-pipeline-result)** | Started by a person or an AI agent, directly on the server |
    | **[Continuous Pipelines](#continuous-pipelines)** | The state today: one row for each pipeline, and how often it has run |
    | **[Recent Pipelines](#recent-pipelines)** | The latest 30 jobs |

## GitHub Issue

<br/>

!!! abstract "GitHub Issue"
    The same pipelines, but asked for with a [GitHub Issue](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues), from anywhere and without a login on the server. The server runs it and answers in the issue. See [Repeat with GitHub Issues](../tools/repeat-tests.md).

Select the **number** to open the issue with the request and the answer, the **Pipeline ID** to see the result, or a **Test ID** to see this test in it.

<!-- issue-table -->

## Local Pipeline Result

<br/>

!!! abstract "Local Pipeline Result"
    Pipelines that were started on the server itself, without an issue. They are here when they were started with `--publish`:

    ```bash
    lnxdev-pipeline run Sim-ESP32 --publish
    ```

!!! info "Stored in a DB Branch"
    A **DB Branch** is a Git branch that stores only test results, like a database. The server pushes each result there, and this site reads it. Nobody edits it. See [DB Branches](index.md#db-branches).

<!-- db-list -->

!!! info "Servers that ran them"
    Each result belongs to the server that ran it, with its own boards, instruments, and programs. Select a server to see all of them.

<!-- server-list -->

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Pipeline ID** | The name of a pipeline: several steps that run one after another by themselves |
    | **Test ID** | The [tests](pytest-results.md) inside the pipeline: one, many, or none. `-` means that its steps test the board directly |
    | **Step** | One of them, such as `build.build` or `deploy.flash` |
    | **CI, CD, CT** | Build the software, put it on the board, and test it |
    | **Target Board** | The board that was tested |
    | **Mode** | `hil` (hardware in the loop) uses the real board, `mock` only imitates it |
    | **Latest** | The newest result, and a link to it |
    | **Execution Count** | How often it has run, in all results together |
    | **Failed runs** | How many of the runs of one job failed. One is enough for the result `failed` |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **The first failed step shows where the cause is** | In the source, in the connection to the board, or in the firmware. After it, there is nothing useful to test any more |
    | **One failed run counts** | 1 of 10 is a real problem that happens only sometimes |
    | **A high Execution Count makes a result trustworthy** | Passing once can be luck; passing 100 times is not |

### Continuous Pipelines

One row for each pipeline and mode, with its state today.

<!-- continuous-table -->

### Recent Pipelines

The latest 30 jobs, the newest first.

<!-- recent-table -->
