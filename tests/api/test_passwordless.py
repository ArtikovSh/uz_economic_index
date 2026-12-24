"""Getting in without a login or a password: an approved request, and one tap back after a sign-out.
Telegram's verified identity is all a person needs."""
import pytest

from test_auth import OWNER, U, _auth, admin_create, call, fresh_db, index, press, server, upd  # noqa: F401


@pytest.fixture(autouse=True)
def tg_calls(fresh_db, monkeypatch):  # noqa: F811
    """What the bot asks Telegram for besides sending messages (menus and the like)."""
    calls = []

    def fake(method, params=None, files=None, timeout=30):
        calls.append((method, params))
        return {}
    monkeypatch.setattr(index, "tg", fake)
    monkeypatch.setattr(index, "answer_cb", lambda *a, **k: None)
    index.q("drop table if exists leader_prefs")
    yield calls
    index.q("drop table if exists leader_prefs")
    index._SCHEMA_READY = False


def ask(server, uid, reason="access", name="Ali Valiyev"):
    """An access request -> as the admin sees it."""
    assert call(server, U(uid), "request", {"full_name": name, "organization": "Bo‘lim", "reason": reason})[0] == 200
    return call(server, U(OWNER), "admin")[1]["requests"][0]


def grant(server, rq, role="economist", term="30", admin=OWNER):
    return call(server, U(admin), "grant", {"request_id": rq["id"], "role": role, "term": term})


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
    assert call(server, U(45))[1]["me"]["role"] == "economist"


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
    index.handle_update(upd(58, "/start"))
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
    assert grant(server, own, role="economist", admin=51) == (409, {"ok": False, "error": "self_role"})
    assert call(server, U(51))[1]["me"]["is_admin"] is True


def test_a_leader_gets_their_own_screen_and_menu(server, fresh_db, tg_calls):
    assert grant(server, ask(server, 52), "leader")[1]["delivered"] is True
    chat, text, kw = fresh_db[-1]
    assert chat == 52 and "09:00" in text and kw["reply_markup"]["inline_keyboard"][0][0]["text"] == "Ilovani ochish"
    assert {"setMyCommands", "setChatMenuButton"} <= {m for m, _ in tg_calls}


def test_access_stands_even_when_the_message_does_not_arrive(server, monkeypatch):
    rq = ask(server, 53)
    monkeypatch.setattr(index, "send", lambda *a, **k: False)       # they have blocked the bot
    assert grant(server, rq)[1]["delivered"] is False
    assert call(server, U(53))[1]["auth"] == "ok"


def test_people_the_older_version_approved_need_no_password_either(server, fresh_db):
    """Their login was made for their Telegram account only, and they had not signed in yet."""
    acc = admin_create(server)["account"]
    index.q("update accounts set reserved_tg=94, quick_tg=null")
    index._SCHEMA_READY = False                                     # the new version starts
    assert call(server, U(94))[1]["quick"] == {"name": acc["login"], "role": "economist"}
    assert "quick" not in call(server, U(95))[1]                    # and nobody else's
    assert call(server, U(94), "quick")[0] == 200 and call(server, U(94))[1]["auth"] == "ok"


def test_analysts_of_the_older_version_are_economists_now(server, fresh_db):
    """The analyst role is gone (it saw the same): nobody has to do anything, and old logins still work."""
    acc = admin_create(server)
    index.q("alter table accounts drop constraint accounts_role_check")      # as the table was before
    index.q("update accounts set role='analyst', login='analyst.07'")
    admin = admin_create(server, role="admin")["account"]
    index.auth._bind(index.q, admin["id"], U(97))
    index.q("update accounts set view_role='analyst' where id=%s", (admin["id"],))
    index.auth.set_owner_view(index.q, "economist")
    index.q("""update bot_settings set value='{"role": "analyst"}' where key='owner_view'""")
    index._SCHEMA_READY = False                                     # the new version starts
    assert call(server, U(96), "login", {"login": "analyst.07", "password": acc["password"]})[0] == 200
    assert call(server, U(96))[1]["me"]["role"] == "economist" and "Iqtisodchi" in fresh_db[-1][1]
    for uid in (97, OWNER):                                         # a view that is gone: their own eyes again
        assert call(server, U(uid))[1]["me"]["role"] == "admin"
    rq = ask(server, 98)
    assert [r["role"] for r in accounts(server)] == ["admin", "economist"]
    assert grant(server, rq, role="analyst")[0] == 400              # and nobody gets it any more
    for action, body in (("create", {"term": "30"}), ("role", {"id": acc["account"]["id"]}), ("view", {})):
        assert call(server, U(OWNER), action, {**body, "role": "analyst"}) == (400, {"ok": False, "error": "bad_input"})


