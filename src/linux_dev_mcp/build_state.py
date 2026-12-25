"""Find out whether the source of a pipeline has changed since the last run."""

import hashlib
import subprocess
from pathlib import Path


def source_state(directory: Path) -> str | None:
    """Return a checksum of the commit, the uncommitted changes, and new files, or None if it is not known.

    Files that Git ignores, such as build results, do not count.
    """

    def git(*arguments: str) -> bytes:
        return subprocess.run(
            ["git", "-C", str(directory), *arguments], stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=60
        ).stdout

    try:
        top = Path(git("rev-parse", "--show-toplevel").decode().rstrip("\n"))
        state = hashlib.sha256(git("rev-parse", "HEAD"))
        state.update(git("diff", "HEAD", "--binary", "--no-ext-diff", "--submodule=diff"))
        for name in git("-C", str(top), "ls-files", "--others", "--exclude-standard", "-z").split(b"\0")[:-1]:
            info = (top / name.decode(errors="surrogateescape")).lstat()
            state.update(name + f" {info.st_size} {info.st_mtime_ns}\n".encode())
    except (OSError, subprocess.SubprocessError):
        return None
    return state.hexdigest()
