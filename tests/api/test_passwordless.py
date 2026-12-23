"""Getting in without a login or a password: an approved request, a one-time invitation link, and one tap
back after a sign-out. Telegram's verified identity is all a person needs."""
import re

import pytest

from test_auth import OWNER, U, _auth, admin_create, call, fresh_db, index, press, server, upd  # noqa: F401


@pytest.fixture(autouse=True)
def bot_name(fresh_db, monkeypatch):  # noqa: F811
    """Telegram answers getMe (the links need the bot's name); every other call goes to `calls`."""
    calls = []

    def fake(method, params=None, files=None, timeout=30):
        calls.append((method, params))
        return {"username": "demo_bot"} if method == "getMe" else {}
    monkeypatch.setattr(index, "tg", fake)
    monkeypatch.setattr(index, "_BOT_NAME", None)
    monkeypatch.setattr(index, "answer_cb", lambda *a, **k: None)
    index.q("drop table if exists leader_prefs")
    yield calls
    index.q("drop table if exists leader_prefs")
    index._SCHEMA_READY = False


def ask(server, uid, reason="access", name="Ali Valiyev"):
    """An access request -> as the admin sees it."""
    assert call(server, U(uid), "request", {"full_name": name, "organization": "Bo‘lim", "reason": reason})[0] == 200
    return call(server, U(OWNER), "admin")[1]["requests"][0]


def grant(server, rq, role="analyst", term="30", admin=OWNER):
    return call(server, U(admin), "grant", {"request_id": rq["id"], "role": role, "term": term})


def invite(server, role="analyst", term="30", **body):
    code, r = call(server, U(OWNER), "invite", {"role": role, "term": term, **body})
    assert code == 200, r
    return r


def start(uid, link, lang="uz"):
    """What Telegram sends the bot when a link to it is opened and START is pressed."""
    index.handle_update(upd(uid, "/start " + link.split("?start=")[1], lang=lang))


def accounts(server):
    return call(server, U(OWNER), "admin")[1]["accounts"]


# ------------------------------------------------------------ approved request ---
def test_an_approved_request_lets_the_person_in_at_once(server, fresh_db):
    rq = ask(server, 44)
    code, r = grant(server, rq, "economist", "90")
    assert code == 200 and r["delivered"] is True and "password" not in r
    chat, text, kw = fresh_db[-1]                                   # the bot tells them, with the way in
    assert chat == 44 and "Ruxsat berildi" in text and "Iqtisodchi" in text and "ogin" not in text
    rows = kw["reply_markup"]["inline_keyboard"]
    assert rows[0][1]["web_app"]["url"].endswith("/") and rows[1][0]["callback_data"] == "lang:ask"
    assert accounts(server)[0]["last_seen_at"] is None              # let in, but not here yet

    me = call(server, U(44))[1]["me"]                               # nothing to type
    assert (me["role"], me["name"]) == ("economist", "Ali Valiyev")
    a, = accounts(server)
    assert (a["state"], a["has_password"], a["organization"]) == ("active", False, "Bo‘lim") and a["last_seen_at"]
    ov = call(server, U(OWNER), "admin")[1]
    assert ov["requests"] == [] and [h["status"] for h in ov["handled"]] == ["done"]
    for password in ("", "x", _auth.NO_PASSWORD + " "):            # its login opens nothing
        assert call(server, U(55), "login", {"login": a["login"], "password": password})[0] == 401


