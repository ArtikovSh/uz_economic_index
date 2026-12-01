"""correct.py / corrections.py on in-memory tables (no network, no files)."""
import pandas as pd
import pytest

import correct
from corrections import CORRECTIONS, MANUAL
from indicator import ledger_rows, new_index_rows
from store import INDEX_COLS, PENDING_COLS, typed


def post(channel, mid, utc, sentiment, economic=True, version="v10", text="xabar"):
    return {"channel": channel, "message_id": mid, "date": utc, "views": 10, "forwards": 0,
            "raw_text": text, "scraped_at": "2026-11-30 00:00:00", "is_economic": economic,
            "primary_topic": "labour_income" if economic else "non_economic", "sentiment": sentiment,
            "is_ad": False, "is_digest": False, "is_foreign": False, "label_version": version,
            "label_model": "gpt-6-luna"}


def tables():
    ledger = ledger_rows(typed(pd.DataFrame([
        post("@a", 1, "2026-11-27 05:00:00", 0.5),
        post("@a", 2, "2026-11-28 05:00:00", -0.4),                # the one corrected
        post("@b", 3, "2026-11-28 06:00:00", 0.5),
        post("@b", 4, "2026-11-28 07:00:00", -0.5),
        post("@b", 5, "2026-11-30 05:00:00", 0.0, economic=False),
    ], columns=PENDING_COLS))).reset_index(drop=True)
    indices = new_index_rows(ledger, typed(pd.DataFrame(columns=INDEX_COLS)), ledger.iloc[0:0],
                             pd.Timestamp("2026-12-01").date(), ["@a", "@b", "@c"])
    return ledger, indices


FIX = [{"channel": "@a", "message_id": 2, "version": "v10", "set": {"sentiment": 0.4}, "reason": "test"}]


def test_the_corrected_post_counts_with_its_new_tone_and_is_marked():
    ledger, _ = tables()
    out, days, log = correct.apply_corrections(ledger, FIX)
    row = out.set_index("message_id").loc[2]
    assert row["sentiment"] == 0.4 and row["tone"] == 1 and row["econ"] == 1
    assert row["label_version"] == "v10" and row["label_model"] == "gpt-6-luna" + MANUAL
    assert days == {"2026-11-28"} and log == ["@a/2: sentiment -0.4 -> 0.4"]
    pd.testing.assert_frame_equal(out.drop(index=1), ledger.drop(index=1), check_dtype=False)   # nothing else


def test_applying_twice_changes_nothing():
    ledger, _ = tables()
    once, _, _ = correct.apply_corrections(ledger, FIX)
    twice, _, log = correct.apply_corrections(once, FIX)
    assert twice.equals(once) and log == ["@a/2: already corrected"]
    assert twice.at[1, "label_model"].count(MANUAL) == 1


def test_only_the_rows_containing_the_day_are_recounted():
    ledger, indices = tables()
    fixed, days, _ = correct.apply_corrections(ledger, FIX)
    out, log = correct.recompute_rows(indices, fixed, days)
    old, new = indices.set_index(["period_type", "period"]), out.set_index(["period_type", "period"])
    assert old.loc[("kun", "2026-11-28"), "ESI"] == -33.3 and new.loc[("kun", "2026-11-28"), "ESI"] == 33.3
    assert new.loc[("kun", "2026-11-28"), "note"] == old.loc[("kun", "2026-11-28"), "note"] != ""
    assert new.loc[("oy", "2026-11"), "pos"] == old.loc[("oy", "2026-11"), "pos"] + 1
    untouched = [k for k in old.index if not k[0] in ("kun",) or k[1] != "2026-11-28"]
    changed = {k for k in untouched if not old.loc[k].equals(new.loc[k])}
    assert changed == {("hafta", "2026-W48"), ("oy", "2026-11")}          # the quarter and year are not out yet
    assert old.loc[("kun", "2026-11-27")].equals(new.loc[("kun", "2026-11-27")])
    assert len(log) == 3


def test_a_post_labelled_again_with_newer_rules_is_left_to_them():
    ledger, _ = tables()
    ledger.loc[ledger["message_id"] == 2, "label_version"] = "v11"
    out, days, log = correct.apply_corrections(ledger, FIX)
    assert out.equals(ledger) and days == set() and "skipped" in log[0]


def test_a_post_not_final_yet_is_skipped():
    ledger, _ = tables()
    out, days, log = correct.apply_corrections(ledger, [dict(FIX[0], message_id=99)])
    assert out.equals(ledger) and days == set() and "not in the posts table" in log[0]


def test_switching_a_post_out_of_the_index_needs_a_consistent_topic():
    ledger, _ = tables()
    out, _, _ = correct.apply_corrections(ledger, [dict(FIX[0], set={"is_economic": 0, "primary_topic": "non_economic",
                                                                    "sentiment": 0.0})])
    assert out.set_index("message_id").loc[2, "econ"] == 0
    with pytest.raises(ValueError):
        correct.apply_corrections(ledger, [dict(FIX[0], set={"is_economic": 0})])


@pytest.mark.parametrize("entry", [
    dict(FIX[0], set={"views": 1}), dict(FIX[0], set={"sentiment": 2}), dict(FIX[0], set={}),
    dict(FIX[0], set={"primary_topic": "weather"}), dict(FIX[0], reason=""), dict(FIX[0], version=""),
])
def test_malformed_corrections_are_refused(entry):
    ledger, _ = tables()
    with pytest.raises(ValueError):
        correct.apply_corrections(ledger, [entry])


def test_the_shipped_corrections_are_well_formed():
    keys = [(c["channel"], c["message_id"]) for c in CORRECTIONS]
    assert len(keys) == len(set(keys))
    for c in CORRECTIONS:
        correct.check(c)


def test_only_the_month_files_of_corrected_days_are_rewritten(tmp_path, monkeypatch):
    import store
    monkeypatch.setattr(store, "MESSAGES_DIR", str(tmp_path))
    ledger, _ = tables()
    ledger = pd.concat([ledger, ledger.iloc[[0]].assign(date_local="2026-10-31 10:00", message_id=9)])
    store.write_ledger(ledger)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    fixed, days, _ = correct.apply_corrections(ledger, FIX)
    (tmp_path / "2026-10.csv").write_bytes(b"untouched")
    store.write_months(fixed, {d[:7] for d in days})
    assert (tmp_path / "2026-10.csv").read_bytes() == b"untouched"
    assert (tmp_path / "2026-11.csv").read_bytes() != before["2026-11.csv"]
    partial = (tmp_path / "2026-11.csv").read_bytes()
    store.write_ledger(fixed)                                        # the same table written whole
    assert (tmp_path / "2026-11.csv").read_bytes() == partial         # byte for byte the same file
