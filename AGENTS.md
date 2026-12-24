# AGENTS.md

Shared instructions for all AI agents (Codex, Claude Code, Local LLM Agent).
Claude Code loads this file through `@AGENTS.md` in `CLAUDE.md`. Keep shared rules in this file only.

## Project

This project exposes the build, debug, test, and hardware control features of a Linux development server to AI agents over MCP.
See `README.md` for the architecture and the MCP tool list.

- The MCP server is in `src/linux_dev_mcp/` and its tests are in `tests/`. The implemented tools are listed in `docs/tools/overview.md`; the others in the README are proposed.
- The server uses the STDIO transport. Never write to stdout in server code, because it carries protocol messages.
- Assume Ubuntu / Linux for development, execution, and testing, even if the current host is Windows. Write commands, scripts, and paths for Linux (bash), and verify them on Linux.
- The project uses Python 3.11 or later. Build commands are undecided; add them here once they are chosen.

## Python Environment

Always work in the `.venv` virtual environment. Never install packages into the system Python.

```bash
bash scripts/setup.sh              # create .venv, install, and run the tests
source .venv/bin/activate
python -m pytest
```

- The virtual board tests need `qemu-system-arm` and `binutils-arm-none-eabi`. They are skipped when these are missing, except in CI.
- Add server dependencies to `pyproject.toml` and development tools to `requirements.txt`, each with a version range. Do not paste `pip freeze` output into it.
- Create a separate `.venv` in each Git worktree.

## Working Rules

- Change only what was requested.
- Use the Linux CLI directly for file management, Git, builds, and unit tests. Use MCP tools for hardware, test equipment, shared resources, and external services.
- When adding or changing an MCP tool, update the tool lists in `README.md` and `docs/tools/overview.md` as well.
- Never report a build or test as passing unless it was run. State clearly what was not verified.

## Documentation

The MkDocs site is configured in `mkdocs.yml`, with pages in `docs/`. `docs/architecture.md` includes the README sections between `--8<--` markers, so edit those in `README.md` and keep the markers.

```bash
python -m mkdocs serve -a 127.0.0.1:8000
python -m mkdocs build --strict
```

- Start every page with `# Title`, `<br/>`, and one `!!! abstract` box. Put `<br/>` after each `##` heading.
- Never number headings; the site numbers them.
- Draw flows with Mermaid. Reuse the `entry`, `result`, and `focus` classes, whose transparent fills stay readable in light and dark mode.
- Use titled admonitions for anything the reader must notice, and prefer tables to lists of commands.
- Add new pages to `nav` in `mkdocs.yml`.

The site is public at <https://jeonghunlee.github.io/MCP-based-Linux-Development-Server/>. It is published by `.github/workflows/github_pages.yaml` only when a `v*` tag is pushed, not on merges to `main`. Create and push tags only when the user asks.

```bash
git tag -a v0.1.0 -m "v0.1.0" origin/main
git push origin v0.1.0
```

## Hardware Safety

- Get user approval before any operation that changes device state, such as `flash_firmware`, `reset_target`, or power control. Virtual QEMU boards do not need approval.
- Lock shared devices (boards, JTAG, UART, test equipment) before use. Only one agent may use a device at a time.
- Agents lock a device with `lock_device` and release it with `unlock_device`, even on failure. The lock also ends at its timeout or when the connection closes, so extend it before a long operation.
- Commands run without the MCP server must use `flock` on the same lock file. Do not use both for the same device at once: the `flock` command would wait for your own lock.

  ```bash
  flock -w 600 /tmp/board-a.lock python -m pytest tests/hil
  ```

- Never force-release a lock held by another user.

## Git

- Do not commit directly to `main`. Work on a branch and merge through a pull request.
- Commit and push only when the user asks.
- Get user approval before a force push, `reset --hard`, or branch deletion.

Name branches `<type>/<short-description>`, for example `feat/build-tool` or `fix/uart-timeout`.

| Type | Purpose |
| :--- | :--- |
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation |
| `refactor` | Restructuring without behavior change |
| `test` | Tests |
| `chore` | Configuration, CI, and other maintenance |

Write commit messages in English as `<type>: <summary>`, for example `feat: add build_project tool`.

### Parallel Development

When several agents work at the same time, give each one its own worktree and branch.

```text
~/workspace/
├── project-main/      # main, kept clean
├── project-codex/     # Codex branch
├── project-claude/    # Claude Code branch
└── project-test/      # detached checkout for integration tests
```

```bash
cd ~/workspace/project-main
git fetch origin
git worktree add ../project-codex  -b feat/codex-task  origin/main
git worktree add ../project-claude -b feat/claude-task origin/main
git worktree add --detach ../project-test origin/main

git worktree remove ../project-codex   # clean up after merge
```

- Work only inside your own worktree. Never edit another agent's worktree.
- Split tasks so that agents do not edit the same files. Worktrees isolate files but do not prevent merge conflicts.
- `git worktree lock` only protects a worktree from being pruned, moved, or removed. It does not stop concurrent work.

## GitHub

- Write issues and pull requests in English, using the templates in `.github/`.
- Keep each PR to a single purpose, and link related issues with `Closes #<number>`.
- Merge only after CI passes. The user performs the merge.

```bash
gh issue list
gh pr create
gh pr checks
```

## Security

- Never commit SSH keys, tokens, passwords, or `.env` files.
- Do not put internal server addresses, account names, or device serial numbers in code, documentation, issues, or PRs.
- Never concatenate external input into shell command strings. Pass it as an argument array.
