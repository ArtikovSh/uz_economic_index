"""Signing in from a plain browser (_web.py): login + password, a 2-minute code from the bot,
then a session cookie that stands for the bound Telegram account."""
import json
import re
import urllib.error
import urllib.request

import pytest

from test_auth import OWNER, U, admin_create, call, fresh_db, index, press, server  # noqa: F401


@pytest.fixture(autouse=True)
def web_on(fresh_db, monkeypatch):
    monkeypatch.setattr(index, "WEB_LOGIN", True)
    index.q("drop table if exists leader_prefs, web_challenges, web_sessions, web_failures")
    yield
    index.q("drop table if exists leader_prefs, web_challenges, web_sessions, web_failures")
    index._SCHEMA_READY = False


def wcall(url, step=None, body=None, cookie=None, action=None, origin=None, header=True, ip=None):
    """A browser call: (status, json, set-cookie value or None)."""
    headers = {"Content-Type": "application/json", "User-Agent":
               "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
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


def last_code(sent, uid):
    chat, text, kw = [m for m in sent if m[0] == uid][-1]
    return re.search(r"<code>(\d{6})</code>", text).group(1)


def bound_analyst(server, uid=210, role="analyst"):
    acc = admin_create(server, role=role)
    login, pw = acc["account"]["login"], acc["password"]
    assert call(server, U(uid), "login", {"login": login, "password": pw})[0] == 200
    return acc["account"], login, pw


def sign_in(server, sent, login, pw, uid):
    code, r, _ = wcall(server, "start", {"login": login, "password": pw})
    assert code == 200 and r["ok"] and r["ttl"] == 120 and r["resend_after"] == 30, r
    code, r, cookie = wcall(server, "verify", {"challenge": r["challenge"], "code": last_code(sent, uid)})
    assert code == 200 and r == {"ok": True} and cookie
    return cookie


# ------------------------------------------------------------------ flow ---
def test_sign_in_with_code_then_the_same_data(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    assert wcall(server)[1] == {"auth": "web_login"}                 # no session: the form
    cookie = sign_in(server, fresh_db, login, pw, 210)
    chat, text, kw = fresh_db[-1]                                     # the notice, with the way out
    assert chat == 210 and "Brauzerdan tizimga kirildi" in text and "Chrome / Windows" in text
    assert kw["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "web:off"
    code, r, _ = wcall(server, cookie=cookie)
    assert code == 200 and r["auth"] == "ok" and r["me"]["login"] == login and "stats" in r
    assert wcall(server, action="lang", body={"lang": "ru"}, cookie=cookie)[0] == 200
    assert wcall(server, action="admin", cookie=cookie)[0] == 403     # an analyst is an analyst here too


def test_wrong_password_and_unknown_login_answer_alike(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    n = len(fresh_db)
    a = wcall(server, "start", {"login": login, "password": pw + "x"})
    b = wcall(server, "start", {"login": "nobody", "password": pw})
    assert a[:2] == b[:2] == (401, {"ok": False, "error": "invalid"})
    assert len(fresh_db) == n                                         # no code went out


def test_login_never_used_in_telegram_gets_no_code(server):
    acc = admin_create(server)
    code, r, _ = wcall(server, "start", {"login": acc["account"]["login"], "password": acc["password"]})
    assert code == 409 and r["error"] == "not_bound"


def test_code_tries_and_expiry(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    r = wcall(server, "start", {"login": login, "password": pw})[1]
    good = last_code(fresh_db, 210)
    bad = "000000" if good != "000000" else "111111"
    for left in (4, 3, 2, 1):
        code, out, _ = wcall(server, "verify", {"challenge": r["challenge"], "code": bad})
        assert code == 401 and out == {"ok": False, "error": "bad_code", "tries_left": left}
    code, out, _ = wcall(server, "verify", {"challenge": r["challenge"], "code": bad})
    assert code == 410 and out["error"] == "code_expired"            # cancelled after 5
    assert wcall(server, "verify", {"challenge": r["challenge"], "code": good})[1]["error"] == "code_expired"

    r = wcall(server, "start", {"login": login, "password": pw})[1]
    good = last_code(fresh_db, 210)
    index.q("update web_challenges set expires_at = now() - interval '1 second'")
    assert wcall(server, "verify", {"challenge": r["challenge"], "code": good})[1]["error"] == "code_expired"


def test_a_code_works_once_and_a_new_start_cancels_the_old(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    first = wcall(server, "start", {"login": login, "password": pw})[1]
    old = last_code(fresh_db, 210)
    second = wcall(server, "start", {"login": login, "password": pw})[1]
    assert wcall(server, "verify", {"challenge": first["challenge"], "code": old})[1]["error"] == "no_challenge"
    code = last_code(fresh_db, 210)
    assert wcall(server, "verify", {"challenge": second["challenge"], "code": code})[0] == 200
    assert wcall(server, "verify", {"challenge": second["challenge"], "code": code})[1]["error"] == "no_challenge"


def test_resend_waits_30_seconds_and_codes_are_limited(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    r = wcall(server, "start", {"login": login, "password": pw})[1]
    assert wcall(server, "resend", {"challenge": r["challenge"]})[:2] == (429, {"ok": False, "error": "wait"})
    index.q("update web_challenges set sent_at = now() - interval '31 seconds'")
    first = last_code(fresh_db, 210)
    assert wcall(server, "resend", {"challenge": r["challenge"]})[0] == 200
    new = last_code(fresh_db, 210)
    if new != first:                                                  # the old code no longer works
        assert wcall(server, "verify", {"challenge": r["challenge"], "code": first})[0] == 401
    index.q("update web_challenges set sent_at = now() - interval '31 seconds'")
    assert wcall(server, "resend", {"challenge": r["challenge"]})[0] == 200     # third code
    index.q("update web_challenges set sent_at = now() - interval '31 seconds'")
    assert wcall(server, "resend", {"challenge": r["challenge"]})[1]["error"] == "too_many"
    assert wcall(server, "start", {"login": login, "password": pw})[1]["error"] == "too_many"


# -------------------------------------------------------------- sessions ---
def test_session_ends_on_logout_idle_age_and_unbinding(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    cookie = sign_in(server, fresh_db, login, pw, 210)
    code, r, cleared = wcall(server, "logout", cookie=cookie)
    assert code == 200 and cleared == ""
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}

    cookie = sign_in(server, fresh_db, login, pw, 210)
    index.q("update web_sessions set last_seen_at = now() - interval '8 hours 1 minute'")
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}             # 8 h idle

    index.q("delete from web_challenges")                            # 3 codes per 10 minutes
    cookie = sign_in(server, fresh_db, login, pw, 210)
    index.q("update web_sessions set created_at = now() - interval '24 hours 1 minute'")
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}             # 24 h in all

    cookie = sign_in(server, fresh_db, login, pw, 210)
    assert call(server, U(210), "logout")[0] == 200                   # signed out in Telegram
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}
    assert wcall(server, action="lang", body={"lang": "ru"}, cookie=cookie)[0] == 401


def test_password_reset_and_block(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    cookie = sign_in(server, fresh_db, login, pw, 210)
    assert call(server, U(OWNER), "block", {"id": acc["id"]})[0] == 200
    assert wcall(server, cookie=cookie)[1]["auth"] == "blocked"       # the Mini App's own answer
    assert wcall(server, "start", {"login": login, "password": pw})[1]["error"] == "blocked"
    call(server, U(OWNER), "unblock", {"id": acc["id"]})
    assert call(server, U(OWNER), "reset", {"id": acc["id"]})[0] == 200   # unbinds the account
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}


def test_not_me_button_closes_every_browser_session(server, fresh_db, monkeypatch):
    edits = []
    monkeypatch.setattr(index, "edit", lambda chat, mid, text, kb=None: edits.append((chat, text)))
    monkeypatch.setattr(index, "answer_cb", lambda cb_id, text=None: None)
    acc, login, pw = bound_analyst(server)
    one = sign_in(server, fresh_db, login, pw, 210)
    two = sign_in(server, fresh_db, login, pw, 210)
    index.handle_update(press(210, "web:off"))
    assert edits[-1][0] == 210 and "brauzer seanslari yopildi" in edits[-1][1]
    assert wcall(server, cookie=one)[1] == {"auth": "web_login"}
    assert wcall(server, cookie=two)[1] == {"auth": "web_login"}
    assert call(server, U(210))[1]["auth"] == "ok"                    # Telegram itself stays signed in


def test_telegram_only_actions_are_refused_from_a_browser(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    cookie = sign_in(server, fresh_db, login, pw, 210)
    for action in ("login", "logout", "request"):
        assert wcall(server, action=action, body={}, cookie=cookie)[0] == 403
    assert call(server, U(210))[1]["auth"] == "ok"


# --------------------------------------------------------------- guards ----
def test_other_sites_and_disabled_server_are_refused(server, fresh_db, monkeypatch):
    acc, login, pw = bound_analyst(server)
    cookie = sign_in(server, fresh_db, login, pw, 210)
    assert wcall(server, action="lang", body={"lang": "ru"}, cookie=cookie, origin="https://evil.example")[0] == 404
    assert wcall(server, "start", {"login": login, "password": pw}, origin="https://evil.example")[0] == 404
    req = urllib.request.Request(server, headers={"Cookie": f"esm_session={cookie}"})
    with urllib.request.urlopen(req, timeout=20) as resp:             # no custom header: not an API call
        assert b"bot is running" in resp.read()
    monkeypatch.setattr(index, "WEB_LOGIN", False)                    # e.g. the old Vercel copy
    assert wcall(server, cookie=cookie)[0] == 404
    assert wcall(server, "start", {"login": login, "password": pw})[0] == 404


def test_one_address_is_locked_after_many_failures(server, fresh_db):
    acc, login, pw = bound_analyst(server)
    for _ in range(20):
        wcall(server, "start", {"login": "nobody", "password": "x"}, ip="203.0.113.7")
    assert wcall(server, "start", {"login": login, "password": pw}, ip="203.0.113.7")[1]["error"] == "locked"
    assert wcall(server, "start", {"login": login, "password": pw}, ip="203.0.113.8")[0] == 200


def test_ten_wrong_passwords_lock_the_login(server):
    acc, login, pw = bound_analyst(server)
    for i in range(10):
        wcall(server, "start", {"login": login, "password": "wrong"}, ip=f"198.51.100.{i}")
    assert wcall(server, "start", {"login": login, "password": pw}, ip="198.51.100.99")[1]["error"] == "locked"


# ---------------------------------------------------------------- owner ----
def test_owner_sets_a_browser_password_and_signs_in_as_admin(server, fresh_db):
    assert call(server, U(OWNER))[1]["me"]["web_password"] is False
    assert wcall(server, "start", {"login": "admin", "password": "Anything123"})[1]["error"] == "invalid"
    assert call(server, U(OWNER), "web_password", {"password": "short"})[1]["error"] == "weak_password"
    assert call(server, U(OWNER), "web_password", {"password": "Brauzer2026x"})[1] == {"ok": True}
    assert call(server, U(OWNER))[1]["me"]["web_password"] is True
    cookie = sign_in(server, fresh_db, "admin", "Brauzer2026x", OWNER)
    r = wcall(server, cookie=cookie)[1]
    assert r["auth"] == "ok" and r["me"]["owner"] is True
    assert wcall(server, action="admin", cookie=cookie)[0] == 200
    call(server, U(OWNER), "web_password", {"password": "Yangi2026parol"})   # a new password ends sessions
    assert wcall(server, cookie=cookie)[1] == {"auth": "web_login"}


def test_only_the_owner_sets_a_browser_password(server):
    acc, login, pw = bound_analyst(server, uid=220, role="admin")
    assert call(server, U(220), "web_password", {"password": "Brauzer2026x"})[0] == 403


def test_device_names():
    from _web import device
    assert device("Mozilla/5.0 (Windows NT 10.0; Win64) Chrome/131.0 Safari/537.36 Edg/131.0") == "Edge / Windows"
    assert device("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Safari/604.1") == "Safari / iOS"
    assert device("") == "?"
