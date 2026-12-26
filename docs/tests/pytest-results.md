# Pytest Results

<br/>

!!! abstract "Pytest Results"
    Tests of the **Target Board** and its instruments: one test or a group, once or repeatedly. Select a Test ID to see its Target Board, measurements, and pictures.
    Go Back to the [Test Results](index.md) · [Pipeline Results](pipeline-results.md)

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Test ID** | The name of a test, such as `CT-JTAG-001`. With `*`, it is a group of tests |
    | **Target Board** | The board that was tested |
    | **Mode** | `hil` (hardware in the loop) uses the real board, `mock` only imitates it |
    | **Failed runs** | How many of the runs failed. One is enough for the result `failed` |
    | **Server** | The [server](remote-server.md) that ran the test |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **`passed` with `mock` says nothing about the board** | It only proves that the test itself works |
    | **One failed run counts** | 1 of 10 is a real problem that happens only sometimes |

## Results

<br/>

<!-- result-tabs -->

## GitHub Remote

<br/>

!!! abstract "GitHub Remote"
    Tests that somebody asked for with a [GitHub Issue](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues), from anywhere and without a login on the server. The server reads the issue, runs it, and answers there. See [Repeat with GitHub Issues](../tools/repeat-tests.md).

<!-- issue-table -->

!!! note "Issue"
    Select the **number** to see the request and the answer of the server, and the **Test ID** to see the measurements and pictures. These results are also in **All Results** above.

## Read a Result

<br/>

!!! example "Screen 1: the list"
    ![List with the latest result of each Test ID, and below it all results](imgs/pytest_results.png)

    | On the screen | Meaning |
    |---|---|
    | **Latest Result of Each Test ID** | The state today: one row for each test |
    | **All Results** | The history, the newest first |
    | **Test ID** | Select it to open the result |

!!! example "Screen 2: one result"
    ![Result page of CT-JTAG-001: 1 of 10 runs failed, with the board, the equipment, and the server](imgs/test_result.png)

    | On the screen | Meaning |
    |---|---|
    | **Runs** | `1 of 10 runs failed`, and in brackets the range in which the real failure rate probably is. More runs make it smaller |
    | **Target Board**, **Equipment** | What was tested, and through which device |
    | **Execution ID** | The folder on the server with all logs: `result/<Execution ID>` |
    | **Failed steps** | Where to look first |
    | **Measurement**, below | The values of the test: of the last run, the lowest, and the highest |