def test_a_grant_opens_the_account_the_person_already_had(server):
    acc = admin_create(server)
    creds = {"login": acc["account"]["login"], "password": acc["password"]}
    assert call(server, U(45), "login", creds)[0] == 200
    index.q("update accounts set expires_at = now() - interval '1 day'")
    assert call(server, U(45))[1]["auth"] == "expired"
    assert grant(server, ask(server, 45), "leader", "0")[0] == 200
    r = call(server, U(45))[1]
    assert r["auth"] == "ok" and r["me"]["role"] == "leader" and r["me"]["expires_at"] is None
    assert [a["id"] for a in accounts(server)] == [acc["account"]["id"]]   # the same account, not a second one
    assert call(server, U(46), "login", creds)[1]["error"] == "invalid"    # its password is gone

    call(server, U(OWNER), "block", {"id": acc["account"]["id"]})
    assert call(server, U(45))[1]["auth"] == "blocked"
    assert grant(server, ask(server, 45))[0] == 200                 # the admin sees "blocked" on the request
    assert call(server, U(45))[1]["me"]["role"] == "analyst"


def test_a_grant_never_takes_an_account_somebody_else_uses(server):
    acc = admin_create(server)
    creds = {"login": acc["account"]["login"], "password": acc["password"]}
    call(server, U(47), "login", creds)
    call(server, U(47), "logout")
    assert call(server, U(48), "login", creds)[0] == 200            # the login moved to another person
    assert grant(server, ask(server, 47))[0] == 200
    assert call(server, U(48))[1]["me"]["login"] == creds["login"]
    assert call(server, U(47))[1]["me"]["login"] != creds["login"]


def test_a_grant_answers_every_access_request_of_the_person(server):
    ask(server, 49, name="Birinchi")
    ask(server, 49, "reset", name="Ikkinchi")
    ask(server, 50, name="Boshqa odam")
    rq = ask(server, 49, "other", name="Savol")
    reqs = {r["full_name"]: r for r in call(server, U(OWNER), "admin")[1]["requests"]}
    assert grant(server, reqs["Ikkinchi"])[0] == 200
    left = {r["full_name"] for r in call(server, U(OWNER), "admin")[1]["requests"]}
    assert left == {"Boshqa odam", "Savol"} and rq["id"]            # a question still waits for an answer


def test_a_question_is_not_a_request_for_access(server, fresh_db):
    rq = ask(server, 58, reason="other")
    assert call(server, U(58))[1]["request_open"] is False          # may still ask for access itself
    call(server, U(58), "lang", {"lang": "uz"})
    start(58, "x?start=")
    assert "Ruxsat so‘rash" in fresh_db[-1][2]["reply_markup"]["inline_keyboard"][0][0]["text"]
    ask(server, 58)
    assert call(server, U(58))[1]["request_open"] is True
    assert grant(server, rq)[0] == 200                              # an answer to either lets them in
    assert call(server, U(58))[1]["auth"] == "ok"
    assert call(server, U(OWNER), "admin")[1]["requests"] == []


def test_who_may_grant(server):
    rq = ask(server, 51)
    assert grant(server, rq, role="boss")[0] == 400 and grant(server, rq, term="7")[0] == 400
    assert grant(server, {"id": 999})[1]["error"] == "no_request"
    assert grant(server, rq, admin=51)[0] == 403                    # not in, let alone an admin
    assert grant(server, rq, role="admin")[0] == 200
    call(server, U(51), "request", {"full_name": "O‘zim"})
    own = call(server, U(51), "admin")[1]["requests"][0]
    assert grant(server, own, role="analyst", admin=51) == (409, {"ok": False, "error": "self_role"})
    assert call(server, U(51))[1]["me"]["is_admin"] is True


def test_a_leader_gets_their_own_screen_and_menu(server, fresh_db, bot_name):
    assert grant(server, ask(server, 52), "leader")[1]["delivered"] is True
    chat, text, kw = fresh_db[-1]
    assert chat == 52 and "09:00" in text and kw["reply_markup"]["inline_keyboard"][0][0]["text"] == "Ilovani ochish"
    assert {"setMyCommands", "setChatMenuButton"} <= {m for m, _ in bot_name}


def test_access_stands_even_when_the_message_does_not_arrive(server, monkeypatch):
    rq = ask(server, 53)
    monkeypatch.setattr(index, "send", lambda *a, **k: False)       # they have blocked the bot
    assert grant(server, rq)[1]["delivered"] is False
    assert call(server, U(53))[1]["auth"] == "ok"


