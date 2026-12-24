"""Signing in from a plain browser (_web.py): the page shows a QR code, a link to the bot and a number; the
person picks that number in the bot, and the waiting page gets a session cookie. No login, no password."""
import json
import re
import urllib.error
import urllib.request

import pytest

from test_auth import OWNER, U, admin_create, call, fresh_db, index, press, server, upd  # noqa: F401

CHROME = "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"


@pytest.fixture(autouse=True)
def web_on(fresh_db, monkeypatch):  # noqa: F811
    """Browser sign-in is on; what the bot edits and calls lands in `log`."""
    log = {"edits": [], "calls": []}

    def tg(method, params=None, files=None, timeout=30):
        log["calls"].append((method, params))
        return {"username": "demo_bot"} if method == "getMe" else {}
    monkeypatch.setattr(index, "WEB_LOGIN", True)
    monkeypatch.setattr(index, "tg", tg)
    monkeypatch.setattr(index, "_BOT_NAME", None)
    monkeypatch.setattr(index, "answer_cb", lambda *a, **k: None)
    monkeypatch.setattr(index, "edit", lambda chat, mid, text, kb=None: log["edits"].append((chat, text, kb)))
    index.q("drop table if exists leader_prefs, web_requests, web_sessions")
    yield log
    index.q("drop table if exists leader_prefs, web_requests, web_sessions")
    index._SCHEMA_READY = False


def wcall(url, step=None, body=None, cookie=None, action=None, origin=None, header=True, ip=None):
    """A browser call: (status, json, set-cookie value or None)."""
    headers = {"Content-Type": "application/json", "User-Agent": CHROME}
    if header:
        headers["X-ESM-Web"] = "1"
    if cookie:
        headers["Cookie"] = f"esm_session={cookie}"
    if origin:
        headers["Origin"] = origin
    if ip:
        headers["X-Forwarded-For"] = ip
    data = None
    if step or action:
        url += f"?web={step}" if step else f"?action={action}"
        data = json.dumps(body or {}).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read()), _cookie(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()), _cookie(e.headers)


def _cookie(headers):
    raw = headers.get("Set-Cookie")
    if not raw:
        return None
    assert "HttpOnly" in raw and "Secure" in raw and "SameSite=Strict" in raw and "Path=/api" in raw
    return raw.split(";", 1)[0].split("=", 1)[1]


def person(server, uid=210, role="economist"):
    """Somebody who is in, by Telegram account -> their account."""
    acc = admin_create(server, role=role)["account"]
    index.auth._bind(index.q, acc["id"], U(uid))
    return acc


def begin(server, **kw):
    code, r, cookie = wcall(server, "begin", **kw)
    assert code == 200 and r["ok"] and cookie is None, r
    return r


def poll(server, r):
    return wcall(server, "poll", {"request": r["request"]})


def scan(uid, link):
    """The link opened in Telegram -> the bot's buttons as {label: callback_data}, or its text."""
    index.handle_update(upd(uid, "/start " + link.split("?start=")[1]))
    chat, text, kw = index.sent[-1]
    assert chat == uid
    kb = kw.get("reply_markup")
    return {b["text"]: b.get("callback_data") for row in kb["inline_keyboard"] for b in row} if kb else text


def sign_in(server, uid):
    r = begin(server)
    index.handle_update(press(uid, scan(uid, r["link"])[str(r["number"])]))
    code, out, cookie = poll(server, r)
    assert code == 200 and out == {"ok": True, "state": "in"} and cookie
    return cookie


