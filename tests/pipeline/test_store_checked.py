"""store.load_checked / add_checked on a temporary file."""
import store


def test_checked_days_are_kept_merged_and_pruned(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "CHECKED_CSV", str(tmp_path / "checked.csv"))
    assert store.load_checked() == {}
    store.add_checked("2026-10-15", ["@a"])
    store.add_checked("2026-11-29", ["@b", "@a"])
    store.add_checked("2026-11-29", ["@a"])                         # twice: kept once
    store.add_checked("2026-11-30", [])                             # nothing to record
    assert store.load_checked() == {"2026-10-15": {"@a"}, "2026-11-29": {"@a", "@b"}}
    store.add_checked("2026-12-15", ["@c"])                         # 15 Oct is now older than 60 days
    assert store.load_checked() == {"2026-11-29": {"@a", "@b"}, "2026-12-15": {"@c"}}
