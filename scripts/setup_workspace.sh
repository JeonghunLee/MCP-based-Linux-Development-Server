#!/usr/bin/env bash
# Create ~/workspace, install the server into it, and start the Main MCP. Safe to run again: it then updates
# the installation to the commit that is checked out here, and never changes an existing devices.toml.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
workspace="$HOME/workspace"
service=true
for argument in "$@"; do
    case "$argument" in
        --no-service) service=false ;;
        -*) echo "Usage: $0 [--no-service] [workspace]" >&2; exit 2 ;;
        *) workspace="$argument" ;;
    esac
done

fail() {
    echo "Error: $1" >&2
    exit 1
}

[[ "$(uname -s)" == Linux ]] || fail "run this script on the Linux development server."
[[ "$workspace" == /* ]] || fail "the workspace must be an absolute path."
[[ "$workspace" != *[[:space:]\"\\%]* ]] || fail "the path of the workspace must not contain spaces, quotes, \\, or %."
python3 -c 'import sys, ensurepip; sys.exit(sys.version_info < (3, 11))' 2>/dev/null \
    || fail "Python 3.11 or later with venv is required. On Ubuntu: sudo apt install python3 python3-venv"

echo "1. Folders in $workspace"
mkdir -p "$workspace"/{project-main,setup-automation,run} \
    "$workspace"/envs/{tools,configs,pipelines,scripts} \
    "$workspace"/test_envs/{test_interfaces,test_equipment} \
    "$workspace"/result/{reports,reviews,captures,drafts}

echo "2. Installation"
installed="$workspace/installed"
commit="$(git -C "$root" rev-parse HEAD)"
[[ -z "$(git -C "$root" status --porcelain)" ]] || echo "   Changes that are not committed are not installed."
if [[ ! -e "$installed" ]]; then
    git -C "$root" worktree prune
    git -C "$root" worktree add --quiet --detach "$installed" "$commit"
else
    [[ "$(git -C "$installed" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" \
        == "$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)" ]] \
        || fail "$installed exists but does not belong to this repository."
    [[ -z "$(git -C "$installed" status --porcelain)" ]] || fail "$installed has changes. Nobody should work there."
    git -C "$installed" checkout --quiet --detach "$commit"
fi
[[ -x "$installed/.venv/bin/python" ]] || python3 -m venv "$installed/.venv"
"$installed/.venv/bin/python" -m pip install --quiet --disable-pip-version-check -e "$installed"
echo "   $(git -C "$installed" log -1 --format='%h %s')"

echo "3. Configuration"
config="$HOME/.config/linux-dev-mcp/devices.toml"
if [[ -e "$config" ]]; then
    echo "   $config is kept."
else
    [[ ! -L "$config" ]] || fail "$config is a link to a file that does not exist."
    target="$workspace/envs/configs/devices.toml"
    if [[ ! -e "$target" ]]; then
        sed -e "s|^lock_dir = .*|lock_dir = \"$workspace/run\"|" \
            -e "s|^# result_dir = .*|result_dir = \"$workspace/result\"|" \
            -e "s|^# pipelines_dir = .*|pipelines_dir = \"$workspace/envs/pipelines\"|" \
            -e "s|~/workspace/setup-automation/linux-dev-mcp|$root|" \
            "$installed/configs/devices.example.toml" > "$target"
        chmod 600 "$target"
    fi
    mkdir -p "$(dirname "$config")"
    ln -s "$target" "$config"
    echo "   Describe your boards in $target"
fi
"$installed/.venv/bin/linux-dev-pipeline" list >/dev/null || fail "correct $config first."

echo "4. Main MCP"
if ! $service; then
    echo "   Start it with: $installed/.venv/bin/linux-dev-main serve"
elif ! systemctl --user show-environment >/dev/null 2>&1; then
    echo "   systemd is not available for this account, so start it yourself and keep it running:"
    echo "   $installed/.venv/bin/linux-dev-main serve"
else
    units="$HOME/.config/systemd/user"
    mkdir -p "$units"
    sed "s|@INSTALLED@|$installed|" "$installed/configs/linux-dev-main.service" > "$units/linux-dev-main.service"
    systemctl --user daemon-reload
    systemctl --user enable --quiet linux-dev-main
    systemctl --user restart linux-dev-main
    [[ "$(loginctl show-user "$(id -un)" -P Linger 2>/dev/null)" == yes ]] || loginctl enable-linger 2>/dev/null \
        || echo "   It stops when you log out. To keep it running: sudo loginctl enable-linger $USER"
    "$installed/.venv/bin/linux-dev-main" status | sed 's/^/   /'
fi

cat <<MSG

Ready. Connect the agents, replacing dev-server with your SSH host:

  claude mcp add linux-dev -- ssh -T dev-server $installed/.venv/bin/linux-dev-mcp
  codex mcp add linux-dev -- ssh -T dev-server $installed/.venv/bin/linux-dev-mcp
MSG
