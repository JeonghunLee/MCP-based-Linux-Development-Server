# Repeat with GitHub Issues

<br/>

!!! abstract "Repeat with GitHub Issues"
    Label a GitHub issue to run a [test](../pytest_framework.md) or a [pipeline](pipeline.md) many times and find failures that happen only sometimes.
    The [Local LLM](local-llm.md) groups the failures, and an AI agent analyzes only the issues that need it.

```mermaid
flowchart LR
    ISSUE["GitHub issue <br/> test:repeat"] --> RUN["lnxdev-mcp-issues <br/> repeats the test <br/> or the pipeline"]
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

!!! info "Terms"
    | Term | Meaning |
    |---|---|
    | **Issue** | A page on GitHub for one question or task, with comments |
    | **Label** | A small colored mark on an issue. Here, labels are the settings of the test and show its state |
    | **Runner** | `lnxdev-mcp-issues` on your server: it looks for the label `test:repeat` and runs the test |
    | **Test ID** | The name of a test, such as `CT-UART-001` |
    | **Pipeline ID** | The name of a pipeline, such as `Board-ESP32`. In the form, **Only tests** means none |
    | **Failure rate** | How many of the runs failed. The range behind it shows how sure this number is |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **One run proves little** | A test that fails once in 100 runs passes almost always |
    | **You do not need the server** | Ask for a test in the browser, and read the answer there |
    | **Request and result stay together** | Months later, the issue still shows what was tested, and how |

## Labels

<br/>

| Label | Set by | Meaning |
|---|---|---|
| **`test:repeat`** | You | Run the tests at the next start of the runner |
| **`server:Server-JH`** | GitHub, from the form | The [server](../tests/remote-server.md) that runs it. All others leave the issue alone. Without this label, the first server that sees it takes it |
| **`id:CT-UART-001`**, `id:CT-FTDI-*` | GitHub, from the form | The [Test ID](../pytest_framework.md) or group to run |
| `pipeline:hello` | GitHub, from the form | The **Pipeline ID**. Only for a pipeline, which does several steps such as build, flash, and test. Without this label, only the test runs |
| `mode:mock`, `mode:hil` | GitHub, from the form | Without or with real hardware. `mode:hil` also needs `hil = true` in `[issues]` |
| `repeat:10` | GitHub, from the form | Number of runs, up to `most_repeats` in `[issues]`; without it, `repeat` |
| `interval:5` | GitHub, from the form | Pause between two runs in seconds, up to 60; without it, as fast as possible |
| `local-llm` | You | Let the local LLM group the failures |
| `test:running` | Runner | The runs have started |
| `test:passed` | Runner | Every run passed |
| `needs-agent` | Runner | At least one run failed, or the runs were interrupted |

To repeat the tests, add `test:repeat` again.

!!! example "Screen: a request and its answer"
    [Issue 8](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues/8), from the top to the bottom. It is from before single tests had no pipeline any more, so it still shows the pipeline `ct`.

    ![GitHub issue with the choices of the form, the labels on the right, the history of the labels, and the comment with the test result](../imgs/issue_test_result.png)

    | On the screen | Meaning |
    |---|---|
    | **Text at the top** | What you chose in the form: test, mode, and number of runs |
    | **Labels** on the right | The same choices as labels, and the result: `test:passed` |
    | `github-actions added` | GitHub has made the labels from the form |
    | **`test:repeat`** | A maintainer has started the test. The runner removes this label at once |
    | `test:running` | The server is working on it |
    | **`Test Result: 10 of 10 runs passed`** | The answer of the server, with a link to the page on this site |
    | `0% to 27.8%` | With 10 runs, the real failure rate can still be up to 27.8%. More runs make this range smaller |

## Choose the Server

<br/>

With several development servers, each one has its own boards and instruments. Choose the **Server** in the form, and GitHub adds the label `server:<name>`.

```mermaid
flowchart LR
    ISSUE["GitHub issue <br/> server:Server-JH"] --> A["Server-JH <br/> its own name"]
    ISSUE -.-> B["Next server <br/> another name"]
    A --> RUN["Runs the test <br/> and answers"]
    B -.-> SKIP["Leaves it alone"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    class ISSUE entry
    class RUN,SKIP result
    class A,B focus
```

| Label of the issue | Which server runs it |
|---|---|
| **`server:Server-JH`** | Only Server-JH. If it is off, the issue waits for it |
| None (**Any server** in the form) | The first one that looks. Use it only for `mock`, because not every server has the board |

!!! question "Why is this important"
    | Reason | Example |
    |---|---|
    | **Only one server has the board** | `mode:hil` for an ESP32 fails on a server without it |
    | **You can compare servers** | Make two issues with the same test and different servers |
    | You need no login on any of them | One page on GitHub reaches all servers |

To add a server, give it a name with `server` in `[db_branch]` of its `server.toml`, and add this name to the list **Server** in `.github/ISSUE_TEMPLATE/test_request.yml`. A server without a name takes only issues without this label.

## Find a Request

<br/>

The title of a request is short: only the Test ID, or the name of the pipeline, such as `[TEST-REQUEST] CT-UART-001`. The labels have the pipeline, the mode, the number of runs, and the result. So the search of GitHub finds each request:

| Find | Search |
|---|---|
| **All test requests** | [`is:issue label:test-request`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Atest-request) |
| One Test ID | [`is:issue in:title "CT-UART-001"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-UART-001%22) |
| One pipeline | [`is:issue label:test-request label:"pipeline:hello"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Atest-request+label%3A%22pipeline%3Ahello%22) |
| One group of tests | [`is:issue in:title "CT-FTDI"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-FTDI%22) |
| One server | [`is:issue label:"server:Server-JH"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3A%22server%3AServer-JH%22) |
| Real boards only | [`is:issue label:test-request label:"mode:hil"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Atest-request+label%3A%22mode%3Ahil%22) |
| **Failed, needs an analysis** | [`is:issue label:needs-agent`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3Aneeds-agent) |
| One Test ID that failed | [`is:issue in:title "CT-UART-001" label:needs-agent`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+in%3Atitle+%22CT-UART-001%22+label%3Aneeds-agent) |
| Passed | [`is:issue label:"test:passed"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3A%22test%3Apassed%22) |
| Running now | [`is:issue label:"test:running"`](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues?q=is%3Aissue+label%3A%22test%3Arunning%22) |

## Setup

<br/>

Do it once, step by step, in [Setup GitHub](../github-setup.md).

!!! info "Blog, in Korean: Repeat with cron, and GitHub Actions"
    | Post | Topic |
    |---|---|
    | [cron 과 anacron](https://ahyuo79.blogspot.com/2018/11/cron-anacron.html) | `cron` and `anacron` |
    | [Github Action 기본사용법](https://ahyuo79.blogspot.com/2023/11/github-action.html) | GitHub Actions: basics |

    All posts: [Linux-cron](https://ahyuo79.blogspot.com/search/label/Linux-cron) · [DevOps-CI/CD](https://ahyuo79.blogspot.com/search/label/DevOps-CI%2FCD)

## What Happens

<br/>

| Behavior | Detail |
|---|---|
| Result | A comment with one row for each test: what it checks, its result, and a link to its values. Below are the failure rate with its likely range (95 % confidence), the board, and the pictures. A pipeline also lists its steps |
| Times | How long the request waited for the server, and how long the runs and the report took |
| **Links** | The Test IDs link to the page of this job on this site, and the first line to the index of all [Test Results](../tests/index.md). Each result page leads back to this index. It needs `[db_branch]` in `server.toml` |
| Full report | `result/reports`, with the failures and the summary, if `result_dir` is set; the logs of each run are in `result/<job_id>` |
| Device in use | A board of a pipeline: the issue keeps its label and waits for the next start. An instrument of a test: the runner waits up to 10 minutes; if it is still in use, the label is `test:repeat` again |

!!! danger "Labels start programs on your server"
    Tests in `mock` mode, and pipelines listed in `pipelines`, run without further approval, so list a real board only if that is acceptable.
    Never add `test:repeat` to an issue template: then anyone could start the tests.

!!! tip "Ask for a test"
    The form **Test Request** lists the supported pipelines and Test IDs. It starts nothing: a maintainer reads it and adds the label `test:repeat`. GitHub writes the Test ID into the title and the other choices into the labels. These labels start nothing. After a new pipeline or test, run `python scripts/list_tests.py`, which updates the form. The form shows all pipelines of the repository, but a server runs only those in `pipelines` of its `[issues]`; for another one it answers `Not started`.

!!! info "Issue text is never read"
    Anyone can write an issue, but labels need triage access to the repository. The runner uses only the labels.

!!! warning "Details can be internal"
    By default, comments contain only counts. `publish_details = true` also posts error lines and the summary. It hides the home directory, account name, IP and MAC addresses, but not other internal details.

!!! success "Next"
    Look into a failure with [Crash Analysis](crash-analysis.md) or [Serial and GDB](serial-and-gdb.md).
