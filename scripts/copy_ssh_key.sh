#!/usr/bin/env bash
# Let this computer log in to the Linux development server without a password. Safe to run again.
# Only the public key is copied; the private key stays here.
set -euo pipefail

host="${1:-}"
key="$HOME/.ssh/id_ed25519"

if [[ -z "$host" || "$host" == -* ]]; then
    echo "Usage: bash scripts/copy_ssh_key.sh HOST   # a host from ~/.ssh/config, or user@server" >&2
    exit 1
fi

[[ -f "$key" ]] || ssh-keygen -t ed25519 -f "$key"

echo "Copying the public key to $host. Enter the password of the server if asked."
ssh-copy-id -i "$key.pub" "$host"

if ssh -i "$key" -o BatchMode=yes "$host" true; then
    echo "Done: $host accepts the key."
else
    echo "Error: $host still needs a password. If the key has a passphrase, run ssh-add first." >&2
    exit 1
fi
