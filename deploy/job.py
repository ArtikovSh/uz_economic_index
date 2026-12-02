"""One pipeline job on the own server: what the history / uz-economic-index / check workflows did
on GitHub's machines, now done here, where a long run has no time limit and its progress stays on
disk (a run that stops is continued by the next one, nothing paid for is lost).

Started by deploy/job_start.sh as a transient systemd unit (user uzei, working directory
/var/lib/uzei/work, which holds data/ and output/):

    job.py history 2026-08..2026-09 [--fresh]    the archive, month by month (history.py)
    job.py daily [2026-11-20..2026-11-22] [--scheduled]   the daily run (main.py), first the missed days
    job.py rebuild                                relabel posts with older rules (rebuild.py)
    job.py correct                                apply the hand corrections (correct.py, corrections.py)
    job.py check                                  Telegram, OpenAI, Sheets, bot check (check.py)

One job at a time: the lock file is held for the whole run, and the Telegram session is never used
from two places. The owner gets the bot messages the workflows used to send; a scheduled daily run
stays silent unless something needs a human.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]               # the release: the pipeline's .py files
SECRETS = Path(os.getenv("UZEI_PIPELINE_SECRETS", "/etc/uzei/pipeline"))   # one file per secret
LOCK, STATUS, GITHUB_BUSY = "job.lock", "job_status.json", ".github-busy"
GITHUB_BUSY_HOURS = 8                                    # an older mark is a GitHub run that died
MONTHS = re.compile(r"\d{4}-(0[1-9]|1[0-2])(\.\.\d{4}-(0[1-9]|1[0-2]))?")
DAYS = re.compile(r"\d{4}-\d{2}-\d{2}(\.\.\d{4}-\d{2}-\d{2})?")
# No GitHub time limit here; the request caps keep the cost bounded (~6,000 requests ≈ $11).
LIMITS = {"history": {"LLM_MAX_REQUESTS": "6000", "LLM_TIME_BUDGET_MIN": "720"},
          "rebuild": {"LLM_MAX_REQUESTS": "3500", "LLM_TIME_BUDGET_MIN": "720"}}
STALE = ("history_report.txt", "run_problems.txt", "correct_report.txt")      # left by the last run: never report them twice


class Busy(Exception):
    pass


def parse(argv):
    """(kind, value, flags) or ValueError: only these exact shapes are accepted."""
    if not argv:
        raise ValueError("no job given")
    kind, rest = argv[0], argv[1:]
    flags = {a for a in rest if a.startswith("--")}
    values = [a for a in rest if not a.startswith("--")]
    allowed = {"history": {"--fresh"}, "daily": {"--scheduled"}, "rebuild": set(), "check": set(),
               "correct": set()}
    if kind not in allowed:
        raise ValueError(f"unknown job {kind!r}")
    if flags - allowed[kind] or len(values) > 1:
        raise ValueError(f"wrong arguments for {kind}: {' '.join(rest)}")
    value = values[0] if values else ""
    if kind == "history" and not MONTHS.fullmatch(value):
        raise ValueError(f"months must look like 2026-08 or 2026-08..2026-09, not {value!r}")
    if kind == "daily" and value and not DAYS.fullmatch(value):
        raise ValueError(f"days must look like 2026-11-20 or 2026-11-20..2026-11-22, not {value!r}")
    if kind in ("rebuild", "check", "correct") and value:
        raise ValueError(f"{kind} takes no value")
    return kind, value, flags


def job_env(kind, base=None):
    """The app's settings (bot, database) + the pipeline's secrets + this job's limits."""
    env = dict(os.environ if base is None else base)
    if SECRETS.is_dir():
        for f in SECRETS.iterdir():
            if f.is_file() and re.fullmatch(r"[A-Z][A-Z0-9_]*", f.name):
                env[f.name] = f.read_text(encoding="utf-8").strip()
    if env.get("DATABASE_URL"):
        env["SUPABASE_DB_URL"] = env["DATABASE_URL"]     # the name the pipeline scripts read
    for name in ("WEBHOOK_SECRET", "CRON_SECRET"):       # the app's own, not the pipeline's
        env.pop(name, None)
    env.update(LIMITS.get(kind, {}))
    return env


def send(env, text):
    """A message to the owner from the bot; a failure is only printed."""
    token, chat = env.get("TELEGRAM_BOT_TOKEN", ""), env.get("BOT_ADMIN_ID", "")
    if not token or not chat:
        print("bot message skipped: TELEGRAM_BOT_TOKEN / BOT_ADMIN_ID are not set")
        return
    data = urllib.parse.urlencode({"chat_id": chat, "text": text[:4000]}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=30).read()
    except Exception as e:                                # noqa: BLE001 - the job's result stands
        print(f"bot message failed: {type(e).__name__}")


def run(env, script, *args):
    """One pipeline script from the release, in the working directory; True when it succeeded."""
    print(f"== {script} {' '.join(args)}".rstrip(), flush=True)
    return subprocess.run([sys.executable, str(CODE / script), *args], env=env).returncode == 0


def read(path, limit):
    try:
        return Path(path).read_text(encoding="utf-8")[:limit].strip()
    except OSError:
        return ""


