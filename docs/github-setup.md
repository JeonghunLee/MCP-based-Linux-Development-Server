# Set Up GitHub

<br/>

!!! abstract "Set Up GitHub"
    **Optional.** Start tests from a **GitHub issue**, get the answer as a comment, and publish the results on this site.
    Do it once, after [Install and Connect](mcp-server.md). Tests in a terminal or with an AI agent need nothing of this page.

```mermaid
flowchart LR
    CRON["cron <br/> every 10 minutes"] --> RUN["linux-dev-mcp-issues"]
    TOKEN["GITHUB TOKEN <br/> file on the server"] --> RUN
    RUN -->|Issues| ISSUE["Labels and <br/> comment"]
    RUN -->|Contents| DB[("DB Branch <br/> results")]
    DB --> SITE["Result page"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef mcp fill:#7048e833,stroke:#7048e8,stroke-width:2px
    class CRON entry
    class TOKEN focus
    class RUN mcp
    class ISSUE,DB,SITE result
```

## What You Need

<br/>

| You want | Steps |
|---|---|
| **Start tests from an issue** | [Token](#token), [Labels](#labels), [Server](#server), [Start by Itself](#start-by-itself) |
| Also publish the results on a site | And [Result Site](#result-site) |
| Let an AI agent read and write issues | Only [install and connect the GitHub MCP](tools/github-mcp.md#set-up); it can log in with the browser |
| Let the local LLM commit and push | Only the [SSH key from the server to GitHub](mcp-server.md#ssh-keys) |

!!! question "Why does a self-hosted runner not need a token?"
    GitHub gives its runner a temporary token for each job. This server works without a runner, so it needs its own.

## Token

<br/>

A fine-grained personal access token lets the server work with GitHub while nobody is logged in.

### Create the Token

On GitHub, open your picture, then **Settings**, **Developer settings**, **Personal access tokens**, **Fine-grained tokens**, and **Generate new token**.

| Field | Value |
|---|---|
| Token name | For example `linux-dev-server-a` |
| Expiration | A date. After it, issues start no more tests until you [renew the token](#renew-the-token) |
| **Repository access** | **Only select repositories**, and only this one |
| Permission **Issues** | **Read and write** |
| Permission **Contents** | **Read and write**, only for results on a DB Branch |
| Other permissions | None. **Pull requests** only if you allow them in the [GitHub MCP](tools/github-mcp.md#set-up) |

Copy the token at once: GitHub shows it only this one time.

### Save the Token

Run this **on the Linux server**, not in PowerShell. Paste the token and press Enter. It is not shown while you paste it, and it does not get into the history of the shell.

```bash
file=~/.config/linux-dev-mcp/github-token
install -m 600 /dev/null "$file"
read -rsp "Token: " token && printf '%s\n' "$token" > "$file"; unset token
```

!!! danger "Keep the token secret"
    Never write it into `mcp/configs/`, a repository, a chat, or the settings of an agent. The file must be readable only by you, or it is refused.

## Labels

<br/>

Create these on the **Labels** page of the repository. The labels `id:`, `mode:`, and `repeat:` are created by GitHub from the form **Test Request**.

| Label | Needed for |
|---|---|
| **`test:repeat`** | Starts the tests; only a maintainer adds it |
| `test:running`, `test:passed`, `needs-agent` | The server shows the state |
| `test-request` | All requests from the form |
| `local-llm` | The local LLM groups the failures |
| `pipeline:<name>` | One for each [pipeline](tools/pipeline.md) that issues may start |

The meaning of each one is in [Repeat with GitHub Issues](tools/repeat-tests.md#labels).

!!! danger "Labels start programs on your server"
    Everybody with triage access can add them. Never add `test:repeat` to an issue template: then anyone could start the tests.

## Server

<br/>

On the server, install the official GitHub MCP, which reads and answers the issues:

```bash
~/.local/bin/linux-dev-github-mcp install
```

Then add the repository to `~/workspace/mcp/configs/server.toml`:

```toml
[issues]
repository = "owner/name"
pipelines = ["hello"]     # tests with mock need no entry here
repeat = 10               # without a label such as repeat:50
```

| Setting | Meaning |
|---|---|
| **`pipelines`** | Pipelines that issues may start without further approval |
| `most_repeats` | The highest number of runs in a label |
| `hil = true` | Issues may also use **real hardware**. Leave it off if that is not acceptable |

## Start by Itself

<br/>

1. Run it once by hand. Without a waiting request, this prints no error and starts nothing.

    ```bash
    ~/.local/bin/linux-dev-mcp-issues
    ```

2. Start it every 10 minutes: run `crontab -e` and add this line.

    ```text
    */10 * * * * $HOME/.local/bin/linux-dev-mcp-issues >> $HOME/workspace/mcp/main_mcp/issues.log 2>&1
    ```

## Result Site

<br/>

Only if the results should be on a MkDocs site like this one. The repository needs the workflow `github_pages.yaml`.

1. On GitHub, open **Settings**, **Pages**, and select **GitHub Actions** as the source.
2. Add a `v*` tag for the first release: the site is built from the latest one.
3. Add the server to `server.toml`. Give every server another name, but no real host name if the repository is public.

    ```toml
    [db_branch]
    repository = "owner/name"
    server = "server-a"
    site = "https://owner.github.io/name"
    ```

The server creates the [DB Branch](tests/index.md#db-branches) for the results by itself.

!!! danger "The results can be public"
    See [what is published](tests/index.md#set-up) before you turn it on.

## Check It

<br/>

1. Open a [new issue](https://github.com/JeonghunLee/MCP-based-Linux-Development-Server/issues/new/choose) with the form **Test Request**, and choose **Only tests**, `CT-UART-001`, and `mock`.
2. Look at the issue: GitHub has written the title and the labels `id:CT-UART-001`, `mode:mock`, and `repeat:…`.
3. Add the label **`test:repeat`**.
4. Wait up to 10 minutes. The label changes to `test:running`, then to `test:passed`, and a comment shows the result.

| Problem | Look at |
|---|---|
| Nothing happens after 10 minutes | `~/workspace/mcp/main_mcp/issues.log` on the server, and whether `crontab -l` shows the line |
| GitHub refuses the token | Its expiration date, the selected repository, and the two permissions |
| The title and the labels stay unchanged | The workflow **Title and labels of a test request** in **Actions** |
| The comment has no link | `[db_branch]` with `site`, and the last run of the Pages workflow |

## Renew or Delete the Token

<br/>

### Renew the Token

Open the token on GitHub and select **Regenerate token**. Then [save](#save-the-token) the new one: it replaces the old one in the file. Nothing has to be restarted.

### Delete the Token

You can delete it at any time. Issues, comments, results, and result pages stay.

| After that | State |
|---|---|
| Tests from issues, comments, new results on the site | **Stopped** |
| Tests and pipelines in a terminal or with an AI agent | Work as before |

1. On GitHub, open the token and select **Delete**.
2. On the server, delete the file:

    ```bash
    rm ~/.config/linux-dev-mcp/github-token
    ```

3. Run `crontab -e` and delete the line with `linux-dev-mcp-issues`. Otherwise it writes an error into its log every 10 minutes.

!!! warning "If someone else may have seen it"
    Delete the token on GitHub **first**. Deleting only the file does not make it invalid.

!!! success "Next"
    Start and find requests with [Repeat with GitHub Issues](tools/repeat-tests.md), or check the [Workspace](workspace.md#check-after-the-installation).