@pytest.fixture(autouse=True)
def sent(fresh_db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(index, "sent", fresh_db, raising=False)
    return fresh_db


# ------------------------------------------------------------------ flow ---
def test_sign_in_with_the_number_then_the_same_data(server, sent, web_on):
    acc = person(server)
    assert wcall(server)[1] == {"auth": "web_login"}                  # no session: the sign-in page
    r = begin(server)
    assert re.fullmatch(r"https://t\.me/demo_bot\?start=web-[A-Za-z0-9_-]{32}", r["link"])
    assert 10 <= r["number"] <= 99 and r["qr"]["size"] >= 25 and r["qr"]["path"].startswith("M")
    assert poll(server, r)[:2] == (200, {"ok": True, "state": "new"})

    keys = scan(210, r["link"])
    chat, text, kw = sent[-1]
    assert "Brauzerdan kirish" in text and "Qurilma: Chrome / Windows" in text
    said = [line for line in text.split("\n") if not line.startswith("Vaqt: ")]   # the clock may show the same digits
    assert len(said) == len(text.split("\n")) - 1 and str(r["number"]) not in "\n".join(said)
    assert len(keys) == 4 and str(r["number"]) in keys and "Bu men emasman" in keys
    assert poll(server, r)[1] == {"ok": True, "state": "opened"}

    index.handle_update(press(210, keys[str(r["number"])]))
    chat, text, kb = web_on["edits"][-1]                              # the question turns into the notice
    assert chat == 210 and "Brauzerdan kirdingiz" in text and "Chrome / Windows" in text
    assert kb["inline_keyboard"][0][0]["callback_data"] == "web:off"

    code, out, cookie = poll(server, r)
    assert (code, out) == (200, {"ok": True, "state": "in"}) and cookie
    assert poll(server, r)[:2] == (410, {"ok": False, "error": "web_expired"})     # a request signs in once
    code, out, _ = wcall(server, cookie=cookie)
    assert code == 200 and out["auth"] == "ok" and out["me"]["login"] == acc["login"] and "stats" in out
    assert wcall(server, action="lang", body={"lang": "ru"}, cookie=cookie)[0] == 200
    assert wcall(server, action="admin", cookie=cookie)[0] == 403     # an economist is an economist here too


@pytest.mark.parametrize("pick,answer", [("other", "Raqam mos kelmadi"), ("Bu men emasman", "Kirish rad etildi")])
def test_a_wrong_number_or_not_me_cancels(server, web_on, pick, answer):
    person(server)
    r = begin(server)
    keys = scan(210, r["link"])
    right = keys[str(r["number"])]
    wrong = keys[pick] if pick in keys else next(v for k, v in keys.items() if k.isdigit() and v != right)
    index.handle_update(press(210, wrong))
    assert answer in web_on["edits"][-1][1]
    assert poll(server, r)[:2] == (403, {"ok": False, "error": "web_denied"})
    index.handle_update(press(210, right))                            # no second try
    assert "endi ishlamaydi" in web_on["edits"][-1][1]
    assert poll(server, r)[1]["error"] == "web_denied"
    assert "endi ishlamaydi" in scan(210, r["link"])


def test_the_numbers_do_not_change_when_the_link_is_opened_again(server):
    person(server)
    r = begin(server)
    first = scan(210, r["link"])
    assert all(scan(210, r["link"]) == first for _ in range(5))       # else the repeated one would be the answer


def test_the_link_alone_signs_nobody_in(server):
    """What is in the QR code is not what the browser holds: whoever sees the link can only confirm."""
    person(server)
    r = begin(server)
    index.handle_update(press(210, scan(210, r["link"])[str(r["number"])]))
    token = r["link"].split("web-")[1]
    for guess in (token, r["link"], "", None, 5, "x" * 40, {"a": 1}):
        code, out, cookie = wcall(server, "poll", {"request": guess})
        assert code == 410 and out["error"] == "web_expired" and cookie is None, guess
    assert poll(server, r)[2]                                         # the browser that asked still gets in
    kept = str(index.q("select * from web_requests")) + str(index.q("select * from web_sessions"))
    assert token not in kept and r["request"] not in kept             # only hashes are stored


def test_only_the_person_who_opened_the_link_can_answer(server, web_on):
    person(server, 210), person(server, 211)
    r = begin(server)
    keys = scan(210, r["link"])
    assert "endi ishlamaydi" in scan(211, r["link"])                  # already in someone's hands
    index.handle_update(press(211, keys[str(r["number"])]))           # a forged button
    assert "endi ishlamaydi" in web_on["edits"][-1][1]
    assert poll(server, r)[1]["state"] == "opened"
    index.handle_update(press(210, keys[str(r["number"])]))
    cookie = poll(server, r)[2]
    assert index.web.session_user(index.q, cookie, OWNER) == 210


@pytest.mark.parametrize("data", ["web:n", "web:n:", "web:n:1", "web:n:x:y", "web:n:999:50", "web:n:1:0:9"])
def test_malformed_buttons_do_nothing(server, web_on, data):
    person(server)
    index.handle_update(press(210, data))
    assert "endi ishlamaydi" in web_on["edits"][-1][1]


def test_an_old_request_works_neither_in_the_bot_nor_on_the_page(server, web_on):
    person(server)
    old = "update web_requests set expires_at = now() - interval '1 second'"
    r = begin(server)
    index.q(old)
    assert "endi ishlamaydi" in scan(210, r["link"])
    assert poll(server, r)[:2] == (410, {"ok": False, "error": "web_expired"})

    r = begin(server)
    keys = scan(210, r["link"])
    index.q(old)
    index.handle_update(press(210, keys[str(r["number"])]))
    assert "endi ishlamaydi" in web_on["edits"][-1][1] and poll(server, r)[2] is None


def test_after_the_answer_there_is_time_to_come_back_to_the_page(server):
    person(server)
    r = begin(server)
    keys = scan(210, r["link"])
    index.q("update web_requests set expires_at = now() + interval '1 second'")
    index.handle_update(press(210, keys[str(r["number"])]))
    left = index.q("select extract(epoch from expires_at - now()) s from web_requests", one=True)["s"]
    assert left > 290 and poll(server, r)[2]                          # e.g. from Telegram to the browser on a phone


def test_somebody_without_access_is_shown_the_way_in(server):
    r = begin(server)
    index.ensure_schema()
    index.bot.set_lang(index.q, 215, "uz")
    keys = scan(215, r["link"])
    assert "Ruxsat so‘rash" in keys
    assert poll(server, r)[1]["state"] == "new"                       # the request is not touched
    person(server, 215)
    assert str(r["number"]) in scan(215, r["link"])                   # let in meanwhile: the same link works


def test_losing_access_between_the_answer_and_the_page(server):
    person(server)
    r = begin(server)
    index.handle_update(press(210, scan(210, r["link"])[str(r["number"])]))
    assert call(server, U(210), "logout")[0] == 200
    code, out, cookie = poll(server, r)
    assert code == 410 and cookie is None


def test_owner_and_leader_sign_in_the_same_way(server):
    r = wcall(server, cookie=sign_in(server, OWNER))[1]
    assert r["auth"] == "ok" and r["me"]["owner"] is True
    person(server, 216, role="leader")
    cookie = sign_in(server, 216)
    assert wcall(server, cookie=cookie)[1]["me"]["role"] == "leader"
    assert wcall(server, action="admin", cookie=cookie)[0] == 403
    assert wcall(server, action="admin", cookie=sign_in(server, OWNER))[0] == 200


# -------------------------------------------------------------- sessions ---
def test_session_ends_on_logout_idle_age_and_unbinding(server):
    acc = person(server)
    cookie = sign_in(server, 210)
    code, r, cleared = wcall(server, "logout", cookie=cookie)
    assert code == 200 and cleared == ""
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}

    cookie = sign_in(server, 210)
    index.q("update web_sessions set last_seen_at = now() - interval '6 days 23 hours'")
    assert wcall(server, cookie=cookie)[1]["auth"] == "ok"            # used again: a week from now on
    index.q("update web_sessions set last_seen_at = now() - interval '7 days 1 minute'")
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}   # a week without use

    cookie = sign_in(server, 210)
    index.q("update web_sessions set created_at = now() - interval '30 days 1 minute'")
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}   # 30 days in all

    cookie = sign_in(server, 210)
    assert call(server, U(210), "logout")[0] == 200                   # signed out in Telegram
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}
    assert wcall(server, action="lang", body={"lang": "ru"}, cookie=cookie)[0] == 401

    for action in ("reset", "delete"):                                # the admin takes the account away
        index.auth._bind(index.q, acc["id"], U(210))
        cookie = sign_in(server, 210)
        assert call(server, U(OWNER), action, {"id": acc["id"]})[0] == 200
        assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}, action


