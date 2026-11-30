"""
Apply the hand corrections (corrections.py) to the posts table and recompute the index rows of the
days they touch: the day itself and every week, month, quarter and year row already published
that contains it. Rows of other days are left exactly as they are, and so are the notes.

Run by the workflow input `correct` (deploy/job.py correct), followed by `sync_to_db.py --indices`
and `sheets_sync.py --full`. Running it again changes nothing.
"""
import sys

import pandas as pd

from config import INDICES_CSV
from corrections import CORRECTIONS, FIELDS, MANUAL
from indicator import index_row, ledger_rows, PERIOD_TYPES
from prompts import CATEGORIES
from store import INDEX_COLS, LEDGER_COLS, load_indices, load_ledger, load_pending, post_keys, write_csv, write_ledger

FLAGS = ("is_economic", "is_ad", "is_digest", "is_foreign")


def check(entry):
    """The entry's changes as {field: value}, or ValueError when it cannot be applied as written."""
    name = f"{entry.get('channel')}/{entry.get('message_id')}"
    if not entry.get("reason") or not entry.get("version"):
        raise ValueError(f"{name}: every correction needs a version and a reason")
    changes = dict(entry.get("set") or {})
    if not changes or set(changes) - set(FIELDS):
        raise ValueError(f"{name}: only {', '.join(FIELDS)} may be set")
    if "sentiment" in changes and not -1.0 <= float(changes["sentiment"]) <= 1.0:
        raise ValueError(f"{name}: sentiment must be between -1 and 1")
    if "primary_topic" in changes and changes["primary_topic"] not in CATEGORIES:
        raise ValueError(f"{name}: unknown topic {changes['primary_topic']!r}")
    for f in FLAGS:
        if f in changes and changes[f] not in (0, 1, True, False):
            raise ValueError(f"{name}: {f} must be 0 or 1")
    return changes


def apply_corrections(ledger, corrections=None):
    """(ledger with the corrections applied, set of days changed, log lines).

    An entry applies only to a post that still carries the label version it names; a post labelled
    again with newer rules is left to them. Applying twice gives the same table."""
    corrections = CORRECTIONS if corrections is None else corrections
    out, log, days = ledger.copy(), [], set()
    if out.empty:
        return out, days, log
    keys = post_keys(out)
    touched = []
    for entry in corrections:
        changes = check(entry)
        name = f"{entry['channel']}/{entry['message_id']}"
        hit = out.index[keys == f"{entry['channel']}|{entry['message_id']}"]
        if not len(hit):
            log.append(f"{name}: not in the posts table (its day is not final yet?) - skipped")
            continue
        i = hit[0]
        base = str(out.at[i, "label_version"])
        if base != str(entry["version"]):
            log.append(f"{name}: now labelled {base}, the correction is for {entry['version']} - skipped")
            continue
        before = out.loc[i, list(changes)].to_dict()
        for f, v in changes.items():
            out.at[i, f] = int(bool(v)) if f in FLAGS else (float(v) if f == "sentiment" else v)
        if "primary_topic" in changes:
            out.at[i, "topics"] = changes["primary_topic"]
        if int(out.at[i, "is_economic"]) == 1 and out.at[i, "primary_topic"] == "non_economic":
            raise ValueError(f"{name}: an economic post needs an economic topic")
        if int(out.at[i, "is_economic"]) == 0 and out.at[i, "primary_topic"] != "non_economic":
            raise ValueError(f"{name}: a post that is not economic takes the topic non_economic")
        model = str(out.at[i, "label_model"])
        if not model.endswith(MANUAL):
            out.at[i, "label_model"] = model + MANUAL
        touched.append(i)
        days.add(str(out.at[i, "date_local"])[:10])
        changed = {f: (before[f], changes[f]) for f in changes if str(before[f]) != str(changes[f])}
        log.append(f"{name}: " + (", ".join(f"{f} {a} -> {b}" for f, (a, b) in changed.items())
                                  if changed else "already corrected"))
    if touched:
        flags = ledger_rows(out.loc[touched])                   # nonad, econ, tone from the new labels
        if (flags.loc[touched, "is_ad"].astype(int) != out.loc[touched, "is_ad"].astype(int)).any():
            log.append("note: a post the channel marks as advertising stays an ad")
        for c in ("is_ad", "ad_marker", "nonad", "econ"):
            out.loc[touched, c] = flags.loc[touched, c].astype(int).to_numpy()
        tone = pd.to_numeric(flags.loc[touched, "tone"], errors="coerce").astype(float)
        out["tone"] = pd.to_numeric(out["tone"], errors="coerce").astype(float)
        out.loc[touched, "tone"] = tone.to_numpy()
        out["tone"] = out["tone"].astype(ledger["tone"].dtype if str(ledger["tone"].dtype) == "Int64" else float)
    return out, days, log


def recompute_rows(indices, ledger, days):
    """The published index rows containing one of `days`, counted again; other rows untouched."""
    if not days or indices.empty:
        return indices, []
    posts = ledger.copy()
    posts["day"] = pd.to_datetime(posts["date_local"].astype(str).str[:10]).dt.date
    posts["tone"] = pd.to_numeric(posts["tone"], errors="coerce")
    wanted = {pd.Timestamp(d).date() for d in days}
    out, log = indices.copy(), []
    for i, r in indices.iterrows():
        start, end = pd.Timestamp(str(r["start"])).date(), pd.Timestamp(str(r["end"])).date()
        if r["period_type"] not in PERIOD_TYPES or not any(start <= d <= end for d in wanted):
            continue
        sel = posts[(posts["day"] >= start) & (posts["day"] <= end)]
        new = index_row(r["period_type"], str(r["period"]), start, end, sel, [])
        new["note"] = r["note"]                                  # which channels were missing stays as it was
        for c in INDEX_COLS:
            out.at[i, c] = new[c]
        log.append(f"{r['period_type']} {r['period']}: EAI {r['EAI']} -> {new['EAI']}, ESI {r['ESI']} -> {new['ESI']}")
    return out, log


def main() -> int:
    ledger, indices = load_ledger(), load_indices()
    print(f"--- Hand corrections: {len(CORRECTIONS)} entries, {len(ledger)} posts ---")
    try:
        fixed, days, log = apply_corrections(ledger)
    except ValueError as e:
        print(f"::error::corrections.py: {e}")
        return 1
    print("\n".join(log) or "nothing to apply")
    new_indices, rows = recompute_rows(indices, fixed, days)
    print("\n".join(rows) or "no published index row contains a corrected day")
    write_ledger(fixed[LEDGER_COLS])
    write_csv(new_indices[INDEX_COLS], INDICES_CSV)
    try:
        from excel_exporter import export_results
        export_results(new_indices, fixed, len(load_pending()))
    except Exception as e:                                       # noqa: BLE001 - the tables are written
        print(f"::warning::workbook not refreshed ({type(e).__name__})")
    with open("correct_report.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(log + rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
