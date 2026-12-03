"""The board widget: its HTML within Telegram's limits, its data within 1 KB, and one message per
person that the bot updates in place every morning (a new one only when it is gone)."""
import json
import zlib
from datetime import date

import pytest

from test_auth import fresh_db, index  # noqa: F401

board = index.board


@pytest.mark.parametrize("role", ["analyst", "leader"])
@pytest.mark.parametrize("lang", ["uz", "ru", "en"])
def test_html_fits_and_has_no_global_ids(role, lang):
    page = board.html(role, lang)
    raw = page.encode()
    assert len(raw) <= board.HTML_LIMIT and len(zlib.compress(raw, 9)) <= board.HTML_ZIPPED_LIMIT
    labels = json.loads(page.split("var L=", 1)[1].split(",$=", 1)[0])
    assert labels["tabs"] == board.LABELS[lang]["tabs"]
    script = page.split("<script>", 1)[1]
    assert "TelegramWidget.chatData" in script and "chatDataChanged" in script
    assert "getElementById" in script                  # the widget runtime has no id globals
    assert "100vh" not in page and "overflow:auto" not in page and "body{margin:0;" in page
    assert "background:#" not in page.split("body{", 1)[1].split("}", 1)[0]   # the bubble keeps its own colour


def fake_q(tables):
    """indices rows per period type, newest first, as the analyst query asks for them."""
    def q(sql, params=(), one=False):
        kind = params[0]
        rows = tables.get(kind, [])
        if "max(start_date)" in sql:
            return {"s": rows[0]["start_date"] if rows else None}
        return rows[:params[1]]
    return q


def rows(kind, starts, esi):
    return [{"start_date": s, "eai": 20 + i, "esi": v} for i, (s, v) in enumerate(zip(starts, esi))]


def test_analyst_data_three_periods_with_gaps():
    days = [date(2026, 12, 1), date(2026, 11, 30), date(2026, 11, 28)]
    weeks = [date(2026, 11, 23), date(2026, 11, 16)]
    months = [date(2026, 11, 1), date(2026, 10, 1)]
    q = fake_q({"kun": rows("kun", days, [31.5, -10.3, 44.7]), "hafta": rows("hafta", weeks, [38.2, 50.1]),
                "oy": rows("oy", months, [40.1, 41.9])})
    data = board.analyst_data(q, "uz")
    assert len(data.encode()) <= board.DATA_LIMIT
    d = json.loads(data)["d"]
    assert [x["p"] for x in d] == ["1-dekabr", "23–29-noyabr", "Noyabr"]
    assert d[0]["s"] == 31.5 and d[0]["ds"] == 41.8 and d[0]["de"] == -1.0        # vs 30 Nov
    assert d[0]["x"] == ["25", "26", "27", "28", "29", "30", "1"]
    assert d[0]["b"] == [None, None, None, 44.7, None, -10.3, 31.5]                  # 29 Nov and earlier: gaps
    assert d[1]["x"][-1] == "23.11" and d[1]["ds"] == -11.9
    assert d[2]["x"][-2:] == ["okt", "noy"] and d[2]["ds"] == -1.8
    assert board.analyst_data(fake_q({}), "uz") is None


def test_period_helpers():
    assert board.previous("oy", date(2026, 1, 1)) == date(2025, 12, 1)
    assert board.end_of("oy", date(2026, 2, 1)) == date(2026, 2, 28)
    assert board.label("hafta", date(2026, 11, 30), "ru") == "30 ноября – 6 декабря"
    assert board.label("oy", date(2026, 11, 1), "en") == "November"


@pytest.fixture
def tg_log(fresh_db, monkeypatch):  # noqa: F811
    index.ensure_schema()
    log = {"calls": [], "refuse": set(), "mid": 500}

    def fake(method, params=None, files=None, timeout=30):
        log["calls"].append((method, params or {}))
        if method in log["refuse"]:
            raise index.botsetup.TgError("Bad Request: message to edit not found")
        if method == "sendWidget":
            log["mid"] += 1
            return {"message_id": log["mid"]}
        return True

    monkeypatch.setattr(index, "tg", fake)
    return log


DATA = json.dumps({"d": [{"p": "1-dekabr", "e": 26.0, "de": 6.7, "s": 31.5, "ds": 41.8, "b": [1] * 7, "x": ["1"] * 7}]})


def test_one_board_updated_in_place(tg_log):
    methods = lambda: [m for m, _ in tg_log["calls"]]
    assert index.update_board(1000, "analyst", "uz", DATA)
    assert methods() == ["sendWidget", "pinChatMessage"]
    sent = tg_log["calls"][0][1]
    assert sent["chat_data"] == DATA and sent["height"] == board.HEIGHT["analyst"] and sent["disable_notification"]
    assert "TelegramWidget" in sent["html"]
    row = index.bot.user_row(index.q, 1000)
    assert row["board_mid"] == 501 and row["board_key"] == "analyst:uz"

    tg_log["calls"].clear()                          # the next morning: the same message, new numbers
    assert index.update_board(1000, "analyst", "uz", DATA)
    assert tg_log["calls"] == [("editMessageWidgetData", {"chat_id": 1000, "message_id": 501, "chat_data": DATA})]

    tg_log["calls"].clear()                          # deleted by the user: a new one, the old pin let go
    tg_log["refuse"].add("editMessageWidgetData")
    assert index.update_board(1000, "analyst", "uz", DATA)
    assert methods() == ["editMessageWidgetData", "sendWidget", "unpinChatMessage", "pinChatMessage"]
    assert index.bot.user_row(index.q, 1000)["board_mid"] == 502

    tg_log["calls"].clear()                          # another language: another widget (its labels are built in)
    tg_log["refuse"].clear()
    assert index.update_board(1000, "analyst", "ru", DATA)
    assert methods()[0] == "sendWidget" and index.bot.user_row(index.q, 1000)["board_key"] == "analyst:ru"


def test_no_board_without_data_or_when_refused(tg_log):
    assert not index.update_board(1000, "analyst", "uz", None) and tg_log["calls"] == []
    tg_log["refuse"].add("sendWidget")
    assert not index.update_board(1000, "analyst", "uz", DATA)
    assert index.bot.user_row(index.q, 1000) is None or index.bot.user_row(index.q, 1000)["board_mid"] is None
    assert not index.update_board(1000, "analyst", "uz", "x" * 1100)          # over 1 KB: not sent


def test_widgets_not_allowed_pauses_for_a_day(tg_log, monkeypatch):
    def refuse(method, params=None, files=None, timeout=30):
        tg_log["calls"].append((method, params))
        raise index.botsetup.TgError("Bad Request: INPUT_MEDIA_WIDGET_NOT_ALLOWED")
    monkeypatch.setattr(index, "tg", refuse)
    monkeypatch.setattr(index, "_WIDGET_OFF_UNTIL", 0.0)
    assert not index.update_board(1000, "analyst", "uz", DATA)
    assert not index.update_board(1001, "analyst", "uz", DATA)
    assert [m for m, _ in tg_log["calls"]] == ["sendWidget"]          # asked once, not for every person
    assert index._WIDGET_OFF_UNTIL - index.time.time() > 86000