def test_a_blocked_person_sees_the_same_as_in_the_mini_app(server):
    acc = person(server)
    cookie = sign_in(server, 210)
    r = begin(server)
    assert call(server, U(OWNER), "block", {"id": acc["id"]})[0] == 200
    out = wcall(server, cookie=cookie)[1]
    assert out["auth"] == "blocked" and "quick" not in out
    index.bot.set_lang(index.q, 210, "uz")
    assert "Administratorga murojaat" in scan(210, r["link"])         # no numbers to pick from
    assert poll(server, r)[1]["state"] == "new"
    call(server, U(OWNER), "unblock", {"id": acc["id"]})
    assert wcall(server, cookie=cookie)[1]["auth"] == "ok"


def test_the_button_in_the_bot_closes_every_browser_session(server, sent):
    person(server)
    one, two = sign_in(server, 210), sign_in(server, 210)
    waiting = begin(server)
    index.handle_update(press(210, scan(210, waiting["link"])[str(waiting["number"])]))   # confirmed, not fetched yet
    index.handle_update(press(210, "web:off"))
    assert sent[-1][0] == 210 and "brauzer seanslari yopildi" in sent[-1][1]
    assert wcall(server, cookie=one)[1] == wcall(server, cookie=two)[1] == {"auth": "web_login"}
    assert poll(server, waiting)[2] is None
    assert call(server, U(210))[1]["auth"] == "ok"                    # Telegram itself stays signed in


