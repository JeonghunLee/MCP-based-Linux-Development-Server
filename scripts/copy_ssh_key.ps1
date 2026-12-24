# Let this Windows PC log in to the Linux development server without a password. Safe to run again.
# Only the public key is copied; the private key stays here.
param([Parameter(Mandatory = $true)][string]$Server)

$key = "$env:USERPROFILE\.ssh\id_ed25519"

if ($Server.StartsWith("-")) {
    Write-Host "Error: give a host from .ssh\config, or user@server."
    exit 1
}

if (-not (Test-Path $key)) {
    New-Item -ItemType Directory -Force "$env:USERPROFILE\.ssh" | Out-Null
    ssh-keygen -t ed25519 -f $key
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

Write-Host "Copying the public key to $Server. Enter the password of the server if asked."
# Windows has no ssh-copy-id. PowerShell sends CRLF line ends, which tr removes.
$add = "umask 077; mkdir -p ~/.ssh && cd ~/.ssh && touch authorized_keys && tr -d '\r' > new_key.tmp && " +
    "{ grep -qxFf new_key.tmp authorized_keys || { echo; cat new_key.tmp; } >> authorized_keys; }; rm -f new_key.tmp"
(Get-Content "$key.pub" -Raw).Trim() | ssh $Server $add
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: the key was not copied."
    exit 1
}

ssh -i $key -o BatchMode=yes $Server true
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: $Server still needs a password. If the key has a passphrase, run ssh-add first."
    exit 1
}
Write-Host "Done: $Server accepts the key."
