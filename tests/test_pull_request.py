"""Pull requests written by a fake Ollama and opened by a fake GitHub CLI."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

FAKE_GH = """#!{python}
import json, sys
open("{log}", "w").write(json.dumps([sys.argv[1:], sys.stdin.read()]))
print("https://github.com/owner/name/pull/1")
"""


@pytest.fixture
def repository(tmp_path):
    class Handler(BaseHTTPRequestHandler):
        titles = "Here it is:\n`feat: add a and b`"

        def do_POST(self):
            prompt = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["messages"][-1]["content"]
            assert "Robot" not in prompt
            assert "feat: add a" in prompt and "+line of b" in prompt
            answer = self.titles if "Write the title" in prompt else "# Overview\n- Adds a and b for @someone"
            data = json.dumps({"message": {"content": answer}, "done_reason": "stop"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config = tmp_path / "devices.toml"
    config.write_text(f'lock_dir = "{tmp_path}"\n[local_llm]\nurl = "http://127.0.0.1:{server.server_port}"\nmodel = "small"\n')
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir()
    gh.write_text(FAKE_GH.format(python=sys.executable, log=tmp_path / "gh.json"))
    gh.chmod(0o755)
    work = tmp_path / "work"
    environment = {**os.environ, "LINUX_DEV_MCP_CONFIG": str(config), "PATH": f"{gh.parent}:{os.environ['PATH']}"}
    for role in ("AUTHOR", "COMMITTER"):
        environment |= {f"GIT_{role}_NAME": "Test", f"GIT_{role}_EMAIL": "test@example.com"}

    def git(*arguments):
        subprocess.run(["git", "-C", work, *arguments], check=True, env=environment, capture_output=True)

    def commit(name):
        (work / name).write_text(f"line of {name}\n")
        git("add", name)
        git("commit", "-m", f"feat: add {name}", "-m", "Co-Authored-By: Robot <r@example.com>")

    subprocess.run(["git", "init", "-q", "--bare", tmp_path / "origin"], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", work], check=True)
    git("remote", "add", "origin", str(tmp_path / "origin"))
    commit("start")
    git("push", "origin", "main")

    def run(*arguments):
        command = [sys.executable, "-m", "linux_dev_mcp.sub_mcp.local_llm.pull_request", *arguments]
        return subprocess.run(command, cwd=work, env=environment, capture_output=True, text=True, timeout=30)

    yield git, commit, run, Handler
    server.shutdown()
    server.server_close()


def test_draft_review_and_create(repository, tmp_path):
    git, commit, run, handler = repository
    assert "Switch to the branch" in run().stderr
    git("switch", "-c", "feat/ab")
    assert "no commits" in run().stderr
    commit("a")
    commit("b")

    draft = tmp_path / "pr.md"
    result = run("--issue", "5", "--output", str(draft))
    assert result.returncode == 0, result.stderr
    title, _, body = result.stdout.partition("\n\n")
    assert title == "feat: add a and b"
    assert "\n- Adds a and b for @\u200bsomeone\n" in body and "# Overview" not in body
    assert "Closes #5" in body and "Not stated." in body and "small (local LLM)" in body
    assert not (tmp_path / "gh.json").exists()  # nothing is published without --create

    assert "Push feat/ab first" in run("--create", "--from-file", str(draft)).stderr
    git("push", "origin", "feat/ab")
    draft.write_text(draft.read_text().replace("Not stated.", "pytest passed."))
    result = run("--create", "--from-file", str(draft))
    assert result.stdout.strip() == "https://github.com/owner/name/pull/1", result.stderr
    arguments, body = json.loads((tmp_path / "gh.json").read_text())
    assert arguments[:3] == ["pr", "create", "--draft"]
    assert arguments[arguments.index("--title") + 1] == title and arguments[arguments.index("--base") + 1] == "main"
    assert body.startswith("## Summary") and "pytest passed." in body


def test_bad_title_falls_back_to_the_last_commit(repository):
    git, commit, run, handler = repository
    handler.titles = "This pull request adds two files."
    git("switch", "-c", "feat/ab")
    commit("a")
    commit("b")
    assert run().stdout.startswith("feat: add b\n")
