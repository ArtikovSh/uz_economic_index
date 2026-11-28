#!/usr/bin/env bash
# Installs or updates the project on its own server (Ubuntu 24.04). Run as root by
# .github/workflows/server.yml from the uploaded release folder:
#   DOMAIN=<host name> REL=<release id> bash /opt/uzei/releases/<REL>/deploy/setup.sh
# Every step is safe to repeat: a second run only updates what changed.
#
# Result: PostgreSQL 17 (local only, no password: the app's system user "uzei" signs in through
# the socket), the app as the systemd service uzei-app (deploy/serve.py on 127.0.0.1:8000),
# Caddy with HTTPS in front of it, a firewall (22, 80, 443), SSH by key only, fail2ban,
# automatic security updates and a nightly database dump in /var/backups/uzei.
# The bot keeps working on Vercel until its webhook is moved here; nothing here talks to Telegram.
set -euo pipefail

DOMAIN=${DOMAIN:?DOMAIN is required}
REL=${REL:?REL is required}
BASE=/opt/uzei
SRC=$BASE/releases/$REL
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a

step() { echo "== $*"; }
note() { echo "::notice::$*"; }

[ -d "$SRC/app" ] || { echo "::error::release $REL is missing in $SRC"; exit 1; }

# ---------------------------------------------------------------- packages ---
step "packages"
apt-get update -q
apt-get install -y -q curl gnupg ca-certificates
if [ ! -f /etc/apt/sources.list.d/pgdg.list ]; then
  install -d /usr/share/postgresql-common/pgdg
  curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc
  echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc]" \
       "https://apt.postgresql.org/pub/repos/apt $(. /etc/os-release && echo "$VERSION_CODENAME")-pgdg main" \
    > /etc/apt/sources.list.d/pgdg.list
fi
if [ ! -f /etc/apt/sources.list.d/caddy-stable.list ]; then
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/gpg.key \
    | gpg --batch --yes --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt \
    > /etc/apt/sources.list.d/caddy-stable.list
fi
apt-get update -q
apt-get install -y -q postgresql-17 caddy python3-venv ufw fail2ban unattended-upgrades openssl

# 2 GB of swap, so a memory peak slows the server down instead of stopping a process
if [ -z "$(swapon --show)" ]; then
  step "swap"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap -q /swapfile && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# ------------------------------------------------------------ SSH, firewall ---
step "ssh and firewall"
cat > /etc/ssh/sshd_config.d/10-uzei.conf <<'EOF'
# deploy/setup.sh: sign-in by key only (the key is in /root/.ssh/authorized_keys)
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
EOF
sshd -t && systemctl try-reload-or-restart ssh
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
systemctl enable --now fail2ban >/dev/null 2>&1 || true

# -------------------------------------------------------------- app user ---
id uzei >/dev/null 2>&1 || useradd --system --home-dir "$BASE" --shell /usr/sbin/nologin uzei
install -d -o root -g root -m 755 "$BASE" "$BASE/releases"

# --------------------------------------------------------------- database ---
step "database"
PGCONF=/etc/postgresql/17/main/conf.d/uzei.conf
cat > "$PGCONF.new" <<'EOF'
# deploy/setup.sh: sized for a 4 GB server that also runs the app
shared_buffers = 1GB
effective_cache_size = 2560MB
work_mem = 16MB
maintenance_work_mem = 256MB
EOF
systemctl enable postgresql >/dev/null 2>&1
if cmp -s "$PGCONF.new" "$PGCONF"; then
  rm "$PGCONF.new"
  systemctl start postgresql
else
  mv "$PGCONF.new" "$PGCONF"
  systemctl restart postgresql
fi
[ "$(sudo -u postgres psql -tAc "select 1 from pg_roles where rolname = 'uzei'")" = 1 ] \
  || sudo -u postgres createuser uzei
[ "$(sudo -u postgres psql -tAc "select 1 from pg_database where datname = 'uzei'")" = 1 ] \
  || sudo -u postgres createdb -O uzei uzei

# ------------------------------------------------------------- app settings ---
step "settings"
install -d -o root -g uzei -m 750 /etc/uzei
[ -f /etc/uzei/secrets.env ] || { echo "::error::/etc/uzei/secrets.env is missing"; exit 1; }
if [ ! -f /etc/uzei/generated.env ]; then      # made once, kept across updates
  umask 077
  printf 'WEBHOOK_SECRET=%s\nCRON_SECRET=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" \
    > /etc/uzei/generated.env
  umask 022
