# Repeat Tests

<br/>

!!! abstract "Repeat Tests"
    Label a GitHub issue to run a [Pipeline](pipeline.md) many times and find failures that happen only sometimes.
    The [Local LLM](local-llm.md) groups the failures, and an AI agent analyzes only the issues that need it.

```mermaid
flowchart LR
    ISSUE["GitHub issue <br/> test:repeat"] --> RUN["linux-dev-mcp-issues <br/> repeats the pipeline"]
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
| `pipeline:ct` | You | Which pipeline to run; exactly one. `ct` only tests, `hello` also builds and flashes |
| `id:CT-UART-001`, `id:CT-FTDI-*` | GitHub, from the form | Run only this [Test ID](../tests/supported-tests.md) or group; without it, all tests of the pipeline |
| `mode:mock`, `mode:hil` | GitHub, from the form | Without or with real hardware. `mode:hil` also needs `hil = true` in `[issues]` |
| `repeat:10` | GitHub, from the form | Number of runs, up to `most_repeats` in `[issues]`; without it, `repeat` |
| `local-llm` | You | Let the local LLM group the failures |
| `test:running` | Runner | The runs have started |
| `test:passed` | Runner | Every run passed |
| `needs-agent` | Runner | At least one run failed, or the runs were interrupted |

To repeat the tests, add `test:repeat` again.

## Find a Request

<br/>

The title of a request has the pipeline, the Test ID, and the mode, and the labels have the result. So the search of GitHub finds each request:

| Find | Search |
|---|---|
| **All test requests** | [`is:issue label:test-request`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Atest-request) |
| One Test ID | [`is:issue in:title "CT-UART-001"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-UART-001%22) |
| One pipeline | [`is:issue in:title "hello" label:test-request`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22hello%22+label%3Atest-request) |
| One group of tests | [`is:issue in:title "CT-FTDI"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-FTDI%22) |
| Real boards only | [`is:issue in:title "hil" label:test-request`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22hil%22+label%3Atest-request) |
| **Failed, needs an analysis** | [`is:issue label:needs-agent`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Aneeds-agent) |
| One Test ID that failed | [`is:issue in:title "CT-UART-001" label:needs-agent`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-UART-001%22+label%3Aneeds-agent) |
| Passed | [`is:issue label:"test:passed"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3A%22test%3Apassed%22) |
| Running now | [`is:issue label:"test:running"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3A%22test%3Arunning%22) |

## Set Up

<br/>

1. Install the [GitHub MCP](#github-mcp) on the Linux development server, and save a token for it. The runner starts from `cron`, so nobody can log in for it.

2. Create the labels of the table above on the **Labels** page of the repository, with one `pipeline:<name>` for each pipeline.

3. Add the repository to `~/workspace/mcp/configs/server.toml`.

    ```toml
    [issues]
    repository = "owner/name"
    pipelines = ["ct"]
    repeat = 10
    ```

4. Run it once, then start it every 10 minutes with `crontab -e`.

    ```text
    */10 * * * * $HOME/.local/bin/linux-dev-mcp-issues >> $HOME/workspace/mcp/main_mcp/issues.log 2>&1
    ```

| Behavior | Detail |
|---|---|
| Result | A comment with the failure rate, its likely range (95 % confidence), the board, the times, and the counts of each step |
| **MkDocs Result** | The first item of the comment: a link to the page of this job in the [Test Results](../tests/index.md). It needs `[db_branch]` in `server.toml` |
| Full report | `result/reports`, with the failures and the summary, if `result_dir` is set; the logs of each run are in `result/<job_id>` |
| Device in use | The issue keeps its label and waits for the next start |

!!! danger "Labels start programs on your server"
    Pipelines listed in `pipelines` run without further approval, so list a real board only if that is acceptable.
    Never add `test:repeat` to an issue template: then anyone could start the tests.

!!! tip "Ask for a test"
    The form **Test Request** lists the supported pipelines and Test IDs. It starts nothing: a maintainer reads it and adds the labels. GitHub writes the choices into the title, for example `[TEST-REQUEST] ct / CT-UART-001 / mock / 10 runs`, and into the labels. These labels start nothing. After a new pipeline or test, run `python scripts/list_tests.py`, which updates the form.

!!! info "Issue text is never read"
    Anyone can write an issue, but labels need triage access to the repository. The runner uses only the labels.

!!! warning "Details can be internal"
    By default, comments contain only counts. `publish_details = true` also posts error lines and the summary. It hides the home directory, account name, and IP addresses, but not other internal details.

## GitHub MCP

<br/>

Issues are read and written with the [official GitHub MCP](https://github.com/github/github-mcp-server), by the runner and by the agents. It uses no board, so it is not a Sub MCP and does not go through the Main MCP.

```mermaid
flowchart LR
    AG["AI Agent"] --> LD["linux-dev-mcp <br/> boards, pipelines"]
    AG --> GH["GITHUB MCP <br/> official <br/> issues"]
    RUN["linux-dev-mcp-issues <br/> repeats pipelines"] --> GH
    GH --> WEB["GitHub issues"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class AG,RUN entry
    class GH focus
    class LD mcp
    class WEB result
```

| Step | Command |
|---|---|
| **1. Install it** into `mcp/tools/` | `~/.local/bin/linux-dev-github-mcp install` |
| 2. Create a token | On GitHub: **Settings**, **Developer settings**, **Fine-grained tokens**; only this repository, **Issues: Read and write**; for the [Test Results](../tests/index.md) also **Contents: Read and write** |
| 3. Save it | `install -m 600 /dev/null ~/.config/linux-dev-mcp/github-token`, then paste it with an editor |
| 4. Connect an agent | Like `linux-dev`, with the command `~/.local/bin/linux-dev-github-mcp` |

Without a token, an agent can still use it: GitHub then asks you to log in with the browser, again after each start.

**Pull requests are off.** Turn them on in `server.toml` only if you want them; the token then also needs **Pull requests: Read and write**:

```toml
[github]
toolsets = ["issues", "pull_requests"]
```

!!! danger "Keep the token out of files that are shared"
    Never write it into `mcp/configs/`, a repository, or the settings of an agent. The file must be readable only by you, or it is refused.

!!! success "Next"
    Look into a failure with [Crash Analysis](crash-analysis.md) or [Serial and GDB](serial-and-gdb.md).
