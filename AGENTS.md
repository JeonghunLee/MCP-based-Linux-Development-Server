# AGENTS.md

Shared instructions for all AI agents (Codex, Claude Code, Local LLM Agent).
Claude Code loads this file through `@AGENTS.md` in `CLAUDE.md`. Keep shared rules in this file only.

## Project

This project exposes the build, debug, test, and hardware control features of a Linux development server to AI agents over MCP.
See `README.md` for the architecture and the MCP tool list.

- The project is in the design stage. There is no MCP server code yet, and the tools listed in the README are proposed.
- The runtime environment is Ubuntu / Linux. Files may be edited on Windows but must work on Linux.
- The project uses Python 3.11 or later. Build commands are undecided; add them here once they are chosen.

## Python Environment

Always work in the `.venv` virtual environment. Never install packages into the system Python.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest
```

- Add direct dependencies to `requirements.txt` with a version range. Do not paste `pip freeze` output into it.
- Create a separate `.venv` in each Git worktree.

## Working Rules

- Change only what was requested.
- Use the Linux CLI directly for file management, Git, builds, and unit tests. Use MCP tools for hardware, test equipment, shared resources, and external services.
- When adding or changing an MCP tool, update the tool list in the README as well.
- Never report a build or test as passing unless it was run. State clearly what was not verified.

## Hardware Safety

- Get user approval before any operation that changes device state, such as `flash_firmware`, `reset_target`, or power control.
- Acquire shared devices with `lock_device` before use, and release them with `unlock_device` even on failure.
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

When several agents work at the same time, give each one its own worktree and branch.

```bash
git fetch origin
git worktree add ../mcp-build-tool -b feat/build-tool origin/main
git worktree remove ../mcp-build-tool   # clean up after merge
```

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