# ------------------------------------------------------------- invitation link ---
def test_an_invitation_link_lets_in_the_first_person_only(server, fresh_db):
    r = invite(server, "economist", name="Vali Aliyev")
    payload = r["link"].removeprefix("https://t.me/demo_bot?start=")
    assert re.fullmatch(r"inv-[A-Za-z0-9_-]{32}", payload)          # Telegram allows 64 of these characters
    assert "token" not in r and "password" not in r and r["until"]
    a, = accounts(server)
    assert (a["state"], a["has_password"], a["full_name"]) == ("pending", False, "Vali Aliyev") and a["invite_until"]
    assert "invite_hash" not in a and payload[4:] not in str(index.q("select * from accounts"))   # only a hash is kept

    start(81, r["link"], lang="ru")
    to_person, to_admin = fresh_db[-2:]
    assert to_person[0] == 81 and "Доступ открыт" in to_person[1]
    assert to_admin[0] == OWNER and to_admin[1].split("\n") == [
        "<b>Taklif qabul qilindi</b>", "Ism-familiya: Vali Aliyev", "Telegram: @user81", "Rol: Iqtisodchi"]
    assert call(server, U(81))[1]["me"]["role"] == "economist"

    start(82, r["link"])                                            # forwarded: too late
    assert fresh_db[-1][0] == 82 and "Havola ishlamaydi" in fresh_db[-1][1]
    assert call(server, U(82))[1]["auth"] == "login" and call(server, U(81))[1]["auth"] == "ok"
    assert accounts(server)[0]["invite_until"] is None


def test_the_owner_hears_about_a_link_of_a_former_admin(server, fresh_db):
    adm = invite(server, "admin")
    start(87, adm["link"])
    mine, left = (call(server, U(87), "invite", {"role": "admin", "term": "0"})[1]["link"] for _ in range(2))
    start(88, mine)
    assert fresh_db[-1][0] == 87 and "Taklif qabul qilindi" in fresh_db[-1][1]     # who made it
    call(server, U(OWNER), "block", {"id": adm["account"]["id"]})
    start(89, left)
    assert fresh_db[-1][0] == OWNER and "@user89" in fresh_db[-1][1] and "Rol: Admin" in fresh_db[-1][1]


def test_an_old_or_made_up_link_opens_nothing(server, fresh_db):
    r = invite(server)
    index.q("update accounts set invite_until = now() - interval '1 minute'")
    for link in (r["link"], "x?start=inv-" + "A" * 32, "x?start=inv-", "x?start=inv-" + "A" * 60):
        start(83, link)
        assert "Havola ishlamaydi" in fresh_db[-1][1], link
    assert call(server, U(83))[1]["auth"] == "login"


def test_a_new_link_replaces_the_old_one_and_the_person(server, fresh_db):
    old = invite(server)
    aid = old["account"]["id"]
    new = call(server, U(OWNER), "relink", {"id": aid})[1]
    start(84, old["link"])
    assert call(server, U(84))[1]["auth"] == "login"
    start(84, new["link"])
    assert call(server, U(84))[1]["auth"] == "ok"

    moved = call(server, U(OWNER), "relink", {"id": aid})[1]        # a new phone number
    assert call(server, U(84))[1] == {"auth": "login", "lang": None, "request_open": False}   # no one-tap way back
    start(85, moved["link"])
    assert call(server, U(85))[1]["auth"] == "ok" and len(accounts(server)) == 1


def test_a_new_link_also_replaces_a_password(server):
    acc = admin_create(server)
    creds = {"login": acc["account"]["login"], "password": acc["password"]}
    link = call(server, U(OWNER), "relink", {"id": acc["account"]["id"]})[1]["link"]
    assert call(server, U(86), "login", creds)[0] == 401
    start(86, link)
    assert call(server, U(86))[1]["auth"] == "ok"


