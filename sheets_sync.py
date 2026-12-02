"""Mirror readable report tables to Google Sheets; --full rebuilds every managed tab.

Normal runs append missing keys, and in "Xabarlar" bring the views and forwards of recent posts
up to date (the daily run refreshes the day before yesterday). Changed headers trigger a rebuild. Credentials
are GOOGLE_SERVICE_ACCOUNT_JSON and GSHEET_ID; missing credentials make this a no-op.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import pandas as pd

from config import TZ_OFFSET_HOURS, LLM_LABEL_VERSION
from report_tables import build_tables
from store import load_ledger, load_indices, load_pending

SA_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
SHEET_ID = os.getenv("GSHEET_ID", "").strip()
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
LEGACY_TABS = ["Indekslar", "Kunlik indeks", "Oylik indeks"]
CHUNK = 2000
# Google allows one account 60 write requests a minute. A full rebuild of ~137k posts is ~70
# appends, so it hits the limit: a refused request (429) waits a minute and is sent again.
QUOTA_WAIT = 65
RETRIES = 5
KEYS = {"Kunlik": ["Sana"], "Haftalik": ["Davr"], "Oylik": ["Davr"],
        "Choraklik": ["Davr"], "Yillik": ["Davr"], "Mavzular": ["Sana", "Mavzu"],
        "Xabarlar": ["Havola"]}


def _call(fn, *args, idempotent=True, **kwargs):
    """One Sheets request. A quota refusal (429: nothing was written) waits and is sent again;
    a server error (5xx) is retried only for requests that are safe to repeat — an append that
    failed half-way could otherwise add its rows twice."""
    from gspread.exceptions import APIError

    for attempt in range(RETRIES + 1):
        try:
            return fn(*args, **kwargs)
        except APIError as e:
            code = getattr(e, "code", 0) or 0
            again = code == 429 or (idempotent and code >= 500)
            if not again or attempt == RETRIES:
                raise
            print(f"  Google Sheets answered {code}; waiting {QUOTA_WAIT} s, then sending it again")
            time.sleep(QUOTA_WAIT)


def _rows(frame):
    return [["" if pd.isna(value) else value for value in row]
            for row in frame.itertuples(index=False, name=None)]


def _missing(ws, rows, key_cols):
    from gspread.utils import rowcol_to_a1

    # One request for all key columns; tuple keys cannot collide on a delimiter.
    first, last = min(key_cols), max(key_cols)
    key_range = f"{rowcol_to_a1(2, first)}:{rowcol_to_a1(1, last)[:-1]}"
    present = {tuple(str(row[c - first]) if c - first < len(row) else "" for c in key_cols)
               for row in _call(ws.get, key_range)}
    new = []
    for row in rows:
        key = tuple(str(row[c - 1]) for c in key_cols)
        if key not in present:
            new.append(row)
            present.add(key)
    return new


def _format_requests(ws, header, row_count, index, old_rules):
    sheet_id = ws.id
    requests = [{"updateSheetProperties": {
        "properties": {"sheetId": sheet_id, "index": index, "gridProperties": {
            "rowCount": row_count, "columnCount": len(header), "frozenRowCount": 1}},
        "fields": "index,gridProperties.rowCount,gridProperties.columnCount,gridProperties.frozenRowCount"}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                        "fields": "userEnteredFormat.textFormat.bold"}},
        {"setBasicFilter": {"filter": {"range": {"sheetId": sheet_id, "startRowIndex": 0,
                                                "endRowIndex": row_count, "endColumnIndex": len(header)}}}}]
    # Replace our rules instead of accumulating duplicates on every daily run.
    requests.extend({"deleteConditionalFormatRule": {"sheetId": sheet_id, "index": i}}
                    for i in reversed(range(old_rules)))
    for i, column in enumerate(header):
        cell_range = {"sheetId": sheet_id, "startRowIndex": 1, "startColumnIndex": i, "endColumnIndex": i + 1}
        if "EAI" in column or "ESI" in column:
            requests.append({"repeatCell": {"range": cell_range, "cell": {"userEnteredFormat": {
                "numberFormat": {"type": "NUMBER", "pattern": "0.0"}}},
                "fields": "userEnteredFormat.numberFormat"}})
        if "ESI" in column:
            for condition, rgb in (("NUMBER_GREATER", (14, 116, 144)), ("NUMBER_LESS", (194, 65, 12))):
                color = dict(zip(("red", "green", "blue"), (c / 255 for c in rgb)))
                requests.append({"addConditionalFormatRule": {"index": 0, "rule": {
                    "ranges": [cell_range], "booleanRule": {
                        "condition": {"type": condition, "values": [{"userEnteredValue": "0"}]},
                        "format": {"textFormat": {"foregroundColor": color}}}}}})
    return requests


COUNT_COLS, COUNT_DAYS = ("Ko'rishlar", "Forwardlar"), 7    # "Xabarlar": counts of the last week


def _changed_counts(ws, header, rows):
    """[(row number, [views, forwards])] of posts from the last week whose counts differ in the tab.
    Only the counts and the link columns are read (the post text would make it a large read)."""
    from gspread.utils import rowcol_to_a1

    day, views, link = header.index("Sana"), header.index(COUNT_COLS[0]), header.index("Havola")
    since = (datetime.now(timezone(timedelta(hours=TZ_OFFSET_HOURS))) - timedelta(days=COUNT_DAYS)).strftime("%Y-%m-%d")
    want = {str(r[link]): [r[views], r[views + 1]] for r in rows if str(r[day]) >= since}
    if not want:
        return []
    got = _call(ws.get, f"{rowcol_to_a1(2, views + 1)}:{rowcol_to_a1(1, link + 1)[:-1]}",
                value_render_option="UNFORMATTED_VALUE")
    out = []
    for n, row in enumerate(got, start=2):
        cells = [str(row[i]) if i < len(row) else "" for i in range(link - views + 1)]
        key = cells[-1]
        if key in want and cells[:2] != ["" if v is None else str(v) for v in want[key]]:
            out.append((n, want[key]))
    return out


def sync_tables(sh, tables, full=False):
    """Read keys once per tab, batch formatting, then write at most CHUNK rows at a time."""
    existing = {ws.title: ws for ws in _call(sh.worksheets)}
    metadata = _call(sh.fetch_sheet_metadata, params={"fields": "sheets(properties(sheetId),conditionalFormats)"})
    rule_counts = {sheet["properties"]["sheetId"]: len(sheet.get("conditionalFormats", []))
                   for sheet in metadata["sheets"]}
    requests, plans = [], []
    for index, (title, frame) in enumerate(tables.items()):
        header, rows = list(frame.columns), _rows(frame)
        ws = existing.get(title)
        created = ws is None
        if created:
            ws = _call(sh.add_worksheet, title=title, rows=max(2, len(rows) + 1), cols=len(header),
                       idempotent=False)
        rebuild = created or full or title == "Info" or _call(ws.row_values, 1) != header
        if rebuild:
            new = rows
            row_count = max(2, len(rows) + 1)
        else:
            new = _missing(ws, rows, [header.index(key) + 1 for key in KEYS[title]])
            row_count = max(ws.row_count, len(rows) + 1) + len(new)
        requests.extend(_format_requests(ws, header, row_count, index, rule_counts.get(ws.id, 0)))
        counts = _changed_counts(ws, header, rows) if title == "Xabarlar" and not rebuild else []
        plans.append((ws, header, new, rebuild, created, counts))
    # New tabs exist before deletion, so migration also works when only legacy tabs exist.
    requests.extend({"deleteSheet": {"sheetId": existing[title].id}}
                    for title in LEGACY_TABS if title in existing)
    _call(sh.batch_update, {"requests": requests}, idempotent=False)
    for ws, header, new, rebuild, created, counts in plans:
        if rebuild:
            if not created:
                _call(ws.clear)
            _call(ws.update, [header], range_name="A1", value_input_option="RAW")
        for i in range(0, len(new), CHUNK):
            _call(ws.append_rows, new[i:i + CHUNK], value_input_option="RAW", idempotent=False)
        if counts:                                   # rows already there keep their numbers
            from gspread.utils import rowcol_to_a1
            col = header.index(COUNT_COLS[0]) + 1
            _call(ws.batch_update, [{"range": f"{rowcol_to_a1(n, col)}:{rowcol_to_a1(n, col + 1)}", "values": [v]}
                                    for n, v in counts], value_input_option="RAW")
        print(f"  {ws.title}: +{len(new)} rows" + (" (rebuilt)" if rebuild else "")
              + (f", newer views in {len(counts)}" if counts else ""))


def main(full=False) -> int:
    if not SA_JSON or not SHEET_ID:
        print("GOOGLE_SERVICE_ACCOUNT_JSON / GSHEET_ID not set -> skipping Google Sheets sync.")
        return 0
    import gspread

    try:
        creds = json.loads(SA_JSON)
    except ValueError:
        print("::error::GOOGLE_SERVICE_ACCOUNT_JSON is not valid JSON — paste the whole key file.")
        return 1
    gc = gspread.service_account_from_dict(creds, scopes=SCOPES)
    try:
        sh = _call(gc.open_by_key, SHEET_ID)
    except (gspread.SpreadsheetNotFound, gspread.exceptions.APIError):
        print("::error::Cannot open the sheet: check GSHEET_ID and the service account's Editor access.")
        return 1
    print(f"--- Sync to Google Sheet '{sh.title}' ---")
    ledger, indices, pending = load_ledger(), load_indices(), load_pending()
    tables = build_tables(indices, ledger)
    now = datetime.now(timezone(timedelta(hours=TZ_OFFSET_HOURS))).strftime("%Y-%m-%d %H:%M")
    last_day = indices.loc[indices["period_type"] == "kun", "period"]
    tables["Info"] = pd.DataFrame([
        ["Oxirgi yangilanish (Toshkent)", now],
        ["Indekslar qatorlari", len(indices)],
        ["Xabarlar qatorlari", len(ledger)],
        ["Oxirgi yakunlangan kun", last_day.max() if len(last_day) else ""],
        ["Kun yakunlanishini kutayotgan xabarlar", len(pending)],
        ["Label versiyasi", LLM_LABEL_VERSION],
        ["Manba", "https://github.com/ArtikovSh/uz_economic_index"],
    ], columns=["Ko'rsatkich", "Qiymat"])
    sync_tables(sh, tables, full=full)
    print("Google Sheets sync done.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="Clear and rebuild every report tab")
    sys.exit(main(full=parser.parse_args().full))