fi
# The pipeline (GitHub Actions) reaches the database through an SSH tunnel to 127.0.0.1:5432,
# where PostgreSQL asks for a password; deploy/db_route.sh reads it over SSH. Not open outside.
[ -f /etc/uzei/db_password ] || (umask 077; openssl rand -hex 24 > /etc/uzei/db_password)
printf "alter role uzei password '%s';\n" "$(cat /etc/uzei/db_password)" | sudo -u postgres psql -X -q
{
  echo "# written by deploy/setup.sh; edit secrets in GitHub, not here"
  cat /etc/uzei/secrets.env /etc/uzei/generated.env
  echo "DATABASE_URL=postgresql:///uzei?host=/var/run/postgresql"
  echo "WEBAPP_URL=https://$DOMAIN/"
} > /etc/uzei/app.env.new
chown root:uzei /etc/uzei/app.env.new && chmod 640 /etc/uzei/app.env.new
mv /etc/uzei/app.env.new /etc/uzei/app.env

# ----------------------------------------------------------- python, code ---
step "python"
[ -x "$BASE/venv/bin/python" ] || python3 -m venv "$BASE/venv"
REQ_HASH=$(sha256sum "$SRC/app/requirements.txt" | cut -c1-64)
if [ "$(cat "$BASE/venv/.req" 2>/dev/null)" != "$REQ_HASH" ]; then
  "$BASE/venv/bin/pip" install -q --upgrade pip
  "$BASE/venv/bin/pip" install -q -r "$SRC/app/requirements.txt"
  echo "$REQ_HASH" > "$BASE/venv/.req"
fi
ln -sfn "$SRC" "$BASE/current.new" && mv -T "$BASE/current.new" "$BASE/current"
# keep the five newest releases
ls -1dt "$BASE"/releases/*/ | tail -n +6 | xargs -r rm -rf

# ---------------------------------------------------------------- services ---
step "services"
install -m 644 "$SRC/deploy/uzei-app.service" /etc/systemd/system/uzei-app.service
install -m 644 "$SRC/deploy/uzei-backup.service" /etc/systemd/system/uzei-backup.service
install -m 644 "$SRC/deploy/uzei-backup.timer" /etc/systemd/system/uzei-backup.timer
install -m 644 "$SRC/deploy/uzei-digest.service" /etc/systemd/system/uzei-digest.service
install -m 644 "$SRC/deploy/uzei-digest.timer" /etc/systemd/system/uzei-digest.timer
install -d -o uzei -g uzei -m 750 /var/backups/uzei
systemctl daemon-reload
# the summaries timer runs from the start: the app sends only while the webhook points here
systemctl enable uzei-app uzei-backup.timer uzei-digest.timer >/dev/null 2>&1
systemctl restart uzei-app
systemctl start uzei-backup.timer uzei-digest.timer

# Caddy runs as the user "caddy" and must be able to write its access log. The check runs as
# that user too: run as root it would create the log file owned by root, and Caddy would then
# refuse to start (that is what happened on the first install).
install -d -o caddy -g caddy -m 755 /var/log/caddy
touch /var/log/caddy/uzei.log
chown caddy:caddy /var/log/caddy/uzei.log*
sed "s/__DOMAIN__/$DOMAIN/" "$SRC/deploy/Caddyfile" > /etc/caddy/Caddyfile
sudo -u caddy env HOME=/var/lib/caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
systemctl enable caddy >/dev/null 2>&1
if systemctl is-active --quiet caddy; then
  systemctl reload caddy || systemctl restart caddy
else
  systemctl restart caddy
fi

# ------------------------------------------------------------------- check ---
step "check"
app_ok() { curl -fsS -o /dev/null -m 5 "http://127.0.0.1:8000/api/index?health=1"; }
for i in $(seq 1 20); do app_ok && break; sleep 1; done
if ! app_ok; then
  journalctl -u uzei-app -n 30 --no-pager || true
  echo "::error::the app does not answer on 127.0.0.1:8000 (see the log above)"
  exit 1
fi
# Caddy answers plain HTTP for the domain with a redirect to HTTPS, even before it has a certificate
WEB=000
for i in $(seq 1 20); do
  WEB=$(curl -s -o /dev/null -w '%{http_code}' -m 5 -H "Host: $DOMAIN" http://127.0.0.1/ || true)
  [ "$WEB" != 000 ] && break
  sleep 1
done
if [ "$WEB" = 000 ]; then
  echo "::error::Caddy does not answer on port 80 (service: $(systemctl is-active caddy || true))"
  exit 1
fi
note "Release $REL is running on https://$DOMAIN (PostgreSQL $(sudo -u postgres psql -tAc 'show server_version' | cut -d' ' -f1), $(caddy version | cut -d' ' -f1))"
