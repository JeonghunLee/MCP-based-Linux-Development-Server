#!/usr/bin/env bash
# Install the project into .venv on the Linux development server. Safe to run again.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

fail() {
    echo "Error: $1" >&2
    exit 1
}

[[ "$(uname -s)" == Linux ]] || fail "run this script on Linux."
command -v python3 >/dev/null || fail "python3 is not installed. On Ubuntu: sudo apt install python3 python3-venv"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
    || fail "Python 3.11 or later is required, found $(python3 --version)."

if [[ ! -x .venv/bin/python ]]; then
    [[ ! -e .venv ]] || fail ".venv exists but is not a Linux virtual environment. Remove it and run again."
    python3 -c 'import ensurepip' 2>/dev/null \
        || fail "the venv module is not available. On Ubuntu: sudo apt install python3-venv"
    python3 -m venv .venv
fi

.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
.venv/bin/python -m pytest

cat <<MSG

Setup complete. Register the server on the machine where the agent runs,
replacing dev-server with your SSH host:

  claude mcp add linux-dev -- ssh -T dev-server $root/.venv/bin/linux-dev-mcp
  codex mcp add linux-dev -- ssh -T dev-server $root/.venv/bin/linux-dev-mcp
MSG
