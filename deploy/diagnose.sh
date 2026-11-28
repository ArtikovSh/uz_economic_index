#!/usr/bin/env bash
# Shows the server's state on the run page when .github/workflows/server.yml fails. Run by the
# workflow over SSH from the checkout, so it works even when the release did not install:
#   ssh root@HOST "DOMAIN=<host name> bash -s" < deploy/diagnose.sh
# The run page is public: this prints no settings, secrets or data, only services, ports,
# firewall, the certificate state, Caddy's warnings and checks made on the server itself.
set -u
export DOMAIN=${DOMAIN:-}

show() {  # title, shell command, lines to keep
  local out
  out=$(bash -c "$2" 2>&1 | tail -n "${3:-15}" | cut -c1-300)
  out=${out//'%'/'%25'}
  out=${out//$'\r'/}
  out=${out//$'\n'/'%0A'}
  echo "::notice title=$1::${out:-(nothing)}"
}

show "Services" 'for s in caddy uzei-app postgresql fail2ban; do echo "$s: $(systemctl is-active $s)"; done'
show "Listening ports" "ss -ltnH | awk '{print \$4}' | sort -u"
show "Firewall" "ufw status | head -n 12"
show "Name lookup" 'getent ahostsv4 "$DOMAIN" | head -n 1 || echo "$DOMAIN does not resolve"'
show "Checks on the server" '
  echo "app on 127.0.0.1:8000: $(curl -s -o /dev/null -w "%{http_code}" -m 10 "http://127.0.0.1:8000/api/index?health=1")"
  echo "Caddy http: $(curl -s -o /dev/null -w "%{http_code}" -m 10 -H "Host: $DOMAIN" http://127.0.0.1/)"
  echo "Caddy https: $(curl -skS -o /dev/null -w "%{http_code}" -m 10 --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/" 2>&1)"'
show "Certificates" 'find /var/lib/caddy/.local/share/caddy/certificates -name "*.crt" 2>/dev/null | sed "s|.*/certificates/||" || true; echo "(end)"'
show "Web requests, last 3 hours (method, path, status, count)" '
  python3 - <<"PY"
import collections, json, time
cut, slow, seen = time.time() - 3 * 3600, 0, collections.Counter()
try:
    lines = open("/var/log/caddy/uzei.log", encoding="utf-8", errors="replace")
except OSError:
    lines = []
for line in lines:
    try:
        d = json.loads(line)
    except ValueError:
        continue
    if d.get("ts", 0) < cut:
        continue
    r = d.get("request", {})
    seen[(r.get("method"), r.get("uri", "").split("?")[0], d.get("status"))] += 1
    slow += d.get("duration", 0) > 10
for (method, path, status), n in seen.most_common(12):
    print(method, path, status, n)
print("slower than 10 s:", slow)
PY' 14
# The app log without request lines; bot tokens and long numbers (user ids) are hidden.
show "App log, last 3 hours" '
  j=$(journalctl -u uzei-app --since "-3h" -o cat --no-pager)
  echo "Telegram updates: $(grep -c "^UPDATE from" <<<"$j"), of them button presses: $(grep -c "^UPDATE from None" <<<"$j")"
  grep -vE "^UPDATE from|HTTP/1\.[01]\" [0-9]{3} " <<<"$j" \
    | sed -E "s/bot[0-9]+:[A-Za-z0-9_-]+/bot<token>/g; s/[0-9]{6,}/<n>/g" | tail -n 28' 30
show "Caddy warnings" '
  journalctl -u caddy --since "-3h" -o cat --no-pager | python3 -c "
import json, sys
for line in sys.stdin:
    try:
        d = json.loads(line)
    except ValueError:
        continue
    if d.get(\"level\") in (\"warn\", \"error\") or \"certificate\" in d.get(\"msg\", \"\"):
        print(d.get(\"level\"), d.get(\"logger\", \"\"), d.get(\"msg\", \"\"), str(d.get(\"error\", \"\"))[:220])
"' 10
