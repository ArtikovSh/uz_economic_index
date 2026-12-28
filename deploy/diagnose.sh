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
  out=$(bash -c "$2" 2>&1 | tail -n "${3:-15}" | cut -c1-"${4:-300}")
  out=${out//'%'/'%25'}
  out=${out//$'\r'/}
  out=${out//$'\n'/'%0A'}
  echo "::notice title=$1::${out:-(nothing)}"
}

show "Services" 'for s in caddy uzei-app postgresql fail2ban uzei-daily.timer; do echo "$s: $(systemctl is-active $s)"; done'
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
# "The site does not open": did the browser reach the server, and what did it get? One line for every page a browser
# opened, with the files and the API answers that followed. Visitors are letters: no addresses on a public page.
show "Browser visits, last 2 hours (Tashkent time)" '
  python3 - <<"PY"
import collections, json, time
cut, names, visits, now = time.time() - 2 * 3600, {}, [], {}
def browser(agent):
    name = next((n for m, n in (("Telegram", "telegram"), ("Edg/", "edge"), ("OPR/", "opera"), ("YaBrowser", "yandex"), ("Firefox", "firefox"), ("Chrome", "chrome"), ("Safari", "safari")) if m in agent), "other")
    return name + next(("/" + n for m, n in (("Android", "android"), ("iPhone", "iphone"), ("Windows", "windows"), ("Mac OS", "mac"), ("Linux", "linux")) if m in agent), "")
try:
    lines = open("/var/log/caddy/uzei.log", encoding="utf-8", errors="replace")
except OSError:
    lines = []
for line in lines:
    try:
        d = json.loads(line)
    except ValueError:
        continue
    r = d.get("request", {})
    head = {k.lower(): v[0] for k, v in r.get("headers", {}).items() if v}
    agent = head.get("user-agent", "")
    if d.get("ts", 0) < cut or "Mozilla" not in agent:
        continue
    who = names.setdefault((r.get("client_ip") or r.get("remote_ip"), agent), chr(65 + len(names) % 26))
    path, _, query = r.get("uri", "").partition("?")
    at, took = time.strftime("%H:%M:%S", time.gmtime(d["ts"] + 5 * 3600)), d.get("duration", 0)
    if path == "/":
        now[who] = {"at": at, "who": who, "what": browser(agent), "page": d.get("status"), "how": " ".join(x for x in (r.get("proto", ""), head.get("sec-purpose", ""), "reload" if head.get("cache-control") else "") if x), "files": collections.Counter(), "slow": 0, "api": []}
        visits.append(now[who])
        continue
    v = now.get(who)
    if v is None:
        v = now[who] = {"at": at, "who": who, "what": browser(agent), "page": "-", "how": "", "files": collections.Counter(), "slow": 0, "api": []}
        visits.append(v)
    v["slow"] = max(v["slow"], took)
    if path.startswith("/api/"):
        step = next((x[4:] for x in query.split("&") if x.startswith("web=")), "pic" if query.startswith("pic=") else "")
        v["api"].append("%s %s%s %s %dkB" % (at[3:], r.get("method"), " " + step if step else "", d.get("status"), d.get("size", 0) / 1024))
    else:
        v["files"][d.get("status")] += 1
for v in visits[-24:]:
    api = v["api"] if len(v["api"]) < 9 else v["api"][:4] + ["... %d more" % (len(v["api"]) - 7)] + v["api"][-3:]
    print("%s %s %s | page %s %s | files %s | slowest %.1f s | api: %s" % (v["at"], v["who"], v["what"], v["page"], v["how"], dict(v["files"]), v["slow"], "; ".join(api) or "none"))
PY
  echo "open connections to 443 now: $(ss -tnH state established "( sport = :443 )" | wc -l)"' 26 460
# The app log without request lines; bot tokens and long numbers (user ids) are hidden.
show "App log, last 3 hours" '
  j=$(journalctl -u uzei-app --since "-3h" -o cat --no-pager)
  echo "Telegram updates: $(grep -c "^UPDATE from" <<<"$j"), of them button presses: $(grep -c "^UPDATE from None" <<<"$j")"
  grep -vE "^UPDATE from|HTTP/1\.[01]\" [0-9]{3} " <<<"$j" \
    | sed -E "s/bot[0-9]+:[A-Za-z0-9_-]+/bot<token>/g; s/[0-9]{6,}/<n>/g" | tail -n 28' 30
# The pipeline (deploy/job.py): the last job's state, the daily timer, and the log of the newest job.
show "Pipeline jobs" '
  echo "last job: $(cat /var/lib/uzei/work/job_status.json 2>/dev/null || echo none)"
  st=$(systemctl is-enabled uzei-daily.timer 2>/dev/null) || true
  echo "daily collection timer: ${st:-not installed}$([ "$st" = enabled ] && echo ", next: $(systemctl show uzei-daily.timer -p NextElapseUSecRealtime --value)")"
  # posts, not lines: a post text can span several lines of the file
  waiting=$(python3 -c "import csv; print(sum(1 for _ in csv.reader(open(\"/var/lib/uzei/work/data/pending.csv\", encoding=\"utf-8\"))) - 1)" 2>/dev/null || echo "?")
  echo "archive: $(ls /var/lib/uzei/work/data/messages 2>/dev/null | wc -l) month files, $waiting posts waiting to be labelled or finalised"
  systemctl list-units "uzei-job-*" --no-legend --no-pager 2>/dev/null | head -n 5' 10
show "Newest job log" '
  u=$(cat /var/lib/uzei/work/last_unit 2>/dev/null)
  [ -z "$u" ] && { echo "no job has run yet"; exit 0; }
  echo "$u"
  journalctl -u "$u" -o cat --no-pager -n 400 | grep -vE "^\s*$" \
    | sed -E "s/bot[0-9]+:[A-Za-z0-9_-]+/bot<token>/g; s/sk-[A-Za-z0-9_-]+/sk-<key>/g; s/[0-9]{9,}/<n>/g" | tail -n 30' 31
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
