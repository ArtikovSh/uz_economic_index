"""The admin's Excel file (_excel.py): what is in it, who gets it, and how: a browser saves it, in Telegram the
bot sends it to the chat."""
import io
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, time, timedelta
from pathlib import Path

import openpyxl
import pytest

import test_web
from test_auth import DATA_TABLES, OWNER, REPO_API, U, call, fresh_db, index, server  # noqa: F401
from test_web import person, sent, sign_in, web_on  # noqa: F401

excel = index.excel
ALL = {"from": "2026-04-20", "to": "2026-05-03"}
HEAD = "Stavka 13% ga tushdi"
TEXT = (f"**{HEAD}**\n\nMarkaziy bank [qarori](https://cbu.uz/x) e'lon qilindi.\n\nKeyingi yig'ilish iyunda."
        "\n\n👉 @daryo")
POSTS = [  # channel, id, UTC time, topics, sentiment, economic, ad, foreign, digest, headline, text
    ("@daryo", 1, "2026-04-30 19:30+00", ["central_bank", "trade"], .6, True, False, False, False, HEAD, TEXT),
    ("@daryo", 2, "2026-05-01 10:00+00", ["trade"], -.6, True, False, False, False, None, "=1+1 eksport\nIkkinchi qator"),
    ("@kunuzofficial", 3, "2026-05-01 10:00+00", ["trade"], .1, True, False, False, False, "Import", "Import\nO'zgarmadi"),
    ("@kunuzofficial", 4, "2026-05-01 10:00+00", ["trade"], .9, True, True, False, False, "Reklama", "Reklama matni"),
    ("@spotuz", 5, "2026-05-01 10:00+00", ["trade"], .9, True, False, True, False, "Xorij", "Xorijiy xabar"),
    ("@daryo", 6, "2026-05-01 10:00+00", ["trade"], .9, True, False, False, True, "Dayjest", "Dayjest matni"),
    ("@daryo", 7, "2026-05-02 10:00+00", ["fiscal"], -.6, True, False, False, False, "Soliq", "Soliq\n" + "x" * 40000),
    ("@daryo", 8, "2026-05-04 10:00+00", ["trade"], .9, True, False, False, False, "Ochiq kun", "Kun hali yakunlanmagan"),
    ("@spotuz", 9, "2026-05-01 11:00+00", ["non_economic"], .9, False, False, False, False, "Ob-havo", "Ob-havo\nIssiq"),
]
PERIODS = [  # type, name, start, end, days, expected, posts, nonad, econ, pos, neu, neg, eai, esi
    ("kun", "2026-04-22", "2026-04-22", "2026-04-22", 1, 1, 10, 8, 2, 1, 0, 1, 25.0, 0.0),
    ("kun", "2026-05-01", "2026-05-01", "2026-05-01", 1, 1, 6, 5, 3, 1, 1, 1, 60.0, 0.0),
    ("kun", "2026-05-02", "2026-05-02", "2026-05-02", 1, 1, 1, 1, 1, 0, 0, 1, 100.0, -100.0),
    ("hafta", "2026-W17", "2026-04-20", "2026-04-26", 1, 7, 10, 8, 2, 1, 0, 1, 25.0, 0.0),
    ("hafta", "2026-W18", "2026-04-27", "2026-05-03", 2, 7, 7, 6, 4, 1, 1, 2, 66.7, -25.0),
    ("oy", "2026-04", "2026-04-01", "2026-04-30", 1, 30, 10, 8, 2, 1, 0, 1, 25.0, 0.0),
]


