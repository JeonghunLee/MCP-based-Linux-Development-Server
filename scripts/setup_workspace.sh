#!/usr/bin/env bash
# Runs on the Linux server, started by scripts/install_server.py. It creates ~/workspace, installs the server into
# ~/.local, and starts the Main MCP. Safe to run again: it then updates the server and keeps every existing file.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
workspace="$HOME/workspace"
service=true
commit=unknown
while (($#)); do
    case "$1" in
        --no-service) service=false ;;
        --commit) commit="${2:?}"; shift ;;
        -*) echo "Usage: $0 [--no-service] [--commit ID] [workspace]" >&2; exit 2 ;;
        *) workspace="$1" ;;
    esac
    shift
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
mkdir -p "$workspace"/mcp/{configs,pipeline_runner,tools,pytest,main_mcp,sub_mcp/{build,profiling,boards,equipment}} \
    "$workspace"/result/{reports,reviews,captures,drafts}

echo "2. Installation"
installed="$HOME/.local/share/lnxdev-mcp"
bin="$HOME/.local/bin"
old="$HOME/.local/share/linux-dev-mcp"  # the old name; connected agents may still run from there
[[ -x "$installed/bin/python" ]] || python3 -m venv "$installed"
if [[ -d "$old/files" && ! -e "$installed/files" ]]; then  # what tells whether a file was changed on the server
    cp -r "$old/files" "$installed/files"
    echo "   $old is not used any more. Delete it when all agents have connected again."
fi
"$installed/bin/python" -m pip install --quiet --disable-pip-version-check "$root[pytest]"
"$installed/bin/python" -m pip install --quiet --disable-pip-version-check --no-deps --force-reinstall "$root"
mkdir -p "$bin"
for command in lnxdev-agent_mcp lnxdev-main_mcp lnxdev-config lnxdev-pipeline lnxdev-board-test lnxdev-mcp-pr lnxdev-mcp-issues lnxdev-github-mcp \
    lnxdev-thermal lnxdev-report lnxdev-pytest; do
    ln -sfn "$installed/bin/$command" "$bin/$command"
    old="linux-dev-${command#lnxdev-}"  # the old name, for a while
    case "$old" in linux-dev-agent_mcp) old=linux-dev-mcp ;; linux-dev-main_mcp) old=linux-dev-main ;; esac
    ln -sfn "$installed/bin/$command" "$bin/$old"
done
echo "$commit" > "$installed/commit"
echo "   $commit in $installed"

echo "3. Files"
config="$HOME/.config/lnxdev-mcp/devices.toml"
old="$HOME/.config/linux-dev-mcp"  # the old name; the settings and the GitHub token move, and a link stays for a while
if [[ -d "$old" && ! -L "$old" && ! -e "$HOME/.config/lnxdev-mcp" ]]; then
    mv "$old" "$HOME/.config/lnxdev-mcp"
    ln -s lnxdev-mcp "$old"
    echo "   $old is now $HOME/.config/lnxdev-mcp"
fi
if [[ -e "$config" ]]; then
    echo "   $config is kept."
else
    [[ ! -L "$config" ]] || fail "$config is a link to a file that does not exist."
    target="$workspace/mcp/configs/devices.toml"
    if [[ ! -e "$target" ]]; then
        (umask 077; cp "$root/mcp/configs/devices.toml" "$target")
        [[ -e "$workspace/mcp/configs/server.toml" ]] || (umask 077; sed "s|^workspace = .*|workspace = \"$workspace\"|" \
            "$root/mcp/configs/server.toml" > "$workspace/mcp/configs/server.toml")
    fi
    mkdir -p "$(dirname "$config")"
    ln -s "$target" "$config"
    echo "   Describe your boards in $target"
    mkdir -p "$workspace/project-main"
fi
for file in "$root"/mcp/configs/pytest.test_equipments.*.toml; do
    target="$workspace/mcp/configs/${file##*/}"
    [[ -e "$target" ]] || { (umask 077; cp "$file" "$target"); echo "   Describe your instruments in $target"; }
done
# The files of mcp/ in the repository, without the source. A copy of each one is kept in $installed/files, which tells
# later whether somebody has changed the file on the server. Such a file is never replaced.
while IFS= read -r -d '' file; do
    name="${file#"$root"/mcp/}"
    [[ "$name" != configs/*.toml ]] || continue  # copied above
    target="$workspace/mcp/$name"
    before="$installed/files/$name"
    mkdir -p "$(dirname "$target")" "$(dirname "$before")"
    if [[ ! -e "$target" ]]; then
        cp "$file" "$target"
        echo "   mcp/$name is new."
    elif cmp -s "$file" "$target"; then
        :
    elif [[ "$name" == configs/supported_list.txt ]] || cmp -s "$before" "$target"; then  # nobody has changed it
        cp "$file" "$target"
        echo "   mcp/$name is updated."
    else
        echo "   mcp/$name is kept, because it was changed on the server. It differs from the repository."
        continue
    fi
    cp "$file" "$before"
done < <(find "$root"/mcp/{configs,pipeline_runner,tools,pytest} -type f -not -path '*/__pycache__/*' \
    \( -not -path '*/pipeline_runner/*.py' -o -path '*/pipeline_runner/*/*.py' \) -print0 | sort -z)
# The pipeline "hello" builds an example until there is a project.
if [[ -d "$workspace/project-main" && -z "$(ls -A "$workspace/project-main")" ]]; then
    cp "$root"/examples/firmware/{Makefile,hello.s} "$workspace/project-main/"
    echo "   project-main has the example firmware. Replace it with your project."
fi
"$bin/lnxdev-pipeline" list >/dev/null || fail "correct $config first."

echo "4. Main MCP"
if ! $service; then
    echo "   Start it with: $bin/lnxdev-main_mcp serve"
elif ! systemctl --user show-environment >/dev/null 2>&1; then
    echo "   systemd is not available for this account, so start it yourself and keep it running:"
    echo "   $bin/lnxdev-main_mcp serve"
else
    units="$HOME/.config/systemd/user"
    mkdir -p "$units"
    sed "s|@INSTALLED@|$installed|" "$root/scripts/lnxdev-main_mcp.service" > "$units/lnxdev-main_mcp.service"
    if [[ -f "$units/linux-dev-main.service" && ! -L "$units/linux-dev-main.service" ]]; then  # the old name of the service
        systemctl --user disable --quiet --now linux-dev-main
        rm "$units/linux-dev-main.service"
    fi
    systemctl --user daemon-reload
    systemctl --user enable --quiet lnxdev-main_mcp
    systemctl --user restart lnxdev-main_mcp
    [[ "$(loginctl show-user "$(id -un)" -P Linger 2>/dev/null)" == yes ]] || loginctl enable-linger 2>/dev/null \
        || echo "   It stops when you log out. To keep it running: sudo loginctl enable-linger $USER"
    "$bin/lnxdev-main_mcp" status | sed 's/^/   /'
fi

cat <<MSG

Ready. Connect the agents, replacing dev-server with your SSH host:

  claude mcp add lnxdev -- ssh -T dev-server $bin/lnxdev-agent_mcp
  codex mcp add lnxdev -- ssh -T dev-server $bin/lnxdev-agent_mcp
MSG
