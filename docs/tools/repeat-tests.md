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
| `pipeline:hello` | You | Which pipeline to run; exactly one |
| `local-llm` | You | Let the local LLM group the failures |
| `test:running` | Runner | The runs have started |
| `test:passed` | Runner | Every run passed |
| `needs-agent` | Runner | At least one run failed, or the runs were interrupted |

To repeat the tests, add `test:repeat` again.

## Set Up

<br/>

1. Install the [GitHub CLI](https://cli.github.com) on the Linux development server and log in.

    ```bash
    gh auth login
    ```

2. Create the labels.

    ```bash
    for label in test:repeat test:running test:passed needs-agent local-llm pipeline:hello; do
        gh label create "$label" --repo owner/name
    done
    ```

3. Add the repository to `~/workspace/mcp/configs/server.toml`.

    ```toml
    [issues]
    repository = "owner/name"
    pipelines = ["hello"]
    repeat = 10
    ```

4. Run it once, then start it every 10 minutes with `crontab -e`.

    ```text
    */10 * * * * $HOME/.local/bin/linux-dev-mcp-issues >> $HOME/workspace/mcp/main_mcp/issues.log 2>&1
    ```

| Behavior | Detail |
|---|---|
| Result | A comment with the failure rate, its likely range (95 % confidence), and the counts of each step |
| Full report | `result/reports`, with the failures and the summary, if `result_dir` is set; the logs of each run are in `result/<job_id>` |
| Device in use | The issue keeps its label and waits for the next start |

!!! danger "Labels start programs on your server"
    Pipelines listed in `pipelines` run without further approval, so list a real board only if that is acceptable.
    Never add `test:repeat` to an issue template: then anyone could start the tests.

!!! tip "Ask for a test"
    The form **Test request** describes which pipeline to run and why. It starts nothing: a maintainer reads it and adds the labels.

!!! info "Issue text is never read"
    Anyone can write an issue, but labels need triage access to the repository. The runner uses only the labels.

!!! warning "Details can be internal"
    By default, comments contain only counts. `publish_details = true` also posts error lines and the summary. It hides the home directory, account name, and IP addresses, but not other internal details.

!!! success "Next"
    Look into a failure with [Crash Analysis](crash-analysis.md) or [Serial and GDB](serial-and-gdb.md).
