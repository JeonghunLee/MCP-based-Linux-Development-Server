# GitHub Token

<br/>

!!! abstract "GitHub Token"
    A **fine-grained personal access token** lets the server work with GitHub while nobody is logged in: it reads the requested tests, answers the issue, and publishes the result.
    Needed only for [tests from GitHub issues](tools/repeat-tests.md) and for [Test Results](tests/index.md) on this site.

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

## Do You Need It

<br/>

| You want | Token |
|---|---|
| **Start tests from an issue**, and get the answer as a comment | **Yes** |
| Publish results on a [DB Branch](tests/index.md) and on this site | **Yes** |
| Run tests and pipelines in a terminal or with an AI agent | No |
| Let an AI agent read and write issues | No, it can log in with the browser |

!!! question "Why does a self-hosted runner not need one?"
    GitHub gives its runner a temporary token for each job. This server works without a runner, so it needs its own.

## Create the Token

<br/>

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

## Save the Token

<br/>

Run this **on the Linux server**, not in PowerShell. Paste the token and press Enter. It is not shown while you paste it, and it does not get into the history of the shell.

```bash
file=~/.config/linux-dev-mcp/github-token
install -m 600 /dev/null "$file"
read -rsp "Token: " token && printf '%s\n' "$token" > "$file"; unset token
```

Then check it. Without a waiting request, this prints no error and starts nothing:

```bash
~/.local/bin/linux-dev-mcp-issues
```

!!! danger "Keep the token secret"
    Never write it into `mcp/configs/`, a repository, a chat, or the settings of an agent. The file must be readable only by you, or it is refused.

## Renew the Token

<br/>

Open the token on GitHub and select **Regenerate token**. Then [save](#save-the-token) the new one: it replaces the old one in the file. Nothing has to be restarted.

## Delete the Token

<br/>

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
    Connect the server to the issues of your repository with [Repeat Tests](tools/repeat-tests.md#set-up).