def test_a_new_telegram_account_asks_again(server):
    assert grant(server, ask(server, 84), "economist")[0] == 200
    old, = accounts(server)
    assert call(server, U(85))[1]["auth"] == "login"                # a new phone number: nothing carries over by itself
    assert grant(server, ask(server, 85), "economist")[0] == 200
    assert call(server, U(OWNER), "delete", {"id": old["id"]})[0] == 200
    assert call(server, U(85))[1]["auth"] == "ok" and call(server, U(84))[1]["auth"] == "login"
    assert "quick" not in call(server, U(84))[1]


# --------------------------------------------------------------- one tap back ---
def test_one_tap_back_after_signing_out(server):
    assert grant(server, ask(server, 95, name="Olim Karimov"))[0] == 200
    assert call(server, U(95), "logout")[0] == 200
    r = call(server, U(95))[1]
    assert r["auth"] == "login" and r["quick"] == {"name": "Olim Karimov", "role": "economist"}
    assert call(server, U(96), "quick") == (403, {"ok": False, "error": "no_access"})     # only for that Telegram account
    assert call(server, U(95), "quick") == (200, {"ok": True})
    assert call(server, U(95))[1]["auth"] == "ok"

    acc = admin_create(server)                                      # the same for an account with a password
    call(server, U(97), "login", {"login": acc["account"]["login"], "password": acc["password"]})
    call(server, U(97), "logout")
    assert call(server, U(97))[1]["quick"] == {"name": "economist.02", "role": "economist"}
    assert call(server, U(97), "quick")[0] == 200


@pytest.mark.parametrize("change", ["reset", "block", "delete", "expire", "moved"])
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
    assert call(server, U(100))[1]["quick"]["role"] == "economist"


def test_the_chat_says_what_to_do_next(server, fresh_db):
    index.ensure_schema()
    index.bot.set_lang(index.q, 101, "uz")
    index.handle_update(upd(101, "/today"))
    kb = fresh_db[-1][2]["reply_markup"]["inline_keyboard"]
    assert fresh_db[-1][1] == "<b>Kirish</b>\nBot va dashboard faqat ruxsat berilgan foydalanuvchilar uchun."
    assert kb[0][0]["text"] == "Ruxsat so‘rash"
    rq = ask(server, 101)
    index.handle_update(upd(101, "/today"))
    assert "ko‘rib chiqilmoqda" in fresh_db[-1][1] and fresh_db[-1][2]["reply_markup"] is None
    grant(server, rq)
    index.handle_update(upd(101, "/me"))
    assert "Iqtisodchi" in fresh_db[-1][1] and "ogin" not in fresh_db[-1][1]     # no login to remember
    index.handle_update(upd(101, "/logout"))
    assert fresh_db[-1][1] == "<b>Hisobdan chiqqansiz</b>"              # the button says the rest
    assert fresh_db[-1][2]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "me:in"


def test_choosing_a_language_once_let_in(server, fresh_db, monkeypatch):
    edits = []
    monkeypatch.setattr(index, "edit", lambda chat, mid, text, kb=None: edits.append(text))
    grant(server, ask(server, 102))
    index.handle_update(press(102, "lang:ask"))
    assert [r[0]["callback_data"] for r in fresh_db[-1][2]["reply_markup"]["inline_keyboard"]] == ["lang:uz:p", "lang:ru:p", "lang:en:p"]
    index.handle_update(press(102, "lang:ru:p"))
    assert edits[-1] == "Язык: Русский" and index.bot.user_row(index.q, 102)["lang"] == "ru"