def test_telegram_only_actions_are_refused_from_a_browser(server):
    person(server)
    cookie = sign_in(server, 210)
    for action in ("login", "quick", "logout", "request"):
        assert wcall(server, action=action, body={}, cookie=cookie)[0] == 403, action
    assert call(server, U(210))[1]["auth"] == "ok"


# --------------------------------------------------------------- guards ----
def test_other_sites_and_disabled_server_are_refused(server, monkeypatch):
    person(server)
    cookie = sign_in(server, 210)
    r = begin(server)
    assert wcall(server, action="lang", body={"lang": "ru"}, cookie=cookie, origin="https://evil.example")[0] == 404
    assert wcall(server, "begin", origin="https://evil.example")[0] == 404
    req = urllib.request.Request(server, headers={"Cookie": f"esm_session={cookie}"})
    with urllib.request.urlopen(req, timeout=20) as resp:             # no custom header: not an API call
        assert b"bot is running" in resp.read()
    monkeypatch.setattr(index, "WEB_LOGIN", False)                    # as on the server until it is switched on
    assert wcall(server, cookie=cookie)[0] == 404
    assert wcall(server, "begin")[0] == wcall(server, "poll", {"request": r["request"]})[0] == 404
    assert "endi ishlamaydi" in scan(210, r["link"])


def test_the_app_names_the_site_only_while_browsers_are_let_in(server, monkeypatch):
    person(server)
    cookie = sign_in(server, 210)
    assert call(server, U(210))[1]["web"] == wcall(server, cookie=cookie)[1]["web"] == "uzei.example.app"
    assert "web" not in call(server, U(299))[1]                       # nobody who is not in yet
    monkeypatch.setattr(index, "WEB_LOGIN", False)
    assert call(server, U(210))[1]["web"] is None


def test_one_address_cannot_open_requests_without_end(server):
    for _ in range(index.web.REQUESTS_MAX):
        begin(server, ip="203.0.113.7")
    assert wcall(server, "begin", ip="203.0.113.7")[:2] == (429, {"ok": False, "error": "web_busy"})
    begin(server, ip="203.0.113.8")
    index.q("update web_requests set created_at = now() - interval '11 minutes'")
    begin(server, ip="203.0.113.7")


def test_when_telegram_does_not_answer(server, monkeypatch):
    def offline(*a, **k):
        raise index.botsetup.TgError("offline")
    monkeypatch.setattr(index, "tg", offline)
    assert wcall(server, "begin")[:2] == (503, {"ok": False, "error": "tg_unavailable"})
    index.ensure_schema()
    assert index.q("select count(*) n from web_requests", one=True)["n"] == 0


def test_the_old_code_steps_are_gone(server):
    for step in ("start", "verify", "resend", "x"):
        assert wcall(server, step, {})[:2] == (400, {"ok": False, "error": "unknown_action"}), step


def test_without_the_qr_library_the_link_still_works(server, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "segno", None)
    person(server)
    r = begin(server)
    assert r["qr"] is None and str(r["number"]) in scan(210, r["link"])


def test_device_names():
    from _web import device
    assert device("Mozilla/5.0 (Windows NT 10.0; Win64) Chrome/131.0 Safari/537.36 Edg/131.0") == "Edge / Windows"
    assert device("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Safari/604.1") == "Safari / iOS"
    assert device("") == "?"
