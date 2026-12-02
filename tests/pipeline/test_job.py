"""deploy/job.py: the pipeline jobs on the own server (what the workflows did on GitHub)."""
import importlib.util
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("job", ROOT / "deploy" / "job.py")
job = importlib.util.module_from_spec(spec)
spec.loader.exec_module(job)
try:
    import fcntl
    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    """A working folder, a fake bot and fake pipeline scripts that answer as told."""
    monkeypatch.chdir(tmp_path)
    sent, calls, results = [], [], {}
    monkeypatch.setattr(job, "send", lambda env, text: sent.append(text))

    def run(env, script, *args):
        calls.append((script, *args))
        ok = results.get(script, True)
        if script == "history.py" and ok:
            Path("history_report.txt").write_text("2026-08: 15000 post yig'ildi (20 kanal).", encoding="utf-8")
        if script == "main.py" and not ok:
            Path("run_problems.txt").write_text("Telegram: session expired", encoding="utf-8")
        return ok
    monkeypatch.setattr(job, "run", run)
    if not HAS_FCNTL:                                    # Windows: the real lock is tested on Linux
        monkeypatch.setattr(job, "take_lock", lambda: open(job.LOCK, "a"))
    return sent, calls, results


@pytest.mark.parametrize("argv, expected", [
    (["history", "2026-08"], ("history", "2026-08", set())),
    (["history", "2026-08..2026-11", "--fresh"], ("history", "2026-08..2026-11", {"--fresh"})),
    (["daily"], ("daily", "", set())),
    (["daily", "2026-11-20..2026-11-22", "--scheduled"], ("daily", "2026-11-20..2026-11-22", {"--scheduled"})),
    (["rebuild"], ("rebuild", "", set())),
    (["check"], ("check", "", set())),
    (["correct"], ("correct", "", set())),
])
def test_accepted_jobs(argv, expected):
    assert job.parse(argv) == expected


@pytest.mark.parametrize("argv", [
    [], ["deploy"], ["history"], ["history", "2026-13"], ["history", "2026-08;rm -rf /"],
    ["history", "2026-08", "2026-09"], ["history", "2026-08", "--scheduled"], ["daily", "2026-11"],
    ["daily", "--fresh"], ["rebuild", "2026-08"], ["check", "--fresh"], ["correct", "2026-11-28"],
])
def test_anything_else_is_refused(argv):
    with pytest.raises(ValueError):
        job.parse(argv)


def test_env_has_the_pipeline_secrets_and_not_the_apps(tmp_path, monkeypatch):
    secrets = tmp_path / "pipeline"
    secrets.mkdir()
    (secrets / "OPENAI_API_KEY").write_text("sk-test\n", encoding="utf-8")
    (secrets / "GOOGLE_SERVICE_ACCOUNT_JSON").write_text('{\n "type": "service_account"\n}\n', encoding="utf-8")
    (secrets / "notes.txt").write_text("ignored", encoding="utf-8")
    monkeypatch.setattr(job, "SECRETS", secrets)
    base = {"DATABASE_URL": "postgresql:///uzei?host=/var/run/postgresql", "WEBHOOK_SECRET": "w",
            "CRON_SECRET": "c", "TELEGRAM_BOT_TOKEN": "t"}
    env = job.job_env("history", base)
    assert env["OPENAI_API_KEY"] == "sk-test"
    assert json.loads(env["GOOGLE_SERVICE_ACCOUNT_JSON"]) == {"type": "service_account"}
    assert env["SUPABASE_DB_URL"] == base["DATABASE_URL"] and env["TELEGRAM_BOT_TOKEN"] == "t"
    assert "WEBHOOK_SECRET" not in env and "CRON_SECRET" not in env and "notes.txt" not in env
    assert env["LLM_MAX_REQUESTS"] == "6000" and env["LLM_TIME_BUDGET_MIN"] == "720"
    assert "LLM_MAX_REQUESTS" not in job.job_env("daily", base)          # the daily run keeps its defaults


def test_history_runs_like_the_workflow_and_reports(jobs):
    sent, calls, results = jobs
    assert job.main(["history", "2026-08..2026-09"]) == 0
    assert calls == [("history.py", "2026-08..2026-09"), ("sync_to_db.py", "--indices"), ("sheets_sync.py", "--full")]
    assert sent[0].startswith("Arxiv yig'ish serverda boshlandi: 2026-08..2026-09.")
    assert sent[-1] == "Arxiv: 2026-08..2026-09\n2026-08: 15000 post yig'ildi (20 kanal)."
    status = json.loads(Path(job.STATUS).read_text(encoding="utf-8"))
    assert status["job"] == "history" and status["state"] == "finished"

    sent.clear(), calls.clear()
    job.main(["history", "2026-01", "--fresh"])
    assert calls[0] == ("history.py", "2026-01", "--fresh") and calls[1] == ("sync_to_db.py", "--full")
    assert "boshidan" in sent[0]


def test_history_that_stops_says_the_work_is_kept(jobs):
    sent, calls, results = jobs
    Path("history_report.txt").write_text("the last run's report", encoding="utf-8")
    results["history.py"] = False
    assert job.main(["history", "2026-10"]) == 1
    assert calls == [("history.py", "2026-10")]                         # nothing synced after a stop
    assert "the last run's report" not in sent[-1]                       # a stale report is never sent
    assert "Hisobot yozilmadi" in sent[-1] and "to'xtagan joyidan davom etadi" in sent[-1]
    assert json.loads(Path(job.STATUS).read_text(encoding="utf-8"))["state"] == "failed"


