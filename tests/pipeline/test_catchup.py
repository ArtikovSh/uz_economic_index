"""catchup.py (missed days, newer views) and main.py's use of it, on in-memory tables and a fake
Telegram (no network)."""
from datetime import date, datetime

import pandas as pd

import catchup
import main
import sheets_sync
from scraper import target_day_range
from store import LEDGER_COLS, PENDING_COLS, RAW_COLS


def post(channel, mid, local, views=10, forwards=1):
    utc = (pd.Timestamp(local) - pd.Timedelta(hours=5)).strftime("%Y-%m-%d %H:%M:%S")
    return {"channel": channel, "message_id": mid, "date": utc, "views": views, "forwards": forwards,
            "raw_text": "news", "scraped_at": "2026-12-01 00:00:00", "date_local": local}


def ledger_of(*rows):
    return pd.DataFrame(list(rows), columns=LEDGER_COLS)


def test_yesterday_is_the_target_day():
    from scraper import TASHKENT
    start, end, target = target_day_range(datetime(2026, 12, 2, 5, 0, tzinfo=TASHKENT))
    assert target == date(2026, 12, 1)
    assert (start.isoformat(), end.isoformat()) == ("2026-11-30T19:00:00+00:00", "2026-12-01T19:00:00+00:00")


def test_gap_days_between_the_last_final_day_and_yesterday():
    ledger = ledger_of(post("@a", 1, "2026-11-28 10:00"))           # 28 Nov is the last final day
    seen = pd.DataFrame([post("@a", 2, "2026-11-30 09:00")], columns=RAW_COLS)   # @a has 30 Nov
    checked = {"2026-11-30": {"@b"}}                                # @b fetched, no posts
    gaps = catchup.gap_days(ledger, seen, checked, ["@a", "@b"], date(2026, 12, 1))
    assert gaps == [(date(2026, 11, 29), ["@a", "@b"])]             # 30 Nov is complete; 1 Dec is "yesterday"
    assert catchup.gap_days(ledger_of(), seen, {}, ["@a"], date(2026, 12, 1)) == []   # empty table: history


def test_gap_days_look_back_at_most_31_days():
    ledger = ledger_of(post("@a", 1, "2026-09-01 10:00"))
    empty = pd.DataFrame(columns=RAW_COLS)
    gaps = catchup.gap_days(ledger, empty, {}, ["@a"], date(2026, 12, 1))
    assert gaps[0][0] == date(2026, 10, 31) and gaps[-1][0] == date(2026, 11, 30) and len(gaps) == 31


def test_refresh_counts_takes_newer_counts_and_keeps_missing_posts():
    frame = ledger_of(post("@a", 1, "2026-11-30 10:00", 100, 5), post("@a", 2, "2026-11-30 11:00", 50, 2),
                      post("@b", 3, "2026-11-30 12:00", 70, 0))
    fresh = pd.DataFrame([post("@a", 1, "2026-11-30 10:00", 900, 9),      # newer
                          post("@b", 3, "2026-11-30 12:00", 60, 0)],      # fewer: kept as it was
                         columns=RAW_COLS)                                 # @a/2 deleted: not found
    out, changed = catchup.refresh_counts(frame, fresh)
    assert out["views"].tolist() == [900, 50, 70] and out["forwards"].tolist() == [9, 2, 0]
    assert changed.tolist() == [True, False, False]
    assert str(out["views"].dtype) == "int64"                       # the month file keeps whole numbers
    assert out["raw_text"].tolist() == frame["raw_text"].tolist()


