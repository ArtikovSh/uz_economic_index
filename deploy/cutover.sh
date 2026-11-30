#!/usr/bin/env bash
# Moves the bot from Vercel to this server. Run as root by .github/workflows/server.yml
# (input cutover) right after deploy/copy_db.sh has made the last copy of Supabase:
#   DOMAIN=<host name> bash /opt/uzei/current/deploy/cutover.sh
# 1. Checks that https://DOMAIN answers here with a valid certificate; otherwise nothing changes.
# 2. Telegram sends the bot's updates here (setWebhook with this server's WEBHOOK_SECRET, the
#    same update types as before); the old address is kept in /etc/uzei/previous_webhook.
# 3. The bot's menu button opens the Mini App from here.
# 4. /etc/uzei/cutover marks the move: from then on the pipeline writes to this database
#    (deploy/db_route.sh) and copy_db.sh never copies Supabase over it again.
# The morning summaries follow the webhook by themselves (webhook_here in app/api/index.py).
# Safe to repeat. With ONLY_IF_MOVED=1 (every server update after the move) it changes nothing
# when the webhook and the menu button already point to DOMAIN, and moves them when the address
# changed (variable SERVER_DOMAIN).
set -euo pipefail
DOMAIN=${DOMAIN:?DOMAIN is required}
URL="https://$DOMAIN/api/index"

set -a
. /etc/uzei/app.env
set +a
if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${WEBHOOK_SECRET:-}" ]; then
  echo "::error::TELEGRAM_BOT_TOKEN or WEBHOOK_SECRET is missing in /etc/uzei/app.env; the bot was not moved"
  exit 1
fi

echo "== check"
CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 --resolve "$DOMAIN:443:127.0.0.1" \
       "https://$DOMAIN/api/index?health=1" || true)
if [ "$CODE" != 200 ]; then
  echo "::error::https://$DOMAIN does not answer on this server (HTTP $CODE); the bot was not moved"
  exit 1
fi

echo "== telegram"
OLD=$(python3 - "$URL" <<'PY'
import json, os, sys, urllib.error, urllib.parse, urllib.request

API = "https://api.telegram.org/bot" + os.environ["TELEGRAM_BOT_TOKEN"]


def call(method, **params):
    data = urllib.parse.urlencode({k: v if isinstance(v, str) else json.dumps(v)
                                   for k, v in params.items()}).encode()
    try:
        with urllib.request.urlopen(f"{API}/{method}", data, timeout=30) as r:
            out = json.load(r)
    except urllib.error.HTTPError as e:
        out = json.load(e)
    if not out.get("ok"):
        sys.exit(f"::error::Telegram {method}: {out.get('description')}; see the steps above")
    return out["result"]


url = sys.argv[1]
app = url.rsplit("/api/", 1)[0] + "/"
before = call("getWebhookInfo")
if os.environ.get("ONLY_IF_MOVED") and before.get("url") == url:
    if (call("getChatMenuButton").get("web_app") or {}).get("url") == app:
        print(url)                                     # already here: nothing is changed
        sys.exit(0)
hook = {"url": url, "secret_token": os.environ["WEBHOOK_SECRET"], "drop_pending_updates": False}
for key in ("allowed_updates", "max_connections"):     # keep what the old address had
    if before.get(key):
        hook[key] = before[key]
call("setWebhook", **hook)
if call("getWebhookInfo").get("url") != url:
    sys.exit("::error::Telegram did not take the new webhook address")
menu = call("getChatMenuButton")
call("setChatMenuButton", menu_button={"type": "web_app", "text": menu.get("text") or "Dashboard",
                                       "web_app": {"url": app}})
print(before.get("url", ""))
PY
)

if [ -n "${ONLY_IF_MOVED:-}" ] && [ "$OLD" = "$URL" ]; then
  echo "::notice::The bot already uses https://$DOMAIN (webhook and menu button); Telegram was not changed."
  exit 0
fi
if [ "$OLD" != "$URL" ] && [ -n "$OLD" ]; then
  printf '%s\n' "$OLD" > /etc/uzei/previous_webhook
fi
touch /etc/uzei/cutover
WAS=$(cat /etc/uzei/previous_webhook 2>/dev/null | sed -E 's|^https?://([^/]+).*|\1|' || true)
echo "::notice::The bot now runs on this server: Telegram sends its messages to $URL (before: ${WAS:-none}), the menu button opens https://$DOMAIN/, and the morning summaries go from here at 09:00, 10:00 and 13:00 Tashkent."
