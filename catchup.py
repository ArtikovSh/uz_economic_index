"""
The daily run's two extra steps (main.py), besides collecting yesterday:

* gap_days: days after the last final day that still miss channels (the server was down, a run
  failed or was off) are collected first, oldest first, at most GAP_MAX_DAYS before yesterday.
  A channel fetched without an error counts as collected even if it posted nothing.
* refresh_counts: the day before yesterday is fetched again, and its posts take the newer views
  and forwards. Yesterday's posts are measured at 05:00, a few hours after they were posted;
  a day later their counts are much closer to final. A post that is no longer found (deleted)
  keeps its counts, and counts never go down. Nothing else of a post changes, and the index
  does not use views, so it does not change either.
"""
from datetime import timedelta

import pandas as pd

from backfill import window
from scraper import collected_channels
from store import post_keys

GAP_MAX_DAYS = 31


def last_final_day(ledger):
    if ledger.empty:
        return None
    return pd.to_datetime(ledger["date_local"].astype(str).str[:10]).max().date()


def gap_days(ledger, seen, checked, channels, target):
    """[(day, channels to collect)] for the days between the last final day and `target`
    (yesterday), oldest first. Nothing when the posts table is empty (history fills it)."""
    last = last_final_day(ledger)
    if last is None:
        return []
    first = max(last + timedelta(days=1), target - timedelta(days=GAP_MAX_DAYS))
    out = []
    day = first
    while day < target:
        start, end = window(day)
        done = collected_channels(seen, start, end) | checked.get(str(day), set())
        todo = [ch for ch in channels if ch not in done]
        if todo:
            out.append((day, todo))
        day += timedelta(days=1)
    return out


def refresh_counts(frame, fresh):
    """(frame with the newer views/forwards, mask of changed rows). `fresh` holds the posts
    fetched again; a post missing from it keeps what it had, and counts never go down."""
    changed = pd.Series(False, index=frame.index)
    if frame.empty or fresh.empty:
        return frame, changed
    latest = fresh.drop_duplicates(subset=["channel", "message_id"], keep="last")
    latest = latest.set_index(post_keys(latest))
    keys = post_keys(frame)
    hit = keys.isin(latest.index)
    if not hit.any():
        return frame, changed
    frame = frame.copy()
    for col in ("views", "forwards"):
        old = pd.to_numeric(frame.loc[hit, col], errors="coerce").fillna(0).astype("int64")
        new = pd.to_numeric(latest.loc[keys[hit], col], errors="coerce").fillna(0).astype("int64").to_numpy()
        better = new > old.to_numpy()
        idx = old.index[better]
        if len(idx):
            frame.loc[idx, col] = new[better]
            changed.loc[idx] = True
    return frame, changed
