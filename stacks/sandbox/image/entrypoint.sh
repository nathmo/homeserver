#!/usr/bin/env bash
set -euo pipefail
: "${OPEN_TERMINAL_API_KEY:?SANDBOX_API_KEY is empty: bin/gen-secrets}"
# Its SSH identity lives in the one folder that survives a reset.
K=~/.ssh/id_ed25519
[[ -w ~/.ssh ]] || { echo "~/.ssh is not writable by uid 1000: sudo bin/prepare-dirs" >&2; exit 1; }
chmod 700 ~/.ssh
[[ -f $K ]] || ssh-keygen -q -t ed25519 -N '' -C llm@sandbox -f $K
echo "sandbox: SSH public key (add it to ~/.ssh/authorized_keys where it may log in):"
cat $K.pub
exec /opt/open-terminal/bin/open-terminal run --host 0.0.0.0 --port 8000 --cwd /home/agent
