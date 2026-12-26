# Pytest Results

<br/>

!!! abstract "Pytest Results"
    Tests of the **Target Board** and its instruments: one test or a group, once or repeatedly.
    Go Back to the [Test Results](index.md) · [Pipeline Results](pipeline-results.md)

    | Section | What it shows |
    |---|---|
    | **[GitHub Issue](#github-issue)** | Started by a request on GitHub |
    | **[Local Test Result](#local-test-result)** | Started by a person or an AI agent, directly on the server |
    | **[Continuous Tests](#continuous-tests)** | The state today: one row for each test, and how often it has run |
    | **[Recent Tests](#recent-tests)** | The latest 30 jobs |

## GitHub Issue

<br/>

!!! abstract "GitHub Issue"
    The same tests, but asked for with a [GitHub Issue](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues), from anywhere and without a login on the server. The server runs it and answers in the issue. See [Repeat with GitHub Issues](../tools/repeat-tests.md).

Select the **number** to open the issue with the request and the answer, the **Test ID** to see the result, or the **Pipeline ID** to see the whole pipeline.

<!-- issue-table -->

## Local Test Result

<br/>

!!! abstract "Local Test Result"
    Tests that were started on the server itself, without an issue. They are here when they were started with `--publish`:

    ```bash
    lnxdev-board-test run CT-UART-003 --publish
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
    | **Test ID** | The name of a test, such as `CT-JTAG-001`. With `*`, it is a group of tests |
    | **Pipeline ID** | The [pipeline](pipeline-results.md) that ran the test as one of its steps. `-` means that the test ran alone |
    | **Category** | What a test looks at: `functional`, `communication`, `timing`, or `debug` |
    | **Target Board** | The board that was tested |
    | **Mode** | `hil` (hardware in the loop) uses the real board, `mock` only imitates it |
    | **Latest** | The newest result, and a link to it |
    | **Execution Count** | How often it has run, in all results together |
    | **Failed runs** | How many of the runs of one job failed. One is enough for the result `failed` |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **`passed` with `mock` says nothing about the board** | It only proves that the test itself works |
    | **One failed run counts** | 1 of 10 is a real problem that happens only sometimes |
    | **A high Execution Count makes a result trustworthy** | Passing once can be luck; passing 100 times is not |

### Continuous Tests

One row for each test and mode, with its state today.

<!-- continuous-table -->

### Recent Tests

The latest 30 jobs, the newest first.

<!-- recent-table -->
