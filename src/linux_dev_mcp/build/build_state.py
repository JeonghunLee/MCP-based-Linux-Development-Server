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


class SameBuild:
    """Decides for each run of a job whether testing again is enough."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._built: str | None = None

    def check(self, last_passed: bool) -> bool:
        """Call before each run. After a failure the board may be in a bad state, so it is built and flashed again."""
        source = source_state(self._directory)
        same = source is not None and source == self._built and last_passed
        self._built = source
        return same