@pytest.fixture(autouse=True)
def archive(web_on):  # noqa: F811 (after it: it clears the sign-in tables)
    index.q(DATA_TABLES)
    index.q((Path(REPO_API).parents[1] / "db/schema.sql").read_text(encoding="utf-8"), None)
    index.ensure_schema()
    for ch, mid, at, topics, tone, econ, ad, foreign, digest, head, text in POSTS:
        index.q("insert into messages values (%s,%s,%s,%s,%s,%s)", (ch, mid, at, mid * 100, mid, text))
        index.q("""insert into labels (channel, message_id, primary_topic, topics, sentiment, is_economic, is_ad, is_foreign,
                                       is_digest, headline) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (ch, mid, topics[0], topics, tone, econ, ad, foreign, digest, head))
    for row in PERIODS:
        index.q(f"""insert into indices (period_type, period, start_date, end_date, days, days_expected, posts, nonad, econ,
                                         pos, neu, neg, eai, esi) values ({','.join(['%s'] * len(row))})""", row)
    yield
    index.q(DATA_TABLES)
    index._STATS = (None, None)


def book(data):
    wb = openpyxl.load_workbook(io.BytesIO(data))
    return {ws.title: [[c.value for c in row] for row in ws.iter_rows()] for ws in wb}, wb


def made(**body):
    r = index.excel_file({**ALL, "lang": "uz", **body})
    assert r["ok"], r
    return r


def download(server, cookie, body):
    req = urllib.request.Request(server + "?action=excel", data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "X-ESM-Web": "1", "Cookie": f"esm_session={cookie}", "User-Agent": test_web.CHROME})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, json.loads(e.read())


# ------------------------------------------------------------- the file ----
def test_the_tables_hold_the_published_figures():
    t, _ = book(made()["file"])
    assert list(t) == ["Kunlik", "Haftalik", "Oylik", "Mavzular", "Xabarlar", "Butun baza"]    # no closed quarter: no sheet
    assert t["Kunlik"][0] == ["Sana", "Hafta kuni", "Jami xabarlar", "Reklama emas", "Iqtisodiy", "Ijobiy", "Neytral",
                              "Salbiy", "EAI, %", "ESI", "Kanallar"]
    assert t["Kunlik"][1:] == [[datetime(2026, 4, 22), "chorshanba", 10, 8, 2, 1, 0, 1, 25, 0, 0],
                               [datetime(2026, 5, 1), "juma", 6, 5, 3, 1, 1, 1, 60, 0, 3],
                               [datetime(2026, 5, 2), "shanba", 1, 1, 1, 0, 0, 1, 100, -100, 1]]
    assert t["Haftalik"][0][:5] + t["Haftalik"][0][-2:] == ["Davr", "Boshlanish", "Tugash", "Kunlar", "Kunlar (jami)",
                                                            "EAI farqi", "ESI farqi"]
    week = t["Haftalik"][2]
    assert week[:5] == ["18-hafta (27.04–03.05.2026)", datetime(2026, 4, 27), datetime(2026, 5, 3), 2, 7]
    assert week[-4:] == [66.7, -25, 41.7, -25] and t["Haftalik"][1][-2:] == [None, None]     # nothing before the first
    # a post counts in each of its topics, and splits its share of ESI between them: the shares add up to ESI
    assert t["Mavzular"][1:] == [[datetime(2026, 5, 1), "Tashqi savdo", 3, 1, 1, 1, 0, pytest.approx(100 * (.5 - 1) / 3)],
                                 [datetime(2026, 5, 1), "Markaziy bank", 1, 1, 0, 0, 100, pytest.approx(100 * .5 / 3)],
                                 [datetime(2026, 5, 2), "Byudjet va soliq", 1, 0, 0, 1, -100, -100]]


def test_the_posts_are_the_counted_ones_of_closed_days_in_plain_words():
    r = made()
    t, wb = book(r["file"])
    assert r["caption"] == "<b>20-aprel – 3-may 2026</b>\nIqtisodiy xabarlar: 4\nButun baza: 8"
    assert t["Xabarlar"][0] == ["Sana", "Vaqt", "Kanal", "Sarlavha", "Matn", "Mavzu", "Ohang", "Ko‘rishlar", "Forwardlar", "Havola"]
    rows = t["Xabarlar"][1:]
    assert [r[-1].rsplit("/", 1)[1] for r in rows] == ["1", "2", "3", "7"]    # no ad, foreign news, digest or open day
    assert rows[0] == [datetime(2026, 5, 1), time(0, 30), "@daryo", HEAD,                    # Tashkent time
                       "Markaziy bank qarori e'lon qilindi.\nKeyingi yig'ilish iyunda.", "Markaziy bank, Tashqi savdo",
                       "ijobiy", 100, 1, "https://t.me/daryo/1"]
    assert rows[1][3:7] == ["=1+1 eksport", "Ikkinchi qator", "Tashqi savdo", "salbiy"] and rows[2][6] == "neytral"
    ws = wb["Xabarlar"]
    assert ws["D3"].data_type == "s"                              # a text, not a formula
    assert len(rows[3][4]) == excel.CELL_MAX                      # Excel keeps no more in a cell
    assert ws["J2"].hyperlink.target == "https://t.me/daryo/1"
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:J5"


def test_the_full_base_has_every_post_and_why_it_is_not_counted():
    """As in the Google Sheet: ads, digests, foreign and other posts too; the economic ones keep their own sheet."""
    t, _ = book(made()["file"])
    head, *rows = t["Butun baza"]
    assert head == ["Sana", "Vaqt", "Kanal", "Sarlavha", "Matn", "Mavzu", "Ohang", "Indeksda", "Sabab", "Ko‘rishlar",
                    "Forwardlar", "Havola"]
    assert {r[-1].rsplit("/", 1)[1]: r[6:9] for r in rows} == {
        "1": ["ijobiy", "ha", None], "2": ["salbiy", "ha", None], "3": ["neytral", "ha", None], "7": ["salbiy", "ha", None],
        "4": [None, "yo‘q", "reklama"], "5": [None, "yo‘q", "xorijiy"], "6": [None, "yo‘q", "dayjest"],
        "9": [None, "yo‘q", "iqtisodiy emas"]}                                        # and nothing of a day still open
    assert rows[0][:7] + rows[0][9:] == t["Xabarlar"][1]                              # the same post, the same words
    assert [r for r in rows if r[-1].endswith("/9")][0][3:6] == ["Ob-havo", "Issiq", "Iqtisodiy emas"]
    assert [r[:2] for r in rows] == sorted(r[:2] for r in rows)


def test_the_full_base_comes_with_periods_up_to_three_months():
    first = datetime(2026, 4, 22)
    for days, there in ((excel.BASE_DAYS, True), (excel.BASE_DAYS + 1, False)):
        r = made(**{"from": f"{first:%Y-%m-%d}", "to": f"{first + timedelta(days=days - 1):%Y-%m-%d}"})
        assert ("Butun baza" in book(r["file"])[0]) == there == ("Butun baza" in r["caption"])
    script = (Path(REPO_API).parents[1] / "app/public/js/excel.js").read_text(encoding="utf-8")
    assert int(re.search(r"BASE_DAYS = (\d+);", script)[1]) == excel.BASE_DAYS        # what the window tells is so


def test_a_period_is_there_only_when_all_its_days_were_chosen():
    t, _ = book(made(**{"from": "2026-05-02", "to": "2026-05-02"})["file"])
    assert list(t) == ["Kunlik", "Mavzular", "Xabarlar", "Butun baza"] and len(t["Kunlik"]) == 2
    t, _ = book(made(**{"from": "2026-05-03", "to": "2026-04-27"})["file"])     # the ends may come in any order
    assert [r[0] for r in t["Haftalik"][1:]] == ["18-hafta (27.04–03.05.2026)"] and t["Haftalik"][1][-2:] == [41.7, -25]
    assert "Oylik" not in t
    t, _ = book(made(**{"from": "2026-04-22", "to": "2026-05-02"})["file"])     # every day that has data
    assert len(t["Haftalik"]) == 3 and [r[0] for r in t["Oylik"][1:]] == ["Aprel 2026"]    # April's only day is among them


def test_links_beyond_what_excel_allows_stay_as_text(monkeypatch):
    monkeypatch.setattr(excel, "LINKS_MAX", 1)
    t, wb = book(made()["file"])
    assert wb["Xabarlar"]["J2"].hyperlink and not wb["Xabarlar"]["J3"].hyperlink
    assert t["Xabarlar"][2][-1] == "https://t.me/daryo/2"


def test_three_languages():
    keys = {lang: (set(w), set(w["sheets"]), len(w["months"])) for lang, w in excel.WORDS.items()}
    assert set(keys) == set(excel.LANGS) and keys["uz"] == keys["ru"] == keys["en"]
    tables = (excel.DAY_COLS, excel.PERIOD_COLS, excel.TOPIC_COLS, excel.BASE_COLS)
    assert all(c in excel.WORDS["uz"] and c in excel.COLS for cols in tables for c in cols)
    ru, _ = book(made(lang="ru")["file"])
    assert list(ru) == ["По дням", "По неделям", "По месяцам", "Темы", "Новости", "Вся база"]
    assert ru["По дням"][2][1] == "пятница" and ru["По месяцам"][1][0] == "Апрель 2026"
    assert ru["По неделям"][2][0] == "18-я неделя (27.04–03.05.2026)"
    assert ru["Новости"][1][5:7] == ["Центральный банк, Внешняя торговля", "позитив"]
    assert ru["Вся база"][-2][5:9] == ["Не экономика", None, "нет", "не экономическая"]
    en, _ = book(made(lang="en")["file"])
    assert list(en) == ["Daily", "Weekly", "Monthly", "Topics", "News", "Full base"]
    assert en["Weekly"][2][0] == "Week 18 (27.04–03.05.2026)"
    assert list(book(made(lang="xx")["file"])[0])[0] == "Kunlik"


# ------------------------------------------------------- who and how -------
def test_a_browser_saves_the_file(server):
    person(server, 210, "admin")
    code, head, data = download(server, sign_in(server, 210), {**ALL, "lang": "uz"})
    assert code == 200 and head["Content-Type"] == index.EXCEL_TYPE and head["Cache-Control"] == "no-store"
    assert head["Content-Disposition"] == 'attachment; filename="Sentiment_Monitor_2026-04-20_2026-05-03.xlsx"'
    assert int(head["Content-Length"]) == len(data) and list(book(data)[0])[0] == "Kunlik"


def test_in_telegram_the_bot_sends_it(server, monkeypatch):
    asked = []
    monkeypatch.setattr(index, "tg", lambda method, params=None, files=None, timeout=30: asked.append((method, params, files)) or {})
    assert call(server, U(OWNER), "excel", {**ALL, "lang": "ru"}) == (200, {"ok": True})
    (method, params, files), = asked
    name, data, kind = files["document"]
    assert method == "sendDocument" and params["chat_id"] == OWNER
    assert params["caption"] == "<b>20 апреля – 3 мая 2026</b>\nЭкономические новости: 4\nВся база: 8"
    assert name == "Sentiment_Monitor_2026-04-20_2026-05-03.xlsx" and kind == index.EXCEL_TYPE and "Новости" in book(data)[0]
    monkeypatch.setattr(index, "BOT_FILE_MAX", 100)               # Telegram takes no larger file from a bot
    assert call(server, U(OWNER), "excel", ALL) == (413, {"ok": False, "error": "excel_big"}) and len(asked) == 1


def test_the_bot_could_not_send_it(server, monkeypatch):
    def refuse(method, params=None, files=None, timeout=30):      # the person never pressed START
        raise index.botsetup.TgError("Bad Request: chat not found")
    monkeypatch.setattr(index, "tg", refuse)
    assert call(server, U(OWNER), "excel", ALL) == (502, {"ok": False, "error": "excel_send"})


def test_only_an_admin_gets_it(server):
    for uid, role in ((211, "economist"), (212, "leader")):
        person(server, uid, role)
        assert call(server, U(uid), "excel", ALL) == (403, {"ok": False, "error": "forbidden"})
        assert download(server, sign_in(server, uid), ALL)[0] == 403
    assert call(server, U(213), "excel", ALL)[0] == 403           # nobody let this person in
    assert download(server, "x" * 40, ALL)[0] == 401
    assert call(server, U(OWNER), "view", {"role": "economist"})[0] == 200
    assert call(server, U(OWNER), "excel", ALL)[0] == 403         # in an economist's view: as an economist


def test_wrong_days_and_a_busy_server(server, monkeypatch):
    for body in ({}, {"from": "2026-05-01"}, {"from": "kecha", "to": "2026-05-01"}):
        assert call(server, U(OWNER), "excel", body) == (400, {"ok": False, "error": "bad_input"})
    assert call(server, U(OWNER), "excel", {"from": "2025-01-01", "to": "2025-02-01"}) == (404, {"ok": False, "error": "no_data"})
    monkeypatch.setattr(index, "EXCEL_WAIT", 0)
    with index._EXCEL_LOCK:                                       # another admin's file is being made
        assert call(server, U(OWNER), "excel", ALL) == (503, {"ok": False, "error": "busy"})
    assert made()["ok"]                                           # and the turn is free again
