"""
Daily pipeline (05:00 Tashkent): collect days the earlier runs missed, then yesterday -> refresh
the views of the day before yesterday -> label new posts with OpenAI -> append final days to
the posts table -> append closed periods to the indices table -> Excel report.

Exits non-zero when something needs a human (expired Telegram session, a failed
channel, an OpenAI key/model problem, or OpenAI labelling nothing for any reason but
the daily quota) — after saving everything it could, so the workflow still commits
the progress and then sends an alert.
"""
import asyncio
import sys
from datetime import timedelta

import pandas as pd

from backfill import window
from catchup import gap_days, refresh_counts
from channel_list import active_channels
from config import INDICES_CSV
from excel_exporter import export_results
from indicator import finalize_days, new_index_rows
from llm_classifier import label_pending
from scraper import target_day_range, collected_channels, run_scraper, SessionError
from store import (RAW_COLS, INDEX_COLS, load_ledger, load_pending, load_indices, load_checked,
                   save_pending, add_to_pending, append_rows, append_ledger, add_checked, write_months)

PROBLEMS_FILE = "run_problems.txt"     # read by the workflow's alert step


def refresh_views(ledger, pending, channels, day):
    """The day before yesterday fetched again: its posts take the newer views and forwards.
    A failure here is only a warning - the posts keep the counts they have."""
    try:
        fresh, failures = asyncio.run(run_scraper(channels, *window(day)))
    except SessionError as e:
        print(f"::warning::Views of {day} not refreshed: {e}")
        return ledger, pending
    for ch, err in failures.items():
        print(f"::warning::Views of {day} not refreshed for {ch}: {err}")
    ledger, changed = refresh_counts(ledger, fresh)
    if changed.any():
        write_months(ledger, set(ledger.loc[changed, "date_local"].astype(str).str[:7]))
    pending, changed_p = refresh_counts(pending, fresh)
    if changed_p.any():
        save_pending(pending)
    print(f"  newer views for {int(changed.sum()) + int(changed_p.sum())} posts")
    return ledger, pending


def main() -> int:
    channels = active_channels()
    problems = []
    ledger, pending, indices = load_ledger(), load_pending(), load_indices()

    start_utc, end_utc, target = target_day_range()
    session_ok = True
    seen = pd.concat([ledger[RAW_COLS], pending[RAW_COLS]], ignore_index=True)
    gaps = gap_days(ledger, seen, load_checked(), channels, target)
    if gaps:
        print(f"--- STEP 0: Collect missed days: {', '.join(str(d) for d, _ in gaps)} ---")
    for day, todo in gaps:
        print(f"{day}: collecting {todo}")
        try:
            new, failures = asyncio.run(run_scraper(todo, *window(day)))
        except SessionError as e:
            problems.append(f"Telegram: {e}")
            session_ok = False
            break
        pending = add_to_pending(pending, ledger, new)
        save_pending(pending)
        add_checked(day, [ch for ch in todo if ch not in failures])
        problems += [f"{day} {ch}: {err}" for ch, err in failures.items()]

    print(f"--- STEP 1: Collect {target} (Tashkent) | UTC "
          f"[{start_utc:%Y-%m-%d %H:%M} .. {end_utc:%Y-%m-%d %H:%M}) ---")
    seen = pd.concat([ledger[RAW_COLS], pending[RAW_COLS]], ignore_index=True)
    done = collected_channels(seen, start_utc, end_utc)
    todo = [ch for ch in channels if ch not in done]
    if not todo:
        print("All channels already collected for this day — nothing to scrape.")
    elif not session_ok:
        pass
    else:
        if done:
            print(f"Already collected: {sorted(done)}; collecting: {todo}")
        try:
            new, failures = asyncio.run(run_scraper(todo, start_utc, end_utc))
            pending = add_to_pending(pending, ledger, new)
            save_pending(pending)
            add_checked(target, [ch for ch in todo if ch not in failures])
            problems += [f"{ch}: {err}" for ch, err in failures.items()]
        except SessionError as e:
            problems.append(f"Telegram: {e}")
            session_ok = False

    before = target - timedelta(days=1)
    if session_ok:
        print(f"--- STEP 1b: Refresh the views of {before} ---")
        ledger, pending = refresh_views(ledger, pending, channels, before)

    print("--- STEP 2: Label waiting posts with OpenAI ---")
    used = pending["label_model"].dropna().tolist() or ledger["label_model"].dropna().tolist()
    pending, status = label_pending(pending, save=save_pending, sticky=used[-1] if used else None)
    print(f"  {status['new']} labelled this run")
    for w in status["warnings"]:
        print(f"::warning::{w}")
    if status["error"]:
        problems.append(f"OpenAI: {status['error']}")
    elif status["todo"] and not status["new"] and not status["quota"]:
        problems.append("OpenAI: no post could be labelled this run — "
                        + ("; ".join(status["warnings"]) or "no reason given")[:400])

    print("--- STEP 3: Finalise days and append to the posts table ---")
    rows, pending, days = finalize_days(pending, ledger, target, channels, load_checked())
    ledger = append_ledger(ledger, rows)                            # ledger first, then pending
    save_pending(pending)
    print(f"  finalised {len(days)} day(s): {', '.join(map(str, days)) or '-'} | "
          f"{len(pending)} posts still waiting")

    print("--- STEP 4: Append closed periods to the indices table ---")
    idx_new = new_index_rows(ledger, indices, pending, target, channels)
    indices = append_rows(INDICES_CSV, indices, idx_new, INDEX_COLS)
    for r in idx_new.itertuples(index=False):
        print(f"  {r.period_type:6} {r.period:10}  EAI {r.EAI:5}%  ESI {r.ESI:+6}  "
              f"({r.econ}/{r.nonad}) {r.note}")

    print("--- STEP 5: Excel report ---")
    export_results(indices, ledger, len(pending))

    if problems:
        with open(PROBLEMS_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(problems))
        for p in problems:
            print(f"::error::{p}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
