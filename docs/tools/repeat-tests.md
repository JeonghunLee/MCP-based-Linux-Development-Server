# Repeat Tests

<br/>

!!! abstract "Repeat Tests"
    Label a GitHub issue to run a [test](../tests/supported-tests.md) or a [Pipeline](pipeline.md) many times and find failures that happen only sometimes.
    The [Local LLM](local-llm.md) groups the failures, and an AI agent analyzes only the issues that need it.

```mermaid
flowchart LR
    ISSUE["GitHub issue <br/> test:repeat"] --> RUN["linux-dev-mcp-issues <br/> repeats the test <br/> or the pipeline"]
    RUN --> OK{"All passed?"}
    OK -->|yes| PASS["test:passed"]
    OK -->|no| LLM["Local LLM <br/> groups failures"]
    LLM --> AGENT["needs-agent <br/> AI agent analyzes"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class ISSUE entry
    class PASS,LLM,AGENT result
    class RUN focus
```

## Labels

<br/>

| Label | Set by | Meaning |
|---|---|---|
| **`test:repeat`** | You | Run the tests at the next start of the runner |
| **`id:CT-UART-001`**, `id:CT-FTDI-*` | GitHub, from the form | The [Test ID](../tests/supported-tests.md) or group to run |
| `pipeline:hello` | GitHub, from the form | Only for a pipeline, which does several steps such as build, flash, and test. Without this label, only the test runs |
| `mode:mock`, `mode:hil` | GitHub, from the form | Without or with real hardware. `mode:hil` also needs `hil = true` in `[issues]` |
| `repeat:10` | GitHub, from the form | Number of runs, up to `most_repeats` in `[issues]`; without it, `repeat` |
| `local-llm` | You | Let the local LLM group the failures |
| `test:running` | Runner | The runs have started |
| `test:passed` | Runner | Every run passed |
| `needs-agent` | Runner | At least one run failed, or the runs were interrupted |

To repeat the tests, add `test:repeat` again.

## Find a Request

<br/>

The title of a request is short: only the Test ID, or the name of the pipeline, such as `[TEST-REQUEST] CT-UART-001`. The labels have the pipeline, the mode, the number of runs, and the result. So the search of GitHub finds each request:

| Find | Search |
|---|---|
| **All test requests** | [`is:issue label:test-request`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Atest-request) |
| One Test ID | [`is:issue in:title "CT-UART-001"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-UART-001%22) |
| One pipeline | [`is:issue label:test-request label:"pipeline:hello"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Atest-request+label%3A%22pipeline%3Ahello%22) |
| One group of tests | [`is:issue in:title "CT-FTDI"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-FTDI%22) |
| Real boards only | [`is:issue label:test-request label:"mode:hil"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Atest-request+label%3A%22mode%3Ahil%22) |
| **Failed, needs an analysis** | [`is:issue label:needs-agent`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Aneeds-agent) |
| One Test ID that failed | [`is:issue in:title "CT-UART-001" label:needs-agent`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-UART-001%22+label%3Aneeds-agent) |
| Passed | [`is:issue label:"test:passed"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3A%22test%3Apassed%22) |
| Running now | [`is:issue label:"test:running"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3A%22test%3Arunning%22) |

## Set Up

<br/>

1. Install the [GitHub MCP](github-mcp.md) on the Linux development server, and save a [GitHub token](../agent-setup.md#github-token). The runner starts from `cron`, so nobody can log in for it.

2. Create the labels of the table above on the **Labels** page of the repository, with one `pipeline:<name>` for each pipeline.

3. Add the repository to `~/workspace/mcp/configs/server.toml`.

    ```toml
    [issues]
    repository = "owner/name"
    pipelines = ["hello"]   # tests with mock need no entry here
    repeat = 10
    ```

4. Run it once, then start it every 10 minutes with `crontab -e`.

    ```text
    */10 * * * * $HOME/.local/bin/linux-dev-mcp-issues >> $HOME/workspace/mcp/main_mcp/issues.log 2>&1
    ```

| Behavior | Detail |
|---|---|
| Result | A comment with one row for each test: what it checks, its result, and a link to its values. Below are the failure rate with its likely range (95 % confidence), the board, and the pictures. A pipeline also lists its steps |
| Times | How long the request waited for the server, and how long the runs and the report took |
| **Links** | The Test IDs link to the page of this job on this site, and the first line to the index of all [Test Results](../tests/index.md). Each result page leads back to this index. It needs `[db_branch]` in `server.toml` |
| Full report | `result/reports`, with the failures and the summary, if `result_dir` is set; the logs of each run are in `result/<job_id>` |
| Device in use | The issue keeps its label and waits for the next start |

!!! danger "Labels start programs on your server"
    Tests in `mock` mode, and pipelines listed in `pipelines`, run without further approval, so list a real board only if that is acceptable.
    Never add `test:repeat` to an issue template: then anyone could start the tests.

!!! tip "Ask for a test"
    The form **Test Request** lists the supported pipelines and Test IDs. It starts nothing: a maintainer reads it and adds the label `test:repeat`. GitHub writes the Test ID into the title and the other choices into the labels. These labels start nothing. After a new pipeline or test, run `python scripts/list_tests.py`, which updates the form.

!!! info "Issue text is never read"
    Anyone can write an issue, but labels need triage access to the repository. The runner uses only the labels.

!!! warning "Details can be internal"
    By default, comments contain only counts. `publish_details = true` also posts error lines and the summary. It hides the home directory, account name, and IP addresses, but not other internal details.

!!! success "Next"
    Look into a failure with [Crash Analysis](crash-analysis.md) or [Serial and GDB](serial-and-gdb.md).
