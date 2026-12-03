"""Bot notices: one labelled fact per line (never "a · b · c"); the browser "not me" button turns off."""
import re
from datetime import datetime, timedelta, timezone

import pytest

from test_auth import fresh_db, index  # noqa: F401

DOTTED = re.compile(r"[^\s<>]+ · [^\s<>]+ · ")          # "a · b · c": fields glued into one line


@pytest.fixture
def tg_log(fresh_db, monkeypatch):  # noqa: F811
    """Fake Telegram for the methods other than sendMessage (those land in fresh_db)."""
    index.ensure_schema()
    log = []
    monkeypatch.setattr(index, "tg", lambda method, params=None, files=None, timeout=30: log.append((method, params)) or {})
    return log


REQ = {"full_name": "Ali Valiyev", "organization": "Monetar siyosat departamenti", "tg_username": "a_valiyev",
       "reason": "access", "message": None}


def test_new_request_one_field_a_line(fresh_db, tg_log):
    index.notify_new_request(REQ)
    chat, text, kw = fresh_db[-1]
    assert chat == int(index.ADMIN_ID) and text.split("\n") == [
        "<b>Yangi murojaat</b>", "Ism-familiya: Ali Valiyev", "Departament: Monetar siyosat departamenti",
        "Telegram: @a_valiyev", "Sabab: Kirish olish"]
    assert kw["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"].endswith("?screen=requests")


def test_browser_code_and_sign_in_notice(fresh_db, tg_log):
    index.web_send_code(1000, "482913")
    assert "<code>482913</code>" in fresh_db[-1][1]
    index.web_notice(1000, "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36")
    chat, text, kw = fresh_db[-1]
    lines = text.split("\n")
    assert lines[0] == "<b>Brauzerdan tizimga kirildi</b>" and lines[1].startswith(
        "Vaqt: " + (datetime.now(timezone.utc) + timedelta(hours=5)).strftime("%d.%m.%Y")) and lines[2].startswith("Qurilma: ")
    assert kw["reply_markup"]["inline_keyboard"][0][0] == {"text": "Bu men emasman", "style": "danger",
                                                            "callback_data": "web:off"}


def test_not_me_turns_the_button_off(fresh_db, tg_log, monkeypatch):
    monkeypatch.setattr(index, "answer_cb", lambda *a, **k: None)
    index.handle_update({"callback_query": {"id": "1", "data": "web:off", "from": {"id": 1000, "first_name": "O"},
                                            "message": {"message_id": 77, "chat": {"id": 1000}}}})
    method, params = [c for c in tg_log if c[0] == "editMessageReplyMarkup"][-1]
    assert params["message_id"] == 77 and params["reply_markup"]["inline_keyboard"] == [
        [{"text": "Bu men emasman", "disabled": {}}]]
    assert "brauzer seanslari yopildi" in fresh_db[-1][1]


@pytest.mark.parametrize("lang", ["uz", "ru", "en"])
def test_summaries_do_not_glue_fields_with_dots(lang):
    bot = index.bot
    day = {"kind": "kun", "period": "2026-12-01", "start": "2026-12-01", "end": "2026-12-01", "eai": 26.0, "esi": 31.5,
           "d_eai": 6.7, "d_esi": 41.8, "nonad": 488, "econ": 127, "channels": 18, "channels_total": 20,
           "days": 1, "days_expected": 1, "series": [],
           "topics": [{"t": "business", "n": 38, "p": 25, "g": 6, "wp": 20.0, "wg": 4.0}]}
    acc = {"login": "a.karimov", "role": "analyst", "expires_at": datetime(2026, 12, 31)}
    texts = [bot.caption(day, lang), bot.caption({**day, "kind": "hafta", "end": "2026-12-07"}, lang),
             bot.facts_text("x", bot.request_facts(REQ, lang)), bot.activated_text(acc, lang), bot.tr(lang, "pick")]
    for t in texts:
        assert not DOTTED.search(t), t
    assert "\n" in bot.tr(lang, "econ_day") and "\n" in bot.tr(lang, "login_role")
