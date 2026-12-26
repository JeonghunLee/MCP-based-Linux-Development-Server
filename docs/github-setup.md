# Setup GitHub

<br/>

!!! abstract "Setup GitHub"
    **Optional.** Start tests from a **GitHub issue**, get the answer as a comment, and publish the results on this site.
    Do it once, after [Install and Connect](mcp-server.md). Tests in a terminal or with an AI agent need nothing of this page.

```mermaid
flowchart LR
    CRON["cron <br/> every 10 minutes"] --> RUN["lnxdev-mcp-issues"]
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
| Let an AI agent read and write issues | Only [install and connect the GitHub MCP](tools/github-mcp.md#setup); it can log in with the browser |
| Let the local LLM commit and push | Only the [SSH key from the server to GitHub](mcp-server.md#server-to-github) |

## Why a Token Is Needed

<br/>

The server **changes something on GitHub while you are not there**. GitHub allows that only to somebody it knows, and the token is the identity of the server.

```mermaid
flowchart LR
    CRON["cron at night <br/> nobody is logged in"] --> RUN["lnxdev-mcp-issues"]
    RUN -->|with token| OK["GITHUB <br/> knows the server <br/> and its permissions"]
    RUN -.->|without token| NO["Refused <br/> anonymous, read only"]
    OK --> DO["Label, comment, <br/> result"]

    classDef entry fill:#1c7ed633,stroke:#1c7ed6,stroke-width:2px
    classDef result fill:#2f9e4433,stroke:#2f9e44,stroke-width:2px
    classDef focus fill:#f08c0033,stroke:#f08c00,stroke-width:4px,font-weight:bold
    classDef target fill:#e6498033,stroke:#e64980,stroke-width:2px
    class CRON,RUN entry
    class OK focus
    class DO result
    class NO target
