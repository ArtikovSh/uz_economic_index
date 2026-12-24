"""An admin account looking through another role (accounts.view_role): the same picker as the
owner's, their own view, the way back always open, and the role itself never changes."""
import pytest

from test_auth import OWNER, U, admin_create, call, fresh_db, index, press, server, upd  # noqa: F401


@pytest.fixture(autouse=True)
def fresh_leader_db(fresh_db):
    index.q("drop table if exists leader_prefs")      # accounts CASCADE leaves the referencing table
    yield
    index.q("drop table if exists leader_prefs")
    index._SCHEMA_READY = False


def signed_in_admin(server, uid=160):
    acc = admin_create(server, role="admin")
    call(server, U(uid), "login", {"login": acc["account"]["login"], "password": acc["password"]})
    return acc["account"]


def test_admin_views_another_role_and_comes_back(server):
    acc = signed_in_admin(server)
    me = call(server, U(160))[1]["me"]
    assert (me["role"], me["real_role"], me["can_view"], me["owner"]) == ("admin", "admin", True, False)
    assert call(server, U(160), "view", {"role": "boss"})[0] == 400
    assert call(server, U(160), "view", {"role": "economist"})[1] == {"ok": True, "role": "economist"}
    me = call(server, U(160))[1]["me"]
    assert (me["role"], me["is_admin"], me["real_role"], me["can_view"]) == ("economist", False, "admin", True)
    assert call(server, U(160), "admin")[0] == 403                # as an economist sees it
    assert call(server, U(160), "view", {"role": "admin"})[0] == 200   # the way back
    assert call(server, U(160), "admin")[0] == 200
    row = index.q("select role, view_role from accounts where id=%s", (acc["id"],), one=True)
    assert (row["role"], row["view_role"]) == ("admin", None)      # the role itself never changed
    assert index.auth.owner_view(index.q) == "admin"               # the owner's view is separate


def test_views_are_per_admin_and_reset_on_a_new_role(server):
    acc = signed_in_admin(server)
    signed_in_admin(server, uid=161)
    call(server, U(160), "view", {"role": "economist"})
    assert call(server, U(161))[1]["me"]["role"] == "admin"       # another admin keeps their own view
    assert call(server, U(OWNER))[1]["me"]["role"] == "admin"
    assert call(server, U(OWNER), "role", {"id": acc["id"], "role": "economist"})[1]["ok"]
    me = call(server, U(160))[1]["me"]
    assert (me["role"], me["can_view"]) == ("economist", False)    # no longer an admin: own eyes, no picker
    assert call(server, U(160), "view", {"role": "admin"})[0] == 403


def test_admin_in_leader_view_has_own_choices(server):
    signed_in_admin(server)
    call(server, U(160), "view", {"role": "leader"})
    r = call(server, U(160))[1]
    assert r["me"]["role"] == "leader" and r["leader"]["ok"]
    body = {"channels": ["@daryo"], "topics": [], "onboarded": True}
    assert call(server, U(160), "prefs_set", body)[1]["prefs"] == {**body, "digest": True}
    assert call(server, U(OWNER), "view", {"role": "leader"})[0] == 200
    assert call(server, U(OWNER))[1]["prefs"]["channels"] == []    # the owner's own choices


def test_bot_admin_switches_view_and_can_sign_out(server, fresh_db, monkeypatch):
    edits, menus = [], []
    monkeypatch.setattr(index, "edit", lambda chat, mid, text, kb=None: edits.append((text, kb)))
    monkeypatch.setattr(index, "answer_cb", lambda cb_id, text=None: None)
    monkeypatch.setattr(index, "_tg_quiet", lambda calls: menus.append(calls))
    signed_in_admin(server)
    index.bot.set_lang(index.q, 160, "uz")
    index.handle_update(upd(160, "/me"))
    rows = fresh_db[-1][2]["reply_markup"]["inline_keyboard"]
    assert [r[0]["callback_data"] for r in rows[-2:]] == ["me:view", "me:logout"]   # both buttons
    index.handle_update(press(160, "view:leader"))
    assert edits[-1][0] == "Ko‘rinish: Rahbariyat"
    assert [c["command"] for c in menus[-1][0][1]["commands"]][-1] == "me"         # the way back
    index.handle_update(upd(160, "/me"))
    kb = fresh_db[-1][2]["reply_markup"]["inline_keyboard"]
    assert [b["text"] for row in kb for b in row if b["text"].startswith("✓")] == ["✓ Rahbariyat"]
    index.handle_update(press(160, "view:admin"))
    assert menus[-1][0][0] == "deleteMyCommands"                    # an admin's menus: the bot's defaults
    assert call(server, U(160))[1]["me"]["role"] == "admin"
    index.handle_update(press(170, "view:leader"))                  # not signed in: nothing changes
    assert index.auth.owner_view(index.q) == "admin"