def history(env, months, flags):
    fresh = "--fresh" in flags
    send(env, f"Arxiv yig'ish serverda boshlandi: {months}." + (" Arxiv boshidan boshlanadi." if fresh else "")
         + " Tugagach hisobot keladi.")
    ok = run(env, "history.py", months, *(["--fresh"] if fresh else []))
    synced = ok and run(env, "sync_to_db.py", "--full" if fresh else "--indices")
    sheets = ok and run(env, "sheets_sync.py", "--full")
    lines = [f"Arxiv: {months}", read("history_report.txt", 3000) or "Hisobot yozilmadi - server logini ko'ring."]
    if not ok:
        lines.append("Yig'ish to'xtadi; yig'ilgan va belgilangan postlar serverda saqlandi - "
                     "qayta ishga tushirsangiz, to'xtagan joyidan davom etadi.")
    elif not synced:
        lines.append("Bazaga yozilmadi.")
    if ok and not sheets:
        lines.append("Google Sheets'ga yozilmadi.")
    send(env, "\n".join(lines))
    return 0 if ok and synced and sheets else 1


def daily(env, days, flags):
    manual = "--scheduled" not in flags
    if manual:
        send(env, "Kundalik yig'ish serverda boshlandi" + (f", avval o'tkazib yuborilgan kunlar: {days}." if days else "."))
    missed = run(env, "backfill.py", days) if days else True
    main = run(env, "main.py")
    synced = run(env, "sync_to_db.py")
    sheets = run(env, "sheets_sync.py")
    if missed and main and synced and sheets:
        if manual:
            send(env, "Kundalik yig'ish tugadi.")
        return 0
    lines = ["uz-economic-index: run muammo bilan tugadi.", read("run_problems.txt", 1500)]
    if not missed:
        lines.append("Missed days could not be collected (see the log).")
    if not synced:
        lines.append("Database sync failed.")
    if not sheets:
        lines.append("Google Sheets sync failed.")
    send(env, "\n".join(x for x in lines if x))
    return 1


def rebuild(env, _value, _flags):
    send(env, "Qayta belgilash serverda boshlandi. Tugagach xabar keladi.")
    ok = run(env, "rebuild.py")
    synced = run(env, "sync_to_db.py", *(["--full"] if ok else []))
    sheets = run(env, "sheets_sync.py", *(["--full"] if ok else []))
    if ok and synced and sheets:
        send(env, "Qayta belgilash tugadi: jadvallar, baza va Google Sheets yangilandi.")
        return 0
    lines = ["Qayta belgilash muammo bilan tugadi."]
    if not ok:
        lines.append("Rebuild stopped, the tables were not changed (see the log); run it again.")
    if not synced:
        lines.append("Database sync failed.")
    if not sheets:
        lines.append("Google Sheets sync failed.")
    send(env, "\n".join(lines))
    return 1


def correct(env, _value, _flags):
    send(env, "Qo'lda tuzatishlar serverda qo'llanmoqda.")
    ok = run(env, "correct.py")
    synced = ok and run(env, "sync_to_db.py", "--indices")     # corrected labels + the recounted rows
    sheets = ok and run(env, "sheets_sync.py", "--full")
    lines = ["Qo'lda tuzatish: " + ("tugadi." if ok and synced and sheets else "muammo bilan tugadi."),
             read("correct_report.txt", 3000)]
    if not ok:
        lines.append("Tuzatishlar qo'llanmadi, jadvallar o'zgarmadi (server logini ko'ring).")
    elif not synced:
        lines.append("Bazaga yozilmadi.")
    if ok and not sheets:
        lines.append("Google Sheets'ga yozilmadi.")
    send(env, "\n".join(x for x in lines if x))
    return 0 if ok and synced and sheets else 1


def check(env, _value, _flags):
    return 0 if run(env, "check.py") else 1                # check.py sends its own summary


JOBS = {"history": history, "daily": daily, "rebuild": rebuild, "check": check, "correct": correct}


def github_busy(now=None):
    """A history run on GitHub (the fallback in history.yml) holds the archive."""
    try:
        age = (now or time.time()) - os.path.getmtime(GITHUB_BUSY)
    except OSError:
        return False
    return age < GITHUB_BUSY_HOURS * 3600


def take_lock():
    """The open lock file (kept open for the whole run), or Busy."""
    import fcntl                                          # POSIX only; the server is Linux
    f = open(LOCK, "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        raise Busy(read(STATUS, 300) or "another job")
    if github_busy():
        f.close()
        raise Busy("a history run on GitHub holds the archive")
    return f


def write_status(**fields):
    tmp = STATUS + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(fields, f, ensure_ascii=False)
    os.replace(tmp, STATUS)


def main(argv):
    try:
        kind, value, flags = parse(argv)
    except ValueError as e:
        print(f"job: {e}")
        return 2
    env = job_env(kind)
    try:
        lock = take_lock()
    except Busy as e:
        print(f"job {kind}: busy ({e})")
        if "--scheduled" in flags:
            return 0                                     # the 07:00 run tries again
        send(env, f"Serverda boshqa ish bajarilmoqda, {kind} boshlanmadi. Tugagach qayta ishga tushiring.")
        return 3
    started = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    write_status(job=kind, value=value, state="running", started=started, pid=os.getpid())
    for name in STALE:
        Path(name).unlink(missing_ok=True)
    code = 1
    try:
        code = JOBS[kind](env, value, flags)
    except Exception as e:                                # noqa: BLE001 - tell the owner, then fail
        send(env, f"Serverdagi {kind} ishi xato bilan to'xtadi ({type(e).__name__}); server logini ko'ring.")
        raise
    finally:
        write_status(job=kind, value=value, state="finished" if code == 0 else "failed", started=started,
                     ended=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
        lock.close()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
