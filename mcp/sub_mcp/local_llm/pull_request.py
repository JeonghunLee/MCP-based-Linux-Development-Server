"""Let the local LLM write the pull request of the current branch.

Prints a draft for the lead agent to review. With --create, opens it as a draft pull request.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

from main_mcp.config import LocalLlmConfig, load_local_llm_config
from main_mcp.process_name import show_command
from sub_mcp.local_llm.local_llm import run_task
from sub_mcp.local_llm.work_queue import Ticket, ticket

TITLE = re.compile(r"(?:feat|fix|docs|refactor|test|chore): \S.{0,90}")
TITLE_TASK = (
    "Write the title of this pull request. Reply with one line in the form <type>: <summary>, at most 70 characters. "
    "<type> is one of feat, fix, docs, refactor, test, chore. Name the most important change."
)
SUMMARY_TASK = (
    "Summarize this pull request for a reviewer in 2 to 6 Markdown bullet points, in English. Say what changed and why. "
    "Do not mention tests that were run, and do not add a heading."
)


def git(*arguments: str, directory: Path | None = None) -> str:
    result = subprocess.run(
        ["git", *arguments], cwd=directory, stdin=subprocess.DEVNULL, capture_output=True, text=True
    )
    if result.returncode:
        raise ToolError(f"git {arguments[0]} failed: {result.stderr.strip()[-500:]}")
    return result.stdout.strip()


def describe_changes(base: str, limit: int) -> str:
    """Return the commits, the changed files, and as much of the diff as fits."""
    commits = git("log", "--reverse", "--format=- %s%n%w(0,2,2)%b", f"{base}..HEAD")
    if not commits:
        raise ToolError(f"The branch has no commits that are not in {base}.")
    commits = re.sub(r"^\s*[\w-]+-by: .*\n?", "", commits, flags=re.MULTILINE | re.IGNORECASE)  # not a change
    text = f"Commits:\n{commits}\n\nChanged files:\n{git('diff', '--stat=100', f'{base}...HEAD')}\n"
    text = text[:limit]
    diff = git("diff", "--unified=1", f"{base}...HEAD")
    room = limit - len(text)
    if room > 200 and diff:
        text += f"\nDiff{' (start only)' if len(diff) > room else ''}:\n{diff[:room]}"
    return text


def ask(job: Ticket, config: LocalLlmConfig, task: str, changes: str) -> str:
    result = run_task(job, config, config.model, task, [("changes", changes)])
    return result.answers[0].answer if len(result.answers) == 1 and not result.answers[0].cut_off else ""


def write_title(job: Ticket, config: LocalLlmConfig, base: str, changes: str) -> str:
    subjects = git("log", "--reverse", "--format=%s", f"{base}..HEAD").splitlines()
    if len(subjects) == 1:
        return subjects[0]
    lines = [line.strip(" `*\"'") for line in ask(job, config, TITLE_TASK, changes).splitlines()]
    # A small model may not keep to the format.
    return next((line for line in lines if TITLE.fullmatch(line)), subjects[-1])


def write_body(
    job: Ticket, config: LocalLlmConfig, changes: str, issue: int | None, verification: str
) -> str:
    summary = ask(job, config, SUMMARY_TASK, changes)
    if not summary:
        raise ToolError(f"{config.model} did not write a complete summary.")
    # Keep the headings of the template, and do not notify anyone by accident.
    summary = re.sub(r"^#+\s*", "", summary, flags=re.MULTILINE).replace("@", "@\u200b")
    return f"""## Summary

{summary}

Related issue: {f"Closes #{issue}" if issue else "none"}

## Verification

{verification or "Not stated. The reviewer of this draft must fill this in."}

## Checklist

- [ ] No keys, tokens, or internal server addresses are included
- [ ] README is updated if any MCP tool changed
- [ ] Target devices and risks are described if hardware is affected

Summary written by {config.model} (local LLM).
"""


def create(title: str, body: str, base: str) -> str:
    branch = git("branch", "--show-current")
    remote, _, base_branch = base.rpartition("/")
    if git("ls-remote", "--heads", remote or "origin", branch).split("\t")[0] != git("rev-parse", "HEAD"):
        raise ToolError(f"Push {branch} first: git push -u {remote or 'origin'} {branch}")
    command = ["gh", "pr", "create", "--draft", "--title", title, "--base", base_branch, "--head", branch]
    try:
        result = subprocess.run([*command, "--body-file", "-"], input=body, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise ToolError("The GitHub CLI (gh) is not installed. See https://cli.github.com") from None
    except subprocess.TimeoutExpired:
        raise ToolError("gh did not finish in time.") from None
    if result.returncode:
        raise ToolError(f"gh pr create failed: {result.stderr.strip()[-500:]}")
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(prog="lnxdev-mcp-pr", description="Write a pull request with the local LLM.")
    parser.add_argument("--base", default="origin/main", help="branch to merge into (default: %(default)s)")
    parser.add_argument("--issue", type=int, help="number of the issue that the pull request closes")
    parser.add_argument("--verification", default="", help="commands that were run, and their results")
    parser.add_argument("--output", type=Path, help="write the draft to this file, to edit it")
    parser.add_argument("--create", action="store_true", help="open it on GitHub as a draft pull request")
    parser.add_argument("--from-file", type=Path, help="with --create: use this reviewed draft, first line is the title")
    options = parser.parse_args()
    show_command()
    try:
        if git("branch", "--show-current") in ("", "main"):
            raise ToolError("Switch to the branch of the pull request first.")
        if options.from_file:
            title, _, body = options.from_file.read_text(encoding="utf-8").partition("\n")
        else:
            config = load_local_llm_config()
            changes = describe_changes(options.base, config.context_tokens * 3 // 4)
            what = f"Write the pull request of {git('branch', '--show-current')}"
            with ticket(config, "lnxdev-mcp-pr", what) as job:
                title = write_title(job, config, options.base, changes)
                body = write_body(job, config, changes, options.issue, options.verification)
                job.add("Pull request", f"{title}\n\n{body}")
        if options.output:
            options.output.write_text(f"{title}\n\n{body.lstrip()}", encoding="utf-8")
        print(create(title.strip(), body.lstrip(), options.base) if options.create else f"{title}\n\n{body}")
    except (ToolError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
