#!/usr/bin/env bash
# Starts one pipeline job (deploy/job.py) on the own server and returns at once; the job runs on
# as a transient systemd unit and the bot reports when it ends. Run as root, by the workflows over
# SSH and by the daily timer (uzei-daily.service):
#   bash /opt/uzei/current/deploy/job_start.sh history 2026-08..2026-09 [--fresh]
#   bash /opt/uzei/current/deploy/job_start.sh daily [2026-11-20..2026-11-22] [--scheduled]
#   bash /opt/uzei/current/deploy/job_start.sh rebuild | check | correct
# The code and the Python environment are pinned when the job starts, so an update installed
# while it runs (deploy/setup.sh) does not change it under its feet.
set -euo pipefail

WORK=/var/lib/uzei/work
KIND=${1:-}
[ $# -gt 0 ] && shift
case "$KIND" in history|daily|rebuild|check|correct) ;; *) echo "::error::Unknown job '$KIND'."; exit 2 ;; esac
for a in "$@"; do        # deploy/job.py checks the exact shapes; nothing else reaches the command line
  if ! [[ "$a" =~ ^(--fresh|--scheduled|[0-9]{4}-[0-9]{2}(-[0-9]{2})?(\.\.[0-9]{4}-[0-9]{2}(-[0-9]{2})?)?)$ ]]; then
    echo "::error::Wrong argument for $KIND: $a"; exit 2
  fi
done
SCHEDULED=no
for a in "$@"; do [ "$a" = --scheduled ] && SCHEDULED=yes; done

[ -d "$WORK/data" ] || { echo "::error::The archive is not on the server yet: run the server workflow first."; exit 1; }
[ -d /etc/uzei/pipeline ] || { echo "::error::The pipeline's secrets are not on the server: run the server workflow first."; exit 1; }

[ -e "$WORK/job.lock" ] || install -o uzei -g uzei -m 640 /dev/null "$WORK/job.lock"   # the job opens it as uzei

busy() {
  if [ "$SCHEDULED" = yes ]; then echo "Busy ($1): the scheduled run is skipped."; exit 0; fi
  echo "::error::The server is busy: $1. Start this again when it has finished."; exit 3
}
if ! flock -n "$WORK/job.lock" true; then
  busy "$(head -c 300 "$WORK/job_status.json" 2>/dev/null || echo 'another job')"
fi
if [ -n "$(find "$WORK/.github-busy" -mmin -480 2>/dev/null)" ]; then
  busy "a history run on GitHub holds the archive"
fi

PY="$(readlink -f /opt/uzei/pipeline-venv)/bin/python"
CODE="$(readlink -f /opt/uzei/current)"
UNIT="uzei-job-$KIND-$(date -u +%Y%m%d-%H%M%S)"
systemd-run --quiet --unit="$UNIT" --uid=uzei --gid=uzei --working-directory="$WORK" \
  -p EnvironmentFile=/etc/uzei/app.env \
  -p Environment=PYTHONUNBUFFERED=1 -p Environment=PYTHONDONTWRITEBYTECODE=1 \
  -p Nice=10 -p CPUWeight=20 -p IOWeight=20 -p MemoryMax=2500M -p RuntimeMaxSec=1d \
  -p NoNewPrivileges=yes -p PrivateTmp=yes -p ProtectSystem=full -p ProtectHome=yes \
  "$PY" "$CODE/deploy/job.py" "$KIND" "$@"
echo "$UNIT" > "$WORK/last_unit"          # the server workflow's show_log prints this job's log
echo "::notice::Started on the server: $KIND $* (unit $UNIT). The bot reports when it ends; the server workflow with show_log shows its progress."