```

The server uses it for these five things, and nothing else:

| When | What it does on GitHub | Permission |
|---|---|---|
| Every 10 minutes | Looks for issues with the label `test:repeat` | Issues: read |
| A test starts and ends | Changes the label to `test:running`, then to `test:passed` or `needs-agent` | **Issues: write** |
| The test has ended | Writes the result as a comment | **Issues: write** |
| The report is ready | Pushes it to the [DB Branch](tests/index.md#db-branches) | **Contents: write** |
| After the push | Asks GitHub to build the result site again | **Contents: write** |

### Why Not Another Login

| Login | Why it is not enough |
|---|---|
| **Your password** | GitHub does not accept passwords for programs |
| Login with the browser | Somebody must click each time. An AI agent can use it while you are there, but `cron` cannot |
| [SSH key](mcp-server.md#server-to-github) | Only for Git: it can push, but not read issues, set labels, or write comments |
| Token of a self-hosted runner | GitHub creates it for each job of a workflow and deletes it afterwards. This server is no runner, so it gets none |
| Login of the GitHub CLI (`gh`) | Usually reaches **all** your repositories. The token reaches only one |

!!! question "Why did AI-driven-CI-CT not need one?"
    Its tests run in GitHub Actions on a self-hosted runner, so GitHub starts them and gives them a temporary token. Here **the server** starts the tests by itself, also when no workflow runs.

### How Safe Is It

| If someone gets the token | |
|---|---|
| **Can** | Change issues, and read and change the files of **this one repository**, until the token expires or you delete it |
| Cannot | Reach other repositories, your account, its password, or the server itself |

So give it only the two permissions and an expiration date. Without `[db_branch]`, leave out **Contents**: then it cannot change files.

## Steps

<br/>

Do them in this order.

### Token

A fine-grained personal access token lets the server work with GitHub while nobody is logged in.

#### Create the Token

On GitHub, open your picture, then **Settings**, **Developer settings**, **Personal access tokens**, **Fine-grained tokens**, and **Generate new token**.

| Field | Value |
|---|---|
| Token name | For example `test-server-a` |
| Expiration | A date. After it, issues start no more tests until you [renew the token](#renew-the-token) |
| **Repository access** | **Only select repositories**, and only this one |
| Permission **Issues** | **Read and write** |
| Permission **Contents** | **Read and write**, only for results on a DB Branch |
| Other permissions | None, except **Metadata**, which GitHub adds. **Pull requests** only if you allow them in the [GitHub MCP](tools/github-mcp.md#setup) |

**Screen 1: before you create the token.** The red marks show the four choices that matter:

![Repository access with only this repository, and the permissions Contents and Issues with Read and write](imgs/github_token_00.png)

| Red mark, from top to bottom | What it does |
|---|---|
| **Only select repositories** | The token cannot reach your other repositories. **All repositories** would open all of them to this server |
| Name of the repository | The one that has the issues and the DB Branch. Check that the list has only this one |
| **Contents: Read and write** | The server pushes test results to its DB Branch. Without `[db_branch]`, remove it with the **x** |
| **Issues: Read and write** | The server reads test requests, changes their labels, and writes the result as a comment |

If a permission is missing in the list, add it with **Add permissions**. **Account** stays at 0.

GitHub adds **Metadata: Read-only** by itself. Select **Generate token**, and copy the token at once: GitHub shows it only this one time.

**Screen 2: after you have created it.** Open the token again under **Fine-grained tokens**, and compare it with this page:

![Page of the token with its expiration date, one repository, and its permissions](imgs/github_token_01.png)

| On the screen | What to check |
|---|---|
| **Expires on** | Note this date. After it, the server cannot read issues any more |
| **Repository access** | Exactly one repository |
| **User permissions** | None: the token cannot change your account |
| **Repository permissions** | Write access only to **code** (this is **Contents**) and **issues** |
| **Edit** | Changes the repository or the permissions; the token stays the same |
| **Regenerate token** | Creates a new token with a new date. The old one ends at once, so [save the new one](#save-the-token) on the server |
| **Delete** | Ends the token at once, for example when somebody else has seen it |

#### Save the Token

Run this **on the Linux server**, not in PowerShell. Paste the token and press Enter. It is not shown while you paste it, and it does not get into the history of the shell.

```bash
file=~/.config/lnxdev-mcp/github-token
install -m 600 /dev/null "$file"
read -rsp "Token: " token && printf '%s\n' "$token" > "$file"; unset token
```

!!! danger "Keep the token secret"
    Never write it into `mcp/configs/`, a repository, a chat, or the settings of an agent. The file must be readable only by you, or it is refused.

### Labels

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

### Server

On the server, install the official GitHub MCP, which reads and answers the issues:

```bash
~/.local/bin/lnxdev-github-mcp install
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

### Start by Itself

1. Run it once by hand. Without a waiting request, this prints no error and starts nothing.

    ```bash
    ~/.local/bin/lnxdev-mcp-issues
    ```

2. Start it every 10 minutes: run `crontab -e` and add this line.

    ```text
    */10 * * * * $HOME/.local/bin/lnxdev-mcp-issues >> $HOME/workspace/mcp/main_mcp/issues.log 2>&1
    ```

### Result Site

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
    See [what is published](tests/index.md#setup) before you turn it on.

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

Open the [page of the token](#create-the-token) on GitHub and select **Regenerate token**. The same page shows when it expires. Then [save](#save-the-token) the new one: it replaces the old one in the file. Nothing has to be restarted.

### Delete the Token

You can delete it at any time. Issues, comments, results, and result pages stay.

| After that | State |
|---|---|
| Tests from issues, comments, new results on the site | **Stopped** |
| Tests and pipelines in a terminal or with an AI agent | Work as before |

1. On GitHub, open the [page of the token](#create-the-token) and select **Delete**.
2. On the server, delete the file:

    ```bash
    rm ~/.config/lnxdev-mcp/github-token
    ```

3. Run `crontab -e` and delete the line with `lnxdev-mcp-issues`. Otherwise it writes an error into its log every 10 minutes.

!!! warning "If someone else may have seen it"
    Delete the token on GitHub **first**. Deleting only the file does not make it invalid.

!!! success "Next"
    Start and find requests with [Repeat with GitHub Issues](tools/repeat-tests.md), or check the [workspace](workspace.md#check-after-the-installation).
