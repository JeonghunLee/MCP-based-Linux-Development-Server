#!/usr/bin/env bash
# Let the Linux development server push to GitHub with its own SSH key. Safe to run again.
# The key is a deploy key: it works only for this repository. All worktrees share the settings.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

repository="$(git remote get-url origin | sed -nE 's#^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)([^/]+/[^/]+)$#\2#p')"
repository="${repository%.git}"
[[ -n "$repository" ]] || { echo "Error: origin is not a GitHub repository." >&2; exit 1; }

for setting in user.name user.email; do
    if ! git config "$setting" >/dev/null; then
        [[ "$setting" != user.email ]] || echo "Commits show this address in public. GitHub offers a private one: https://github.com/settings/emails"
        read -rp "Git $setting: " value
        [[ -n "$value" ]] || { echo "Error: $setting is empty." >&2; exit 1; }
        git config "$setting" "$value"
    fi
done

key="$HOME/.ssh/github_${repository//\//_}"
if [[ ! -f "$key" ]]; then
    mkdir -p -m 700 "$HOME/.ssh"
    # No passphrase: the local LLM pushes in the background and cannot enter one.
    ssh-keygen -q -t ed25519 -N "" -C "deploy key" -f "$key"
fi

url="git@github.com:$repository.git"
ssh_command="ssh -i '$key' -o IdentitiesOnly=yes"
can_push() {  # changes nothing on GitHub
    git -c core.sshCommand="$ssh_command" push --quiet --dry-run "$url" HEAD:refs/heads/ssh-key-check
}

if ! can_push 2>/dev/null; then
    cat <<MSG

Add this public key to GitHub, and turn on "Allow write access":
  https://github.com/$repository/settings/keys/new

$(cat "$key.pub")

MSG
    read -rp "Press Enter when it is added. "
    can_push || { echo "Error: GitHub does not accept the key for pushing." >&2; exit 1; }
fi

git config core.sshCommand "$ssh_command"
git remote set-url origin "$url"
echo "Done: this server can push to $repository."