def test_history_sync_problems_are_named(jobs):
    sent, calls, results = jobs
    results["sync_to_db.py"] = False
    results["sheets_sync.py"] = False
    assert job.main(["history", "2026-10"]) == 1
    assert sent[-1].endswith("Bazaga yozilmadi.\nGoogle Sheets'ga yozilmadi.")


def test_scheduled_daily_is_silent_unless_something_needs_a_human(jobs):
    sent, calls, results = jobs
    assert job.main(["daily", "--scheduled"]) == 0
    assert calls == [("main.py",), ("sync_to_db.py",), ("sheets_sync.py",)] and sent == []
    results["main.py"] = False
    assert job.main(["daily", "--scheduled"]) == 1
    assert sent == ["uz-economic-index: run muammo bilan tugadi.\nTelegram: session expired"]


def test_daily_by_hand_collects_missed_days_first(jobs):
    sent, calls, results = jobs
    assert job.main(["daily", "2026-11-20..2026-11-22"]) == 0
    assert calls[0] == ("backfill.py", "2026-11-20..2026-11-22") and calls[1] == ("main.py",)
    assert "2026-11-20..2026-11-22" in sent[0] and sent[-1] == "Kundalik yig'ish tugadi."


def test_rebuild_syncs_everything_only_when_it_finished(jobs):
    sent, calls, results = jobs
    assert job.main(["rebuild"]) == 0
    assert calls == [("rebuild.py",), ("sync_to_db.py", "--full"), ("sheets_sync.py", "--full")]
    calls.clear()
    results["rebuild.py"] = False
    assert job.main(["rebuild"]) == 1
    assert calls == [("rebuild.py",), ("sync_to_db.py",), ("sheets_sync.py",)]
    assert "the tables were not changed" in sent[-1]


def test_correct_recounts_then_syncs_the_indices_and_sheets(jobs):
    sent, calls, results = jobs
    Path("correct_report.txt").write_text("from the last run", encoding="utf-8")
    assert job.main(["correct"]) == 0
    assert "from the last run" not in sent[-1]                   # an old report is never sent again
    assert calls == [("correct.py",), ("sync_to_db.py", "--indices"), ("sheets_sync.py", "--full")]
    assert "tugadi" in sent[-1]
    calls.clear()
    results["correct.py"] = False
    assert job.main(["correct"]) == 1
    assert calls == [("correct.py",)] and "o'zgarmadi" in sent[-1]


def test_a_busy_server_starts_nothing(jobs, monkeypatch):
    sent, calls, results = jobs

    def busy():
        raise job.Busy("history 2026-08")
    monkeypatch.setattr(job, "take_lock", busy)
    assert job.main(["daily", "--scheduled"]) == 0 and sent == []        # the 07:00 run tries again
    assert job.main(["history", "2026-09"]) == 3
    assert calls == [] and "boshqa ish bajarilmoqda" in sent[0]


def test_a_crash_is_reported_and_marked(jobs, monkeypatch):
    sent, calls, results = jobs

    def boom(*a):
        raise OSError("disk full")
    monkeypatch.setitem(job.JOBS, "check", boom)
    with pytest.raises(OSError):
        job.main(["check"])
    assert "xato bilan to'xtadi (OSError)" in sent[-1]
    assert json.loads(Path(job.STATUS).read_text(encoding="utf-8"))["state"] == "failed"


def test_a_github_run_holds_the_archive_until_its_mark_is_old(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert not job.github_busy()
    Path(job.GITHUB_BUSY).touch()
    assert job.github_busy()
    old = time.time() - 9 * 3600
    os.utime(job.GITHUB_BUSY, (old, old))
    assert not job.github_busy()                                          # a GitHub run that died


@pytest.mark.skipif(not HAS_FCNTL, reason="POSIX lock")
def test_one_job_at_a_time(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    held = job.take_lock()
    Path(job.STATUS).write_text('{"job": "history", "state": "running"}', encoding="utf-8")
    with pytest.raises(job.Busy, match="history"):
        job.take_lock()
    held.close()
    job.take_lock().close()                                               # free again
    Path(job.GITHUB_BUSY).touch()
    with pytest.raises(job.Busy, match="GitHub"):
        job.take_lock()


BASH = shutil.which("bash")


@pytest.mark.skipif(not BASH, reason="needs bash")
@pytest.mark.parametrize("script", ["job_start.sh", "setup.sh", "diagnose.sh", "db_route.sh", "cutover.sh", "copy_db.sh"])
def test_deploy_scripts_parse(script):
    assert subprocess.run([BASH, "-n", str(ROOT / "deploy" / script)]).returncode == 0


@pytest.mark.skipif(not BASH, reason="needs bash")
@pytest.mark.parametrize("args, code", [
    (["history", "2026-08..2026-09"], 1),           # well formed: stops only because this is not the server
    (["history", "2026-08;reboot"], 2),
    (["history", "$(reboot)"], 2),
    (["daily", "--scheduled"], 1),
    (["deploy"], 2),
    (["correct"], 1),
])
def test_job_start_lets_only_known_shapes_through(args, code):
    if Path("/var/lib/uzei/work/data").is_dir():
        pytest.skip("this is the server")
    r = subprocess.run([BASH, str(ROOT / "deploy" / "job_start.sh"), *args], capture_output=True, text=True)
    assert r.returncode == code, r.stdout + r.stderr