def test_a_new_link_works_only_as_long_as_the_account(server, fresh_db):
    acc = invite(server)["account"]
    index.q("update accounts set expires_at = now() + interval '2 days'")
    soon = call(server, U(OWNER), "relink", {"id": acc["id"]})[1]
    assert soon["until"] == accounts(server)[0]["expires_at"]       # not the usual seven days
    index.q("update accounts set expires_at = now()")               # a link to it would let nobody in
    assert call(server, U(OWNER), "relink", {"id": acc["id"]}) == (403, {"ok": False, "error": "expired"})


def test_people_the_older_version_approved_need_no_password_either(server, fresh_db):
    """Their login was made for their Telegram account only, and they had not signed in yet."""
    acc = admin_create(server)["account"]
    index.q("update accounts set reserved_tg=94, quick_tg=null")
    index._SCHEMA_READY = False                                     # the new version starts
    assert call(server, U(94))[1]["quick"] == {"name": acc["login"], "role": "analyst"}
    assert "quick" not in call(server, U(95))[1]
    link = call(server, U(OWNER), "relink", {"id": acc["id"]})[1]["link"]
    index._SCHEMA_READY = False
    assert "quick" not in call(server, U(94))[1]                    # moved to somebody else's Telegram account
    start(95, link)
    assert call(server, U(95))[1]["auth"] == "ok"


def test_who_may_make_links(server, monkeypatch):
    adm = invite(server, "admin")
    start(87, adm["link"])
    assert call(server, U(87), "relink", {"id": adm["account"]["id"]}) == (409, {"ok": False, "error": "self_link"})
    assert call(server, U(87), "invite", {"role": "analyst", "term": "30"})[0] == 200
    assert call(server, U(88), "invite", {"role": "analyst", "term": "30"})[0] == 403
    assert call(server, U(OWNER), "invite", {"role": "boss", "term": "30"})[0] == 400
    assert call(server, U(OWNER), "relink", {"id": 999})[0] == 404
    call(server, U(OWNER), "block", {"id": adm["account"]["id"]})
    assert call(server, U(OWNER), "relink", {"id": adm["account"]["id"]})[1]["error"] == "blocked"

    def offline(*a, **k):
        raise index.botsetup.TgError("offline")
    monkeypatch.setattr(index, "tg", offline)
    monkeypatch.setattr(index, "_BOT_NAME", None)
    n = len(accounts(server))
    assert call(server, U(OWNER), "invite", {"role": "analyst", "term": "30"})[1]["error"] == "tg_unavailable"
    assert len(accounts(server)) == n                               # nothing half-made


def test_opening_a_link_while_signed_in_does_not_use_it_up(server, fresh_db):
    r = invite(server)
    start(OWNER, r["link"])                                         # the admin tries their own link
    assert fresh_db[-1][0] == OWNER and "allaqachon kirgansiz" in fresh_db[-1][1]
    start(90, invite(server)["link"])
    start(90, r["link"])
    assert "allaqachon kirgansiz" in fresh_db[-1][1]
    start(91, r["link"])
    assert call(server, U(91))[1]["auth"] == "ok"


def test_a_blocked_person_cannot_come_back_through_a_link(server, fresh_db):
    first = invite(server)
    start(92, first["link"])
    call(server, U(OWNER), "block", {"id": first["account"]["id"]})
    second = invite(server)
    start(92, second["link"])
    assert "Hisob bloklangan" in fresh_db[-1][1] and call(server, U(92))[1]["auth"] == "blocked"
    start(93, second["link"])                                       # still good for the one it was meant for
    assert call(server, U(93))[1]["auth"] == "ok"
    call(server, U(OWNER), "block", {"id": invite(server)["account"]["id"]})   # and a blocked invitation is no way in


