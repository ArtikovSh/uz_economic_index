#!/usr/bin/env bash
# Which database a GitHub Actions job writes to. Since the pipeline runs on the server
# (deploy/job.py) only history.yml's on_github fallback uses this. Run as a step:
#   env SERVER_HOST, SERVER_SSH_KEY, SUPABASE_DB_URL (secrets) -> bash deploy/db_route.sh
# Before the bot moved to its own server (deploy/cutover.sh) it is Supabase, as before.
# After the move it is the server's PostgreSQL, through an SSH tunnel that lives until the
# job ends (the database itself is not open to the internet). Either way the later steps get
# the address as SUPABASE_DB_URL, the name the scripts already read.
set -euo pipefail

use() { printf 'SUPABASE_DB_URL=%s\n' "$1" >> "$GITHUB_ENV"; }

if [ -z "${SERVER_HOST:-}" ] || [ -z "${SERVER_SSH_KEY:-}" ]; then
  echo "Database: Supabase (no own server configured)"
  use "${SUPABASE_DB_URL:-}"
  exit 0
fi

install -m 700 -d ~/.ssh
printf '%s\n' "$SERVER_SSH_KEY" | tr -d '\r' > ~/.ssh/uzei_server
chmod 600 ~/.ssh/uzei_server
ssh-keyscan -T 30 -t ed25519 "$SERVER_HOST" >> ~/.ssh/known_hosts 2>/dev/null || true
SSH=(ssh -i ~/.ssh/uzei_server -o BatchMode=yes -o ConnectTimeout=30)   # options go before the host

# The answer is the server database's password after the move, or "supabase" before it.
if ! STATE=$("${SSH[@]}" "root@$SERVER_HOST" 'if [ -f /etc/uzei/cutover ]; then cat /etc/uzei/db_password; else echo supabase; fi'); then
  echo "::error::The own server does not answer over SSH, so it is not known which database to write to; nothing was written."
  exit 1
fi
if [ "$STATE" = supabase ]; then
  echo "Database: Supabase (the bot has not moved to the own server yet)"
  use "${SUPABASE_DB_URL:-}"
  exit 0
fi

echo "::add-mask::$STATE"
"${SSH[@]}" -f -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=10 \
  -L 127.0.0.1:15432:127.0.0.1:5432 "root@$SERVER_HOST"
use "postgresql://uzei:$STATE@127.0.0.1:15432/uzei"
echo "Database: the own server's (through an SSH tunnel)"
