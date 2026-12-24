"""Bot notices: one labelled fact per line (never "a · b · c"); the button that closes the browser turns off."""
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
        "Telegram: @a_valiyev", "Sabab: Ruxsat olish"]
    assert kw["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"].endswith("?screen=requests")


def test_browser_question_and_sign_in_notice(fresh_db, tg_log, monkeypatch):
    edits = []
    monkeypatch.setattr(index, "WEB_LOGIN", True)
    monkeypatch.setattr(index, "answer_cb", lambda *a, **k: None)
    monkeypatch.setattr(index, "edit", lambda chat, mid, text, kb=None: edits.append((text, kb)))
    r = index.web.begin(index.q, "1.2.3.4", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36")
    today = (datetime.now(timezone.utc) + timedelta(hours=5)).strftime("%d.%m.%Y")
    index.handle_update({"message": {"chat": {"id": 1000, "type": "private"}, "from": {"id": 1000, "first_name": "O"},
                                     "text": f"/start web-{r['link']}"}})
    chat, text, kw = fresh_db[-1]
    lines = text.split("\n")
    assert lines[:2] == ["<b>Brauzerdan kirish</b>", "Qurilma: Chrome / Windows"] and lines[2].startswith("Vaqt: " + today)
    *numbers, no = [b for row in kw["reply_markup"]["inline_keyboard"] for b in row]
    assert no["text"] == "Bu men emasman" and no["style"] == "danger" and len(numbers) == 3
    index.handle_update({"callback_query": {"id": "1", "data": next(b["callback_data"] for b in numbers if b["text"] == str(r["number"])),
                                            "from": {"id": 1000, "first_name": "O"},
                                            "message": {"message_id": 5, "chat": {"id": 1000}}}})
    text, kb = edits[-1]
    assert text.split("\n")[:2] == ["<b>Brauzerdan kirdingiz</b>", "Qurilma: Chrome / Windows"]
    assert kb["inline_keyboard"] == [[{"text": "Brauzerdan chiqish", "callback_data": "web:off"}]]


def test_closing_the_browser_turns_the_button_off(fresh_db, tg_log, monkeypatch):
    monkeypatch.setattr(index, "answer_cb", lambda *a, **k: None)
    index.handle_update({"callback_query": {"id": "1", "data": "web:off", "from": {"id": 1000, "first_name": "O"},
                                            "message": {"message_id": 77, "chat": {"id": 1000}}}})
    method, params = [c for c in tg_log if c[0] == "editMessageReplyMarkup"][-1]
    assert params["message_id"] == 77 and params["reply_markup"]["inline_keyboard"] == [
        [{"text": "Brauzerdan chiqish", "disabled": {}}]]
    assert "brauzer seanslari yopildi" in fresh_db[-1][1]


@pytest.mark.parametrize("lang", ["uz", "ru", "en"])
def test_summaries_do_not_glue_fields_with_dots(lang):
    bot = index.bot
    day = {"kind": "kun", "period": "2026-12-01", "start": "2026-12-01", "end": "2026-12-01", "eai": 26.0, "esi": 31.5,
           "d_eai": 6.7, "d_esi": 41.8, "nonad": 488, "econ": 127, "channels": 18, "channels_total": 20,
           "days": 1, "days_expected": 1, "series": [],
           "topics": [{"t": "business", "n": 38, "p": 25, "g": 6, "wp": 20.0, "wg": 4.0}]}
    acc = {"login": "a.karimov", "role": "economist", "expires_at": datetime(2026, 12, 31)}
    texts = [bot.caption(day, lang), bot.caption({**day, "kind": "hafta", "end": "2026-12-07"}, lang),
             bot.facts_text("x", bot.request_facts(REQ, lang)), bot.activated_text(acc, lang), bot.tr(lang, "pick")]
    for t in texts:
        assert not DOTTED.search(t), t
    assert "\n" in bot.tr(lang, "econ_day") and "\n" in bot.tr(lang, "login_role")


@pytest.mark.parametrize("lang", ["uz", "ru", "en"])
def test_my_account_one_fact_a_line(lang):
    acc = {"login": "a.karimov", "role": "economist", "password_hash": "x", "expires_at": datetime(2026, 12, 31)}
    title_language_and_summary = 3
    for account, own in ((acc, 3), ({**acc, "password_hash": ""}, 2), ({"owner": True}, 1)):    # login, role, term; no login; the owner
        lines = index.bot.me_text(account, True, lang).split("\n")
        assert len(lines) == title_language_and_summary + own and not any(" · " in x for x in lines), lines