# --------------------------------------------------------------- one tap back ---
def test_one_tap_back_after_signing_out(server):
    start(95, invite(server, name="Olim Karimov")["link"])
    assert call(server, U(95), "logout")[0] == 200
    r = call(server, U(95))[1]
    assert r["auth"] == "login" and r["quick"] == {"name": "Olim Karimov", "role": "analyst"}
    assert call(server, U(96), "quick") == (403, {"ok": False, "error": "no_access"})     # only for that Telegram account
    assert call(server, U(95), "quick") == (200, {"ok": True})
    assert call(server, U(95))[1]["auth"] == "ok"

    acc = admin_create(server)                                      # the same for an account with a password
    call(server, U(97), "login", {"login": acc["account"]["login"], "password": acc["password"]})
    call(server, U(97), "logout")
    assert call(server, U(97))[1]["quick"] == {"name": "analyst.02", "role": "analyst"}
    assert call(server, U(97), "quick")[0] == 200


@pytest.mark.parametrize("change", ["reset", "block", "delete", "expire", "relink", "moved"])
def test_the_way_back_closes_when_the_admin_says_so(server, change):
    acc = admin_create(server)
    aid, creds = acc["account"]["id"], {"login": acc["account"]["login"], "password": acc["password"]}
    call(server, U(98), "login", creds)
    call(server, U(98), "logout")
    if change == "expire":
        index.q("update accounts set expires_at = now() - interval '1 minute'")
    elif change == "moved":
        assert call(server, U(99), "login", creds)[0] == 200
        call(server, U(99), "logout")
    else:
        assert call(server, U(OWNER), change, {"id": aid})[0] == 200
    assert "quick" not in call(server, U(98))[1]
    assert call(server, U(98), "quick")[1]["error"] == "no_access"


def test_accounts_signed_in_before_this_existed_get_the_way_back_too(server):
    acc = admin_create(server)
    call(server, U(100), "login", {"login": acc["account"]["login"], "password": acc["password"]})
    index.q("alter table accounts drop column quick_tg")            # as the table was before
    index._SCHEMA_READY = False
    assert call(server, U(100))[1]["auth"] == "ok"
    call(server, U(100), "logout")
    assert call(server, U(100))[1]["quick"]["role"] == "analyst"


def test_the_chat_says_what_to_do_next(server, fresh_db):
    index.ensure_schema()
    index.bot.set_lang(index.q, 101, "uz")
    index.handle_update(upd(101, "/today"))
    kb = fresh_db[-1][2]["reply_markup"]["inline_keyboard"]
    assert "Login va parol kerak emas" in fresh_db[-1][1] and kb[0][0]["text"] == "Ruxsat so‘rash"
    rq = ask(server, 101)
    index.handle_update(upd(101, "/today"))
    assert "ko‘rib chiqilmoqda" in fresh_db[-1][1] and fresh_db[-1][2]["reply_markup"] is None
    grant(server, rq)
    index.handle_update(upd(101, "/me"))
    assert "Analitik" in fresh_db[-1][1] and "ogin" not in fresh_db[-1][1]     # no login to remember
    index.handle_update(upd(101, "/logout"))
    assert "Hisobdan chiqqansiz" in fresh_db[-1][1]
    assert fresh_db[-1][2]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "me:in"


def test_choosing_a_language_after_a_link(server, fresh_db, monkeypatch):
    edits = []
    monkeypatch.setattr(index, "edit", lambda chat, mid, text, kb=None: edits.append(text))
    start(102, invite(server)["link"])
    index.handle_update(press(102, "lang:ask"))
    assert [r[0]["callback_data"] for r in fresh_db[-1][2]["reply_markup"]["inline_keyboard"]] == ["lang:uz:p", "lang:ru:p", "lang:en:p"]
    index.handle_update(press(102, "lang:ru:p"))
    assert edits[-1] == "Язык: Русский" and index.bot.user_row(index.q, 102)["lang"] == "ru"
