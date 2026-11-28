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
