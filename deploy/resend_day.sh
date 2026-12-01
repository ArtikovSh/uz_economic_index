#!/bin/bash
# Send the latest day's card once more to everyone who already got it - after a hand correction
# (correct.py) changed that day's numbers. Run as root by the uz-economic-index workflow
# (input resend_day). The people who got the card are marked as not having it, then the morning
# summaries run as the timer runs them (deploy/uzei-digest.service); the week is not sent again.
# If the app does not send (the bot's webhook points elsewhere), the marks are put back.
set -euo pipefail

sql() { sudo -u uzei psql -X -tA -v ON_ERROR_STOP=1 -d uzei -c "$1"; }

DAY=$(sql "select max(start_date) from indices where period_type = 'kun'")
[ -n "$DAY" ] || { echo "::error::No daily row in the database."; exit 1; }
IDS=$(sql "select coalesce(string_agg(telegram_id::text, ','), '') from bot_users where digest_day = '$DAY'")
if [ -z "$IDS" ]; then
  echo "::notice::Nobody has the $DAY card yet; the morning summaries will send it as usual."; exit 0
fi
N=$(echo "$IDS" | tr ',' '\n' | wc -l)
sql "update bot_users set digest_day = date '$DAY' - 1 where telegram_id in ($IDS)" > /dev/null

SECRET=$(sed -n 's/^CRON_SECRET=//p' /etc/uzei/app.env | tr -d '\r')
OUT=$(curl -sS --max-time 240 -H "Authorization: Bearer $SECRET" "http://127.0.0.1:8000/api/index?cron=digest" || true)
echo "app: $OUT"
if ! echo "$OUT" | grep -q '"sent"' || echo "$OUT" | grep -q '"skipped"'; then
  sql "update bot_users set digest_day = '$DAY' where telegram_id in ($IDS) and digest_day = date '$DAY' - 1" > /dev/null
  echo "::error::The app did not send the summaries; the $DAY marks were put back."; exit 1
fi
echo "::notice::The $DAY card was sent again ($N people had it before): $OUT"
