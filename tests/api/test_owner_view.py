"""The owner looking through another role (auth.owner_view): the bot and the Mini App show what
that role sees, the owner can always switch back, and no account changes."""
import pytest

from test_auth import OWNER, U, admin_create, call, fresh_db, index, press, server, upd  # noqa: F401


@pytest.fixture(autouse=True)
def fresh_leader_db(fresh_db):
    index.q("drop table if exists leader_prefs")      # accounts CASCADE leaves the referencing table
    yield
    index.q("drop table if exists leader_prefs")
    index._SCHEMA_READY = False


def test_mini_app_view_keeps_the_owner_and_their_rights(server):
    me = call(server, U(OWNER))[1]["me"]
    assert (me["role"], me["is_admin"], me["owner"]) == ("admin", True, True)
    assert call(server, U(OWNER), "view", {"role": "boss"})[0] == 400
    assert call(server, U(OWNER), "view", {"role": "economist"})[1] == {"ok": True, "role": "economist"}
    r = call(server, U(OWNER))[1]
    assert (r["me"]["role"], r["me"]["is_admin"], r["me"]["owner"]) == ("economist", False, True)
    assert "stats" in r
    assert call(server, U(OWNER), "admin")[0] == 403              # as an economist sees it: no admin panel
    assert call(server, U(OWNER), "view", {"role": "admin"})[0] == 200   # the way back is always open
    assert call(server, U(OWNER), "admin")[0] == 200
    assert index.q("select count(*) n from accounts", one=True)["n"] == 0  # no account was made or changed


def test_an_economist_cannot_switch_views(server):
    acc = admin_create(server)
    call(server, U(150), "login", {"login": acc["account"]["login"], "password": acc["password"]})
    assert call(server, U(150), "view", {"role": "admin"})[0] == 403
    assert call(server, U(150))[1]["me"]["role"] == "economist"


def test_leaders_view_has_its_own_choices(server):
    leader = admin_create(server, role="leader", term="0")
    call(server, U(701), "login", {"login": leader["account"]["login"], "password": leader["password"]})
    call(server, U(701), "prefs_set", {"channels": ["@daryo"], "topics": ["trade"], "onboarded": True})
    call(server, U(OWNER), "view", {"role": "leader"})
    r = call(server, U(OWNER))[1]
    assert r["me"]["role"] == "leader" and "stats" not in r and r["leader"]["ok"]
    assert r["prefs"] == {"channels": [], "topics": ["central_bank"], "onboarded": False, "digest": True}
    body = {"channels": ["@kunuzofficial"], "topics": [], "onboarded": True}
    assert call(server, U(OWNER), "prefs_set", body)[1]["prefs"] == {**body, "digest": True}
    assert call(server, U(OWNER), "prefs_set", {"topics": ["fiscal"]})[1]["prefs"]["topics"] == ["fiscal"]
    assert call(server, U(OWNER))[1]["prefs"]["channels"] == ["@kunuzofficial"]
    assert call(server, U(701))[1]["prefs"]["channels"] == ["@daryo"]     # the real leader's stay
    assert index.q("select count(*) n from leader_prefs", one=True)["n"] == 1


def test_bot_view_switch_and_way_back(fresh_db, monkeypatch):
    edits, menus = [], []
    monkeypatch.setattr(index, "edit", lambda chat, mid, text, kb=None: edits.append((text, kb)))
    monkeypatch.setattr(index, "answer_cb", lambda cb_id, text=None: None)
    monkeypatch.setattr(index, "_tg_quiet", lambda calls: menus.append(calls))
    index.ensure_schema()
    index.bot.set_lang(index.q, OWNER, "uz")
    index.handle_update(upd(OWNER, "/me"))
    rows = fresh_db[-1][2]["reply_markup"]["inline_keyboard"]
    assert rows[-1][0]["callback_data"] == "me:view" and rows[-1][0]["text"] == "Ko‘rinish: Admin"
    index.handle_update(press(OWNER, "me:view"))
    kb = edits[-1][1]["inline_keyboard"]
    assert [[(b["text"], b["callback_data"]) for b in row] for row in kb] == [
        [("✓ Admin", "view:admin")], [("Iqtisodchi", "view:economist")], [("Rahbariyat", "view:leader")]]
    index.handle_update(press(OWNER, "view:analyst"))               # an old message still has the role that is gone
    assert edits[-1][1]["inline_keyboard"] == kb and index.auth.owner_view(index.q) == "admin"

    index.handle_update(press(OWNER, "view:leader"))
    assert edits[-1][0] == "Ko‘rinish: Rahbariyat"
    cmds = menus[-1][0][1]["commands"]
    assert [c["command"] for c in cmds] == ["today", "week", "app", "lang", "me"]   # a leader's, with /me
    assert fresh_db[-1][2]["reply_markup"]["inline_keyboard"][0][0]["web_app"]      # the leader's home
    index.handle_update(upd(OWNER, "/help"))                       # other commands: as a leader sees them
    assert "web_app" in fresh_db[-1][2]["reply_markup"]["inline_keyboard"][0][0]
    index.handle_update(upd(OWNER, "/me"))                          # the way back
    kb = fresh_db[-1][2]["reply_markup"]["inline_keyboard"]
    assert [b["text"] for row in kb for b in row if b["text"].startswith("✓")] == ["✓ Rahbariyat"]
    index.handle_update(press(OWNER, "view:admin"))
    assert [c["command"] for c in menus[-1][0][1]["commands"]][-1] == "setup"      # the owner's own again
    assert index.auth.owner_view(index.q) == "admin"
    index.handle_update(press(150, "view:leader"))                  # not the owner: nothing changes
    assert index.auth.owner_view(index.q) == "admin"