def test_main_collects_gaps_then_yesterday_then_refreshes_the_day_before(monkeypatch, tmp_path):
    ledger = ledger_of(post("@a", 1, "2026-11-28 10:00"), post("@a", 5, "2026-11-30 10:00", 100, 1))
    calls, written, checked = [], [], []

    async def scraper(channels, start, end):
        day = (end - pd.Timedelta(hours=19)).date().isoformat()     # end = next Tashkent midnight
        calls.append((day, tuple(channels)))
        if day == "2026-11-30":
            return pd.DataFrame([post("@a", 5, "2026-11-30 10:00", 400, 3)], columns=RAW_COLS), {}
        return pd.DataFrame(columns=RAW_COLS), {}

    from scraper import TASHKENT
    start, end, target = target_day_range(datetime(2026, 12, 2, 5, 0, tzinfo=TASHKENT))
    monkeypatch.setattr(main, "target_day_range", lambda: (start, end, target))
    monkeypatch.setattr(main, "active_channels", lambda: ["@a"])
    monkeypatch.setattr(main, "load_ledger", lambda: ledger)
    monkeypatch.setattr(main, "load_pending", lambda: pd.DataFrame(columns=PENDING_COLS))
    monkeypatch.setattr(main, "load_indices", lambda: pd.DataFrame(columns=main.INDEX_COLS))
    monkeypatch.setattr(main, "load_checked", lambda: {"2026-11-30": {"@a"}})
    monkeypatch.setattr(main, "run_scraper", scraper)
    monkeypatch.setattr(main, "save_pending", lambda df: None)
    monkeypatch.setattr(main, "add_checked", lambda day, chs: checked.append((str(day), tuple(chs))))
    monkeypatch.setattr(main, "write_months", lambda df, months: written.append(
        (sorted(months), df.loc[df["message_id"] == 5, "views"].tolist())))
    monkeypatch.setattr(main, "label_pending", lambda p, **kw: (p, {"new": 0, "warnings": [], "error": None,
                                                                     "todo": 0, "quota": False}))
    monkeypatch.setattr(main, "finalize_days", lambda p, l, t, c, k: (p.iloc[0:0], p, []))
    monkeypatch.setattr(main, "append_ledger", lambda l, rows: l)
    monkeypatch.setattr(main, "new_index_rows", lambda *a: pd.DataFrame(columns=main.INDEX_COLS))
    monkeypatch.setattr(main, "append_rows", lambda path, existing, new, cols: existing)
    monkeypatch.setattr(main, "export_results", lambda *a: None)
    monkeypatch.chdir(tmp_path)

    assert main.main() == 0
    assert calls == [("2026-12-01", ("@a",)),                       # yesterday
                     ("2026-11-30", ("@a",))]                       # the day before, for its views
    assert checked == [("2026-12-01", ("@a",))]
    assert written == [(["2026-11"], [400])]

    # two days later with nothing collected since: 1 Dec is missed and comes first
    calls.clear(), checked.clear()
    start, end, target = target_day_range(datetime(2026, 12, 3, 5, 0, tzinfo=TASHKENT))
    monkeypatch.setattr(main, "target_day_range", lambda: (start, end, target))
    assert main.main() == 0
    assert calls == [("2026-12-01", ("@a",)), ("2026-12-02", ("@a",)), ("2026-12-01", ("@a",))]
    assert checked == [("2026-12-01", ("@a",)), ("2026-12-02", ("@a",))]


def test_sheet_counts_of_recent_posts_are_brought_up_to_date(monkeypatch):
    from report_tables import POST_COLUMNS as header
    today = datetime.now().strftime("%Y-%m-%d")

    def row(link, views, forwards, day=today):
        r = [None] * len(header)
        r[header.index("Sana")], r[header.index("Havola")] = day, link
        r[header.index("Ko'rishlar")], r[header.index("Forwardlar")] = views, forwards
        return r

    rows = [row("t.me/a/1", 500, 4), row("t.me/a/2", 30, 0), row("t.me/a/3", 9, 9, day="2026-01-01")]

    class Ws:
        def get(self, rng, value_render_option=None):
            assert rng == "J2:L" and value_render_option == "UNFORMATTED_VALUE"
            return [[120, 4, "t.me/a/1"], [30, 0, "t.me/a/2"], [1, 1, "t.me/a/3"]]

    monkeypatch.setattr(sheets_sync, "_call", lambda fn, *a, **kw: fn(*a, **kw))
    assert sheets_sync._changed_counts(Ws(), header, rows) == [(2, [500, 4])]   # an old row is not checked
