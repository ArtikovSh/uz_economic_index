"""
Single Vercel Python entrypoint (api/index.py) — the new Vercel runtime looks for
a default entrypoint name, so both endpoints live here and are dispatched by HTTP
method and header:
  * POST  /api/index             -> Telegram webhook (the bot)
  * POST  /api/index?action=...  -> Mini App actions: access request, sign in, admin panel
                                    (needs the X-Telegram-Init-Data header)
  * GET   /api/index             -> Mini App data JSON (needs X-Telegram-Init-Data),
                                    or a health message in a plain browser.
  * POST  /api/index?web=begin|poll|logout -> signing in from a plain browser, confirmed in the bot
                                    (_web.py; own server only, WEB_LOGIN=on; needs the X-ESM-Web header)
  * POST  /api/index?action=..., GET /api/index with X-ESM-Web -> the same actions and data for a
                                    browser session cookie
  * POST  /api/index?action=excel -> an admin's Excel file of a period (_excel.py): a browser gets the file
                                    itself, in Telegram the bot sends it to the chat
  * GET   /api/index?pic=<key>   -> a channel's picture (keep_pictures)
  * GET   /api/index?cron=digest -> morning summaries (Vercel cron or the own server's timer,
                                    needs CRON_SECRET; only where the bot's webhook points)

Index figures come from the `indices` table (one row per closed day / week / month /
quarter / year): EAI = % of non-ad posts that are economic, ESI = 100*(pos-neg)/econ.

Access: only people an admin let in can use the bot and the Mini App, by their Telegram account:
an approved request or an older login + password (_auth.py); BOT_ADMIN_ID is always the owner-admin.
Roles: economist / admin / leader.
Admins also manage the channel list the pipeline collects (_channels.py). The bot's words in
three languages are in _bot.py; /setup (_botsetup.py) configures its profile and icons.

Env: TELEGRAM_BOT_TOKEN, BOT_ADMIN_ID, SUPABASE_DB_URL, [WEBAPP_URL], [WEBHOOK_SECRET], [CRON_SECRET],
[WEB_LOGIN=on].
"""
from http.server import BaseHTTPRequestHandler
import hashlib
import hmac
import io
import json
import os
import re
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html import escape
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs, parse_qsl, urlparse

import psycopg
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _auth as auth  # noqa: E402  (helper modules next to this file, not endpoints)
import _board as board  # noqa: E402
import _bot as bot  # noqa: E402
import _botsetup as botsetup  # noqa: E402
import _channels as channels  # noqa: E402
import _excel as excel  # noqa: E402
import _leader as leader  # noqa: E402
import _web as web  # noqa: E402

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_ID = os.getenv("BOT_ADMIN_ID", "").strip()
DB_URL = os.getenv("SUPABASE_DB_URL") or os.getenv("DATABASE_URL") or ""
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
CRON_SECRET = os.getenv("CRON_SECRET", "").strip()     # Vercel sends it with its cron calls
WEB_LOGIN = os.getenv("WEB_LOGIN", "").strip().lower() == "on"   # browser sign-in: the own server only
DIGEST_MAX_AGE = 5                     # days: an older latest day is history, not news
LEADER_WEEK_HOUR = 10                  # Tashkent: leaders' weekly text comes an hour after the day's card
API = f"https://api.telegram.org/bot{BOT_TOKEN}"
TZ = "5 hours"
INIT_DATA_MAX_AGE = 24 * 3600          # Mini App initData older than this is rejected
TOPICS = {
    "prices_inflation": "Narx/inflatsiya", "currency_fx": "Valyuta/kurs",
    "fiscal": "Byudjet/soliq", "trade": "Tashqi savdo", "macro": "Makro",
    "central_bank": "Markaziy bank", "banking_finance": "Bank/moliya", "labour_income": "Mehnat/daromad",
    "energy_utility": "Energetika", "business": "Biznes", "transport": "Transport",
    "construction_realty": "Qurilish",
}
COUNTED = "is_economic and not is_ad and not is_foreign and not is_digest"
# Tashkent calendar day of a post, whatever the session time zone is
DAY = f"((date_utc at time zone 'UTC') + interval '{TZ}')::date"
# Tone as indicator.py sets it (labels.sentiment is a real, so compare as real)
POS, NEG = "sentiment > 0.15::real", "sentiment < -0.15::real"
# Days the pipeline has finalised (posts of other days may still carry old labels)
FINAL_DAYS = "(select start_date from indices where period_type='kun')"


# ------------------------------------------------------------------ database ---
_CONN = None
# On Vercel an instance runs one request at a time; on the own server (deploy/serve.py)
# requests run in parallel threads, so they take turns on the one connection.
_DB_LOCK = threading.RLock()


def _rows(cur):
    cols = [c.name for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _run(work):
    """work(cursor) on the process's one database connection. Opening a connection costs several
    round trips, more than the queries themselves, so it is kept while the instance lives; a
    connection the pooler dropped is reopened once. Autocommit: every statement stands alone."""
    global _CONN
    with _DB_LOCK:
        for attempt in (0, 1):
            if _CONN is None or _CONN.closed:
                _CONN = psycopg.connect(DB_URL, prepare_threshold=None, autocommit=True, connect_timeout=10)
            try:
                with _CONN.cursor() as cur:
                    return work(cur)
            except psycopg.OperationalError:
                try:
                    _CONN.close()
                except Exception:
                    pass
                _CONN = None
                if attempt:
                    raise


def q(sql, params=(), one=False):
    def work(cur):
        cur.execute(sql, params)
        if cur.description is None:
            return None
        rows = _rows(cur)
        return (rows[0] if rows else None) if one else rows
    return _run(work)


def q_many(*queries):
    """Several (sql, params) -> list of row lists."""
    def work(cur):
        out = []
        for sql, params in queries:
            cur.execute(sql, params)
            out.append(_rows(cur))
        return out
    return _run(work)


_SCHEMA_READY = False
TOPICS_OF = "coalesce(topics, array[primary_topic])"
# the pieces the leadership counts share with the posts endpoint (_leader.leader_stats)
LEADER_SQL = {"COUNTED": COUNTED, "DAY": DAY, "FINAL_DAYS": FINAL_DAYS, "NEG": NEG, "POS": POS, "TOPICS_OF": TOPICS_OF}


def ensure_schema():
    """Create the access-control and channel tables once per cold start (idempotent DDL)."""
    global _SCHEMA_READY
    if not _SCHEMA_READY:
        q(auth.SCHEMA)
        q(bot.SCHEMA)
        channels.ensure(q)
        q(leader.SCHEMA)
        q(web.SCHEMA)
        _SCHEMA_READY = True


def who(tg_user):
    """(state, account) of a verified Telegram user: ok | login | blocked | expired."""
    ensure_schema()
    return auth.principal(q, tg_user["id"], ADMIN_ID)


def me_json(acc):
    return {"login": acc["login"], "name": person(acc), "role": acc["role"], "is_admin": bool(acc.get("is_admin")),
            "owner": bool(acc.get("owner")), "can_view": bool(acc.get("can_view")),
            "real_role": acc.get("real_role") or acc["role"], "expires_at": acc.get("expires_at")}


def person(acc):
    """What an account without a password is called: its owner's name (its login is only a number).
    None for the others, which go by their login."""
    if acc.get("owner") or acc.get("password_hash"):
        return None
    return acc.get("full_name") or acc.get("tg_name") or None


# ------------------------------------------------------------------- telegram --
def send(chat_id, text, **kw):
    """Send a message; returns whether Telegram accepted it."""
    if not BOT_TOKEN:
        print("SEND SKIPPED: TELEGRAM_BOT_TOKEN is empty"); return False
    kw = {k: v for k, v in kw.items() if v is not None}   # drop None (e.g. reply_markup)
    try:
        r = requests.post(f"{API}/sendMessage", timeout=15, json={
            "chat_id": chat_id, "text": text, "parse_mode": "HTML",
            "disable_web_page_preview": True, **kw})
        if not r.ok:
            print(f"Telegram sendMessage FAILED {r.status_code}: {r.text[:300]}")
            if r.status_code == 403:                     # the user blocked the bot: stop the summaries
                q("update bot_users set blocked_bot=true where telegram_id=%s", (chat_id,))
        return r.ok
    except Exception as e:
        print("send error:", e)
        return False


def tg(method, params=None, files=None, timeout=30):
    """Any Bot API method -> its result; raises TgError with Telegram's description."""
    data = {k: json.dumps(v) if isinstance(v, (dict, list, bool)) else v for k, v in (params or {}).items()}
    try:
        r = requests.post(f"{API}/{method}", data=data, files=files, timeout=timeout)
        out = r.json()
    except (requests.RequestException, ValueError) as e:
        raise botsetup.TgError(type(e).__name__)
    if not out.get("ok"):
        raise botsetup.TgError(out.get("description") or str(r.status_code))
    return out["result"]


def edit(chat_id, mid, text, kb=None):
    if not BOT_TOKEN:
        return
    payload = {"chat_id": chat_id, "message_id": mid, "text": text,
               "parse_mode": "HTML", "disable_web_page_preview": True}
    if kb:
        payload["reply_markup"] = kb
    try:
        r = requests.post(f"{API}/editMessageText", json=payload, timeout=15)
        if not r.ok and "not modified" not in r.text:
            print("edit failed:", r.status_code, r.text[:200])
    except Exception as e:
        print("edit error:", e)


def answer_cb(cb_id, text=None):
    try:
        requests.post(f"{API}/answerCallbackQuery", timeout=10,
                      json={"callback_query_id": cb_id, **({"text": text} if text else {})})
    except Exception as e:
        print("answer_cb error:", e)


_EMOJI_IDS, _EMOJI_AT = None, 0.0
EMOJI_TTL = 300                        # seconds; /setup in one instance reaches the others this soon


def emoji():
    """Custom emoji ids saved by /setup, only if Telegram let the bot use them."""
    global _EMOJI_IDS, _EMOJI_AT
    if _EMOJI_IDS is None or time.time() - _EMOJI_AT > EMOJI_TTL:
        _EMOJI_AT = time.time()
        try:
            row = q("select value from bot_settings where key='emoji'", one=True)
        except psycopg.errors.UndefinedTable:
            row = None
        value = row["value"] if row else {}
        _EMOJI_IDS = value if value.get("ok") else {}
    return _EMOJI_IDS


def app_url(screen=""):
    """The Mini App, optionally on a screen (?screen=admin). A query parameter, not a #fragment:
    Telegram passes its launch data in the URL fragment."""
    return WEBAPP_URL.rstrip("/") + "/" + (f"?screen={screen}" if screen else "")


WEB = "web-"                            # what /start is given by the browser's sign-in page
_BOT_NAME = None


def bot_link(payload):
    """The link that opens the bot and sends it "/start <payload>" (Telegram allows 64 characters:
    A-Z a-z 0-9 _ -). Raises TgError when Telegram does not tell the bot's name."""
    global _BOT_NAME
    if not _BOT_NAME:
        _BOT_NAME = tg("getMe", timeout=10)["username"]
    return f"https://t.me/{_BOT_NAME}?start={payload}"


def app_kb(text, screen="", em=None, glyph="dashboard"):
    """One button that opens the Mini App."""
    if not WEBAPP_URL:
        return None
    return {"inline_keyboard": [[bot.button(text, em, glyph, "primary", web_app={"url": app_url(screen)})]]}


def main_kb(lang, em):
    # Telegram makes a row of two buttons as wide as twice its longest label: paired buttons
    # carry short labels so they never stick out of the message above them
    tr = lambda k: bot.tr(lang, k)
    rows = [[bot.button(tr("today_s"), em, "esi", callback_data="nav:today"),
             bot.button(tr("week_s"), em, "week", callback_data="nav:week")],
            [bot.button(tr("topics"), em, "topics", callback_data="nav:topics"),
             bot.button(tr("top_s"), em, "news", callback_data="nav:top")]]
    if WEBAPP_URL:
        rows.append([bot.button(tr("app"), em, "dashboard", "primary", web_app={"url": app_url()})])
    return {"inline_keyboard": rows}


def summary_kb(data, lang, em):
    """Under a daily or weekly card: the dashboard, its topics and posts, the other summary."""
    tr = lambda k: bot.tr(lang, k)
    rows = []
    if WEBAPP_URL:
        rows.append([bot.button(tr("open_app"), em, "dashboard", "primary", web_app={"url": app_url()})])
    ref = f"{data['kind']}:{data['start']}"
    rows.append([bot.button(tr("topics"), em, "topics", callback_data=f"nav:topics:{ref}"),
                 bot.button(tr("top_s"), em, "news", callback_data=f"nav:top:{ref}")])
    other = ("week", "week", "nav:week") if data["kind"] == "kun" else ("today", "esi", "nav:today")
    rows.append([bot.button(tr(other[0]), em, other[1], callback_data=other[2])])
    return {"inline_keyboard": rows}


def lang_kb(src):
    """Language choice; src says where it was opened: w = welcome, m = /me, p = /lang."""
    return {"inline_keyboard": [[{"text": bot.LANG_NAMES[c], "callback_data": f"lang:{c}:{src}"}]
                                for c in bot.LANGS]}         # one a row: three in a row outgrow /lang


def me_kb(lang, em, digest, acc):
    """/me: summaries on/off, language; the view for the owner and admins; sign-out for accounts."""
    tr = lambda k: bot.tr(lang, k)
    rows = [[bot.button(tr("digest_turn_off" if digest else "digest_turn_on"), em, "bell", callback_data="me:digest")],
            [bot.button(tr("lang_btn"), em, "globe", callback_data="me:lang")]]
    if acc.get("can_view"):
        rows.append([bot.button(bot.tr(lang, "view_btn", x=tr("roles")[acc["role"]]), em, "user", callback_data="me:view")])
    if not acc.get("owner"):
        rows.append([bot.button(tr("logout_btn"), callback_data="me:logout")])
    return {"inline_keyboard": rows}


def view_text(lang):
    return f"<b>{escape(bot.tr(lang, 'view_title'))}</b>\n{escape(bot.tr(lang, 'view_note'))}"


def view_kb(lang, current):
    """The choice of view (the owner, admins), one role a row; the current one is marked."""
    names = bot.tr(lang, "roles")
    return {"inline_keyboard": [[bot.button(("✓ " if r == current else "") + names[r], callback_data=f"view:{r}")]
                                for r in ("admin", "economist", "leader")]}


def switch_view(chat_id, frm, acc, role, lang, em, mid=None):
    """The owner or an admin picked a view in the bot: save it, set the chat's menus to match,
    and show that role's home. False when the role is unknown."""
    if not auth.set_view(q, acc, role)["ok"]:
        return False
    view_menus(chat_id, acc, role, lang)
    if mid:
        edit(chat_id, mid, escape(bot.tr(lang, "view_done", x=bot.tr(lang, "roles")[role])))
    state, acc = who(frm)
    home(chat_id, state, acc, lang, em)
    return True


# ------------------------------------------------------------- summaries -----
CARD_VERSION = 3                       # bump when the card design changes: cached uploads are per version
CARD_KEYS = ("kind", "start", "end", "eai", "esi", "d_eai", "d_esi", "nonad", "econ", "channels", "series")


def topics_card(data, lang):
    """The topics card's input: each topic's posts by tone and its share of ESI (the shares add up to ESI)."""
    econ = data["econ"] or 0
    rows = [{"name": bot.topic_name(lang, x["t"]), "pos": x["p"], "neu": x["n"] - x["p"] - x["g"], "neg": x["g"],
             "share": 100 * (x["wp"] - x["wg"]) / econ if econ else 0.0} for x in data["topics"]]
    return {"lang": lang, "kind": data["kind"], "start": data["start"], "end": data["end"],
            "esi": data["esi"], "rows": rows}


def render_card(data, lang, topics=False):
    """The summary or topics card as PNG bytes, or None (no renderer or it failed): the text goes alone."""
    try:
        import _card
        if topics:
            return _card.render_topics(topics_card(data, lang))
        return _card.render({**{k: data[k] for k in CARD_KEYS}, "lang": lang})
    except Exception as e:
        print("card error:", repr(e))
        return None


def _cached_photo(key, payload):
    """sendPhoto with the uploaded copy cached under `key` (bot_cards): True/False when tried, None
    when there is none to use, so the caller uploads. Telegram's file ids belong to the bot that
    uploaded them: after a token change (a new bot) the old ones are refused, so a refused id is
    dropped here and the card is uploaded again."""
    row = q("select file_id from bot_cards where kind=%s and period=%s and lang=%s", key, one=True)
    if not row:
        return None
    try:
        return bool(tg("sendPhoto", {**payload, "photo": row["file_id"]}))
    except botsetup.TgError as e:
        if "file identifier" not in str(e).lower():
            raise
        print("cached card refused, uploading again:", e)
        q("delete from bot_cards where kind=%s and period=%s and lang=%s", key)
        return None


def send_card(chat_id, data, lang, caption, kb, topics=False):
    """The card with its caption; each (card, period, language) is uploaded once, then reused."""
    key = (("topics-" if topics else "") + data["kind"], f"{data['period']}#v{CARD_VERSION}", lang)
    payload = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML", **({"reply_markup": kb} if kb else {})}
    try:
        sent = _cached_photo(key, payload)
        if sent is not None:
            return sent
        png = render_card(data, lang, topics)
        if png is None:
            return send(chat_id, caption, reply_markup=kb)
        msg = tg("sendPhoto", payload, files={"photo": ("card.png", png, "image/png")})
        q("""insert into bot_cards (kind, period, lang, file_id) values (%s,%s,%s,%s)
             on conflict (kind, period, lang) do nothing""", (*key, msg["photo"][-1]["file_id"]))
        return True
    except botsetup.TgError as e:
        print("sendPhoto failed:", e)
        if "blocked" in str(e) or "deactivated" in str(e):
            q("update bot_users set blocked_bot=true where telegram_id=%s", (chat_id,))
        return False


def leader_kb(lang):
    return app_kb(bot.tr(lang, "leader_more"))


LEADER_COMMANDS = ("today", "week", "app", "lang")


def set_chat_menu(chat_id, lang=None, extra=()):
    """With `lang` (a leader): the Web App menu button and the leader's short command list in this
    chat; without: Telegram's defaults again. Failures are ignored: the reply matters more.
    `extra`: commands added to a leader's list (/me for the owner and admins: the way back from that view)."""
    scope = {"type": "chat", "chat_id": chat_id}
    if lang:
        cmds = [{"command": c, "description": bot.tr(lang, "leader_menu") if c == "app" else bot.tr(lang, "cmd")[c]}
                for c in LEADER_COMMANDS + tuple(extra)]
        calls = [("setMyCommands", {"commands": cmds, "scope": scope})]
        if WEBAPP_URL:
            calls.append(("setChatMenuButton", {"chat_id": chat_id, "menu_button": {
                "type": "web_app", "text": bot.tr(lang, "leader_menu"), "web_app": {"url": app_url()}}}))
    else:
        calls = [("deleteMyCommands", {"scope": scope}), ("setChatMenuButton", {"chat_id": chat_id})]
    _tg_quiet(calls)


def view_menus(chat_id, acc, role, lang):
    """The chat after a change of view: a leader's menu and commands (with /me, the way back), or
    the person's own: an admin's are the bot's defaults, the owner's are the owner's commands (with
    /setup, as /setup made them) and the bot's default menu button."""
    if role == "leader":
        return set_chat_menu(chat_id, lang, extra=("me",))
    if not acc.get("owner"):
        return set_chat_menu(chat_id)
    own = [{"command": c, "description": bot.tr(lang, "cmd")[c]} for c in bot.COMMANDS + ("setup",)]
    _tg_quiet([("setMyCommands", {"commands": own, "scope": {"type": "chat", "chat_id": chat_id}}),
               ("setChatMenuButton", {"chat_id": chat_id})])


def _tg_quiet(calls):
    for method, params in calls:
        try:
            tg(method, params, timeout=3)
        except botsetup.TgError:
            pass


def send_leader_summary(chat_id, prefs, data, lang):
    """A leader's day (card; text when nothing economic) or week (text) by their own channels and
    topics; False when it could not be built or sent."""
    try:
        result = leader.leader_summary(q, {"channels": prefs["channels"] or [],
                                           "topics": prefs["topics"] if prefs["topics"] is not None else ["central_bank"]},
                                       data["kind"], data["start"], LEADER_SQL)
        caption = bot.leader_caption(result, lang)
    except Exception as e:                               # one leader's failure must not stop the rest
        print("leader summary error:", chat_id, repr(e))
        return False
    if data["kind"] == "hafta" or not result["econ"]:
        return send(chat_id, caption, reply_markup=leader_kb(lang))
    return send_leader_card(chat_id, result, lang, caption)


def send_leader_card(chat_id, data, lang, caption):
    """A personal daily card; the fingerprint prevents cache reuse across different preferences."""
    chosen = json.dumps([data["channels"], data["selected_topics"]], separators=(",", ":"), ensure_ascii=False)
    fingerprint = hashlib.sha256(chosen.encode()).hexdigest()[:16]
    key = ("leader", f"{data['kind']}:{data['start']}#v{CARD_VERSION}:{fingerprint}", lang)
    payload = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML", "reply_markup": leader_kb(lang)}
    try:
        sent = _cached_photo(key, payload)
        if sent is not None:
            return sent
        import _card
        try:
            png = _card.render_leader({**data, "lang": lang})
        except Exception as e:
            print("leader card error:", repr(e))
            return send(chat_id, caption, reply_markup=leader_kb(lang))
        msg = tg("sendPhoto", payload, files={"photo": ("leader.png", png, "image/png")})
        q("""insert into bot_cards (kind, period, lang, file_id) values (%s,%s,%s,%s)
             on conflict (kind, period, lang) do nothing""", (*key, msg["photo"][-1]["file_id"]))
        return True
    except botsetup.TgError as e:
        if "blocked" in str(e) or "deactivated" in str(e):
            q("update bot_users set blocked_bot=true where telegram_id=%s", (chat_id,))
        return False


# --------------------------------------------------------------- board -------
def board_data(role, lang, prefs=None):
    """The board's chat_data for a role, or None (no closed day yet, or it could not be built)."""
    try:
        if role == "leader":
            return board.leader_data(q, prefs or {}, lang, LEADER_SQL)
        return board.analyst_data(q, lang)
    except Exception as e:                               # the board never stops a summary
        print("board data error:", repr(e))
        return None


WIDGET_PAUSE = 86400                   # seconds: Telegram allows widgets only to some bots for now
_WIDGET_OFF_UNTIL = 0.0


def update_board(chat_id, role, lang, data, create=True):
    """The person's board widget: the same message gets the new numbers (editMessageWidgetData);
    without one, or when it is gone or of another role or language, a new one is sent and pinned
    (`create`: whether to send one). Returns whether the board shows `data` now."""
    global _WIDGET_OFF_UNTIL
    if not data or not BOT_TOKEN:
        return False
    key = f"{role}:{lang}"
    row = bot.user_row(q, chat_id) or {}
    if row.get("board_mid") and row.get("board_key") == key:
        try:
            tg("editMessageWidgetData", {"chat_id": chat_id, "message_id": row["board_mid"], "chat_data": data}, timeout=10)
            return True
        except botsetup.TgError as e:
            if "not modified" in str(e):
                return True
            print("board edit refused, sending a new one:", e)
    if not create or time.time() < _WIDGET_OFF_UNTIL:
        return False
    page = board.html(role, lang)
    if not board.fits(page, data):
        print("board too large:", key, len(page.encode()), len(data.encode()))
        return False
    try:
        msg = tg("sendWidget", {"chat_id": chat_id, "html": page, "height": board.HEIGHT[role], "chat_data": data,
                                "disable_notification": True}, timeout=15)
    except botsetup.TgError as e:
        print("sendWidget refused:", e)
        if "WIDGET_NOT_ALLOWED" in str(e):               # since 13 Nov 2026 general bots may not send widgets:
            _WIDGET_OFF_UNTIL = time.time() + WIDGET_PAUSE   # ask again tomorrow, not for every person
        return False
    mid = msg.get("message_id") if isinstance(msg, dict) else None
    if not mid:
        return False
    calls = [("pinChatMessage", {"chat_id": chat_id, "message_id": mid, "disable_notification": True})]
    if row.get("board_mid"):
        calls.insert(0, ("unpinChatMessage", {"chat_id": chat_id, "message_id": row["board_mid"]}))
    _tg_quiet(calls)
    q("""insert into bot_users (telegram_id, board_mid, board_key) values (%s, %s, %s)
         on conflict (telegram_id) do update set board_mid=excluded.board_mid, board_key=excluded.board_key""",
      (chat_id, mid, key))
    return True


def summary(kind, start=None):
    try:
        return bot.summary(q, kind, start)
    except psycopg.errors.UndefinedTable:              # before the pipeline's first DB sync
        return None


def send_summary(chat_id, kind, lang, em):
    data = summary(kind)
    if not data:
        return send(chat_id, bot.tr(lang, "no_data"))
    if kind == "kun" and not (bot.user_row(q, chat_id) or {}).get("board_mid"):
        update_board(chat_id, "analyst", lang, board_data("analyst", lang))
    return send_card(chat_id, data, lang, bot.caption(data, lang, em), summary_kb(data, lang, em))


def send_details(chat_id, what, ref, lang, em):
    """Topics or top posts of a summary's period (ref = 'kun:2026-10-05'), or of the latest day."""
    kind, _, start = (ref or "kun:").partition(":")
    data = summary(kind if kind in ("kun", "hafta") else "kun", _date(start) if start else None)
    if not data:
        return send(chat_id, bot.tr(lang, "no_data"))
    if what == "topics":
        if not data["topics"]:
            return send(chat_id, bot.tr(lang, "no_data"))
        return send_card(chat_id, data, lang, bot.topics_text(data, lang, em), None, topics=True)
    try:
        names = channels.titles(q)
    except psycopg.errors.UndefinedTable:
        names = channels.NAMES
    rows = bot.top_posts(q, data["start"], data["end"])
    return send(chat_id, bot.top_text(rows, data, lang, names, post_parts, em))


def webhook_here(host=""):
    """Is this deployment the bot's live one? Telegram sends the bot's updates to one address;
    the morning summaries go only from there. So while the bot moves between Vercel and its own
    server (deploy/cutover.sh), and after a move back, both can keep their timers and nobody
    gets a summary twice. `host`: the address this request came to. Without WEBAPP_URL there is
    nothing to compare with: True. Telegram unreachable -> TgError (no summary until it answers)."""
    if not WEBAPP_URL:
        return True
    hook = urlparse(tg("getWebhookInfo").get("url") or "").hostname
    return bool(hook) and hook in {urlparse(WEBAPP_URL).hostname, host.split(":")[0].lower()}


def run_digest(now=None):
    """Morning summaries (cron): the latest closed day, and the latest closed week when
    it is new, to every signed-in user and the owner who keep them on. Each goes once.
    `now`: Tashkent time (tests); leaders get the week only from LEADER_WEEK_HOUR."""
    ensure_schema()
    local = now or datetime.now(timezone.utc) + timedelta(hours=5)
    day, week = summary("kun"), summary("hafta")
    # only fresh periods: while the history is built month by month the latest day is old
    fresh = local.date() - timedelta(days=DIGEST_MAX_AGE)
    day = day if day and _date(day["start"]) >= fresh else None
    week = week if week and _date(week["end"]) >= fresh else None
    if not day and not week:
        return {"ok": True, "sent": 0}
    people = q("""select t.tg, b.lang, b.digest_day, b.digest_week
                  from (select telegram_id tg from accounts
                        where telegram_id is not null and status='active' and (expires_at is null or expires_at > now())
                        union select %s::bigint) t
                  left join bot_users b on b.telegram_id = t.tg
                  where t.tg is not null and coalesce(b.digest, true) and not coalesce(b.blocked_bot, false)
                    and not exists (select 1 from accounts a where a.telegram_id=t.tg and a.status='active'
                                    and a.role='leader' and (a.expires_at is null or a.expires_at > now()))""",
               (int(ADMIN_ID) if ADMIN_ID else None,)) or []
    em, sent, boards = emoji(), 0, {}
    for p in people:
        lang = p["lang"] or "uz"
        if day and not (p["digest_day"] and p["digest_day"] >= _date(day["start"])):   # a new day: the board
            if lang not in boards:                                                         # first (pinned), then the card
                boards[lang] = board_data("analyst", lang)
            update_board(p["tg"], "analyst", lang, boards[lang])
        for data, col in ((day, "digest_day"), (week, "digest_week")):
            start = _date(data["start"]) if data else None
            if not data or (p[col] and p[col] >= start):
                continue
            if send_card(p["tg"], data, lang, bot.caption(data, lang, em), summary_kb(data, lang, em)):
                sent += 1
                q(f"""insert into bot_users (telegram_id, {col}) values (%s, %s)
                      on conflict (telegram_id) do update set {col} = excluded.{col}""", (p["tg"], start))
    leaders = q("""select a.id, a.telegram_id tg, b.lang, b.digest_day, b.digest_week,
                          p.channels, p.topics
                   from accounts a join bot_users b on b.telegram_id=a.telegram_id
                   left join leader_prefs p on p.account_id=a.id
                   where a.role='leader' and a.status='active' and a.telegram_id is not null
                     and (a.expires_at is null or a.expires_at > now())
                     and b.digest and not b.blocked_bot""") or []
    # leaders: the day's card from 09:00, the closed week as a separate text from 10:00
    periods = [(day, "digest_day")] + ([(week, "digest_week")] if local.hour >= LEADER_WEEK_HOUR else [])
    for p in leaders:
        lang = p["lang"] or "uz"
        if day and not (p["digest_day"] and p["digest_day"] >= _date(day["start"])):
            update_board(p["tg"], "leader", lang, board_data("leader", lang, p))
        for data, col in periods:
            start = _date(data["start"]) if data else None
            if not data or (p[col] and p[col] >= start):
                continue
            if send_leader_summary(p["tg"], p, data, lang):
                sent += 1
                q(f"update bot_users set {col}=%s where telegram_id=%s", (start, p["tg"]))
    return {"ok": True, "sent": sent, "day": day and day["start"], "week": week and week["start"]}


# ------------------------------------------------------------- access ----------
OLD_ADMIN_CMDS = ("/pending", "/approve", "/setrole", "/block", "/users")


def gate_message(chat_id, state, lang, em=None):
    """(text, keyboard) for someone who is not in: ask for access, wait for the answer, come back
    with one tap after a sign-out, or write to the administrator (blocked, expired)."""
    if state == "login" and auth.quick_account(q, chat_id):
        return bot.gate_text("back", lang, em), {"inline_keyboard": [[
            bot.button(bot.tr(lang, "back_btn"), em, "login", "primary", callback_data="me:in")]]}
    if state == "login" and auth.has_open_request(q, chat_id):
        return bot.gate_text("wait", lang, em), None
    if not WEBAPP_URL:
        return bot.gate_text(state, lang, em) + "\n\n" + bot.tr(lang, "no_app"), None
    label, glyph = (bot.tr(lang, "contact_btn"), "user") if state in ("blocked", "expired") else (bot.tr(lang, "login_btn"), "login")
    return bot.gate_text(state, lang, em), app_kb(label, em=em, glyph=glyph)


def gate(chat_id, state, lang, em=None):
    text, kb = gate_message(chat_id, state, lang, em)
    return send(chat_id, text, reply_markup=kb)


def home_message(chat_id, acc, lang, em):
    if acc["role"] == "leader":
        return bot.leader_home_text(lang, digest_on(chat_id)), app_kb(bot.tr(lang, "leader_open"))
    return bot.home_text(lang, em), main_kb(lang, em)


def home(chat_id, state, acc, lang, em):
    if state != "ok":
        return gate(chat_id, state, lang, em)
    text, kb = home_message(chat_id, acc, lang, em)
    return send(chat_id, text, reply_markup=kb)


def digest_on(tg_id):
    row = bot.user_row(q, tg_id)
    return row["digest"] if row else True


def notify_new_request(req):
    """Tell the owner-admin about a new access request."""
    if not ADMIN_ID:
        return
    lang, em = bot.lang_of(q, {"id": int(ADMIN_ID)}), emoji()
    title, facts = bot.tr(lang, "new_request"), bot.request_facts(req, lang)
    text = bot.facts_text(title, facts, em, "user")
    if req.get("message"):
        text += f"\n\n{escape(req['message'])}"
    send(int(ADMIN_ID), text, reply_markup=app_kb(bot.tr(lang, "requests_btn"), "requests", em, "user"))


def welcome_after_login(user):
    """The bot tells a person that they are in (an approved request, a login) and shows what comes
    next. Returns whether the message was delivered."""
    state, acc = auth.principal(q, user["id"], ADMIN_ID, seen=False)
    if state != "ok":
        return False
    bot.remember(q, user["id"])
    lang, em = bot.lang_of(q, user), emoji()
    if acc["role"] == "leader":
        set_chat_menu(user["id"], lang)
        text, kb = home_message(user["id"], acc, lang, em)
    else:
        text = bot.activated_text(acc, lang, em)
        kb = {"inline_keyboard": [[bot.button(bot.tr(lang, "today_s"), em, "esi", callback_data="nav:today")]
                                  + ([bot.button(bot.tr(lang, "app"), em, "dashboard", "primary",
                                                 web_app={"url": app_url()})] if WEBAPP_URL else [])]}
    if kb and not (bot.user_row(q, user["id"]) or {}).get("lang"):   # they came straight to the app: no language chosen yet
        kb["inline_keyboard"].append([bot.button(bot.tr(lang, "lang_ask"), em, "globe", callback_data="lang:ask")])
    return send(user["id"], text, reply_markup=kb)


def come_back(user):
    """One tap after a sign-out: the same Telegram account opens its account again."""
    r = auth.quick_login(q, user)
    if r["ok"]:
        state, acc = who(user)
        if state == "ok" and acc["role"] == "leader":
            set_chat_menu(user["id"], bot.lang_of(q, user), extra=("me",) if acc.get("can_view") else ())
    return r


def web_host():
    """The address of the browser version, for the Mini App to show; None while it is switched off."""
    return urlparse(WEBAPP_URL).netloc or None if WEB_LOGIN else None


def web_facts(agent, lang):
    when = (datetime.now(timezone.utc) + timedelta(hours=5)).strftime("%d.%m.%Y %H:%M")
    return [(bot.tr(lang, "f_device"), web.device(agent)), (bot.tr(lang, "f_time"), when)]


def web_ask(chat_id, user, token, lang, em):
    """/start web-<token>: the browser's sign-in page was opened in Telegram. Which of three numbers
    does it show? Only the person looking at the page knows."""
    r = web.open_link(q, token, user["id"]) if WEB_LOGIN else None
    if not r:
        return send(chat_id, escape(bot.tr(lang, "web_gone")))
    kb = [[bot.button(str(n), callback_data=f"web:n:{r['no']}:{n}") for n in r["choices"]],
          [bot.button(bot.tr(lang, "web_not_me"), style="danger", callback_data=f"web:n:{r['no']}:0")]]
    text = bot.facts_text(bot.tr(lang, "web_title"), web_facts(r["agent"], lang), em, "lock")
    send(chat_id, f"{text}\n\n<b>{escape(bot.tr(lang, 'web_pick'))}</b>\n{escape(bot.tr(lang, 'web_pick_note'))}",
         reply_markup={"inline_keyboard": kb})


def web_answer(chat_id, mid, user, acc, parts, lang, em):
    """Their pick (web:n:<request>:<number>, 0 = "Bu men emasman"). The question turns into the answer; after a
    sign-in it keeps a button that closes the browser again."""
    no, number = (_int(x) for x in (parts + ["", ""])[2:4])
    r = None if not WEB_LOGIN or no is None or number is None else web.answer(q, no, user["id"], number, acc["id"])
    if not r:
        return edit(chat_id, mid, escape(bot.tr(lang, "web_gone")))
    if not r["ok"]:
        return edit(chat_id, mid, escape(bot.tr(lang, "web_wrong" if number else "web_refused")))
    edit(chat_id, mid, bot.facts_text(bot.tr(lang, "web_signed_in"), web_facts(r["agent"], lang), em, "check",
                                      bot.tr(lang, "web_back")),
         {"inline_keyboard": [[bot.button(bot.tr(lang, "web_off_btn"), callback_data="web:off")]]})


def handle_callback(cq):
    data = cq.get("data", "")
    frm = cq["from"]
    m = cq.get("message", {})
    chat_id = m.get("chat", {}).get("id")
    mid = m.get("message_id")
    ensure_schema()
    em = emoji()
    parts = data.split(":")
    if parts[0] == "lang":                               # anyone, signed in or not
        answer_cb(cq["id"])
        code, src = (parts + ["", ""])[1:3]
        if code == "ask":
            return send(chat_id, escape(bot.tr(bot.lang_of(q, frm), "pick")), reply_markup=lang_kb("p"))
        if not bot.set_lang(q, frm["id"], code):
            return
        state, acc = who(frm)
        if state == "ok" and acc["role"] == "leader":    # the menu button follows the language
            set_chat_menu(chat_id, code, extra=("me",) if acc.get("can_view") else ())
        if src == "w":                                   # the welcome, now in that language; then next step
            edit(chat_id, mid, bot.welcome_text(code, em, with_pick=False))
            return home(chat_id, state, acc, code, em)
        if src == "m" and state == "ok":
            on = digest_on(frm["id"])
            return edit(chat_id, mid, bot.me_text(acc, on, code, em), me_kb(code, em, on, acc))
        return edit(chat_id, mid, f"{escape(bot.tr(code, 'lang_title'))}: {bot.LANG_NAMES[code]}")
    if data == "me:in":                                  # back after a sign-out
        answer_cb(cq["id"])
        come_back(frm)
        state, acc = who(frm)
        lang = bot.lang_of(q, frm)
        return edit(chat_id, mid, *(home_message(chat_id, acc, lang, em) if state == "ok"
                                    else gate_message(chat_id, state, lang, em)))
    if data == "web:off":                                # the button after a browser sign-in: close them all
        answer_cb(cq["id"])
        web.end_all(q, frm["id"])
        lang = bot.lang_of(q, frm)
        try:                                             # the notice stays; its button turns off (Bot API 10.3)
            tg("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": mid, "reply_markup": {"inline_keyboard": [[
                {"text": bot.tr(lang, "web_off_btn"), "disabled": {}}]]}}, timeout=10)
        except botsetup.TgError:
            return edit(chat_id, mid, escape(bot.tr(lang, "web_ended")))
        return send(chat_id, escape(bot.tr(lang, "web_ended")))
    state, acc = who(frm)
    lang = bot.lang_of(q, frm)
    if state != "ok":
        answer_cb(cq["id"])
        return gate(chat_id, state, lang, em)
    if acc.get("can_view") and (data == "me:view" or parts[0] == "view"):   # from any view
        answer_cb(cq["id"])
        if parts[0] == "view" and switch_view(chat_id, frm, acc, parts[-1], lang, em, mid):
            return
        return edit(chat_id, mid, view_text(lang), view_kb(lang, acc["role"]))   # also for a role that is gone
    if parts[:2] == ["web", "n"]:
        answer_cb(cq["id"])
        return web_answer(chat_id, mid, frm, acc, parts, lang, em)
    if acc["role"] == "leader":
        answer_cb(cq["id"])
        return home(chat_id, state, acc, lang, em)
    if data == "me:digest":
        on = bot.toggle_digest(q, frm["id"])
        answer_cb(cq["id"], bot.tr(lang, "digest_done_on" if on else "digest_done_off"))
        return edit(chat_id, mid, bot.me_text(acc, on, lang, em), me_kb(lang, em, on, acc))
    answer_cb(cq["id"])
    if parts[0] == "nav":
        what = parts[1] if len(parts) > 1 else "today"
        if what in ("topics", "top"):
            return send_details(chat_id, what, ":".join(parts[2:4]), lang, em)
        return send_summary(chat_id, "hafta" if what == "week" else "kun", lang, em)   # also old "nav:chart"
    if data == "me:lang":
        return edit(chat_id, mid, bot.welcome_text(lang, em).rsplit("\n\n", 1)[1], lang_kb("m"))
    if data == "me:logout" and not acc.get("owner"):
        kb = {"inline_keyboard": [[bot.button(bot.tr(lang, "logout_yes"), style="danger", callback_data="me:out"),
                                   bot.button(bot.tr(lang, "cancel"), callback_data="me:back")]]}
        return edit(chat_id, mid, escape(bot.tr(lang, "logout_ask")), kb)
    if data == "me:out" and not acc.get("owner"):
        auth.logout(q, frm["id"])
        return edit(chat_id, mid, *gate_message(chat_id, "login", lang, em))
    if data == "me:back":
        on = digest_on(frm["id"])
        return edit(chat_id, mid, bot.me_text(acc, on, lang, em), me_kb(lang, em, on, acc))


def setup(chat_id, lang):
    """/setup: the bot's profile, menus and icons (owner only)."""
    global _EMOJI_IDS

    def fetch(url):
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        return r.content
    report = botsetup.run(tg, q, fetch, ADMIN_ID, lang, WEBAPP_URL.rstrip("/"), bool(CRON_SECRET))
    _EMOJI_IDS = None                                    # pick up the new icons
    send(chat_id, report)


def handle_update(update):
    if "callback_query" in update:
        return handle_callback(update["callback_query"])
    msg = update.get("message") or update.get("edited_message")
    if not msg or "text" not in msg or msg.get("chat", {}).get("type") != "private":
        return
    chat_id, user = msg["chat"]["id"], msg["from"]
    text = msg["text"].strip()
    cmd = text.split()[0].lower().split("@")[0] if text else ""
    ensure_schema()
    em = emoji()
    if cmd == "/start":
        payload = (text.split() + [""])[1]
        row = bot.user_row(q, user["id"])
        state, acc = who(user)
        if payload.startswith(WEB) and state == "ok":
            return web_ask(chat_id, user, payload[len(WEB):], bot.lang_of(q, user), em)
        if not row or not row["lang"]:                   # first visit: introduce the bot, ask the language
            bot.remember(q, user["id"])
            send(chat_id, bot.welcome_text(bot.detect(user), em), reply_markup=lang_kb("w"))
        else:
            home(chat_id, state, acc, row["lang"], em)
        if state == "ok" and not acc.get("owner"):       # after the reply: a leader's menu, or the defaults
            set_chat_menu(chat_id, ((row and row["lang"]) or "uz") if acc["role"] == "leader" else None,
                          extra=("me",) if acc.get("can_view") else ())
        return
    lang = bot.lang_of(q, user)
    if cmd == "/lang":
        return send(chat_id, bot.welcome_text(lang, em).rsplit("\n\n", 1)[1], reply_markup=lang_kb("p"))
    state, acc = who(user)
    if state != "ok":
        return gate(chat_id, state, lang, em)

    if cmd == "/logout":
        if acc.get("owner"):
            return send(chat_id, bot.tr(lang, "owner_stays"))
        auth.logout(q, user["id"])
        gate(chat_id, "login", lang, em)
        if acc["role"] == "leader":
            set_chat_menu(chat_id)
        return
    if cmd == "/me" and acc.get("can_view") and acc["role"] == "leader":   # the way back from that view
        return send(chat_id, view_text(lang), reply_markup=view_kb(lang, acc["role"]))
    if acc["role"] == "leader":
        if cmd in ("/today", "/week"):
            data = summary("kun" if cmd == "/today" else "hafta")
            if not data:
                return send(chat_id, bot.tr(lang, "no_data"))
            prefs = leader.prefs(q, acc["id"], user["id"])
            if cmd == "/today" and not (bot.user_row(q, chat_id) or {}).get("board_mid"):
                update_board(chat_id, "leader", lang, board_data("leader", lang, prefs))
            return (send_leader_summary(chat_id, prefs, data, lang)
                    or send(chat_id, bot.tr(lang, "no_data")))
        return home(chat_id, state, acc, lang, em)

    if cmd == "/help":
        return send(chat_id, bot.tr(lang, "help"))
    if cmd == "/me":
        on = digest_on(user["id"])
        return send(chat_id, bot.me_text(acc, on, lang, em),
                    reply_markup=me_kb(lang, em, on, acc))
    if cmd == "/setup" and acc.get("owner"):
        return setup(chat_id, lang)
    if cmd in OLD_ADMIN_CMDS and acc.get("is_admin"):
        return send(chat_id, bot.tr(lang, "admin_moved"),
                    reply_markup=app_kb(bot.tr(lang, "admin_btn"), "admin", em, "user"))
    if cmd == "/app":
        return send(chat_id, bot.home_text(lang, em), reply_markup=main_kb(lang, em))
    if cmd in ("/today", "/index"):
        return send_summary(chat_id, "kun", lang, em)
    if cmd == "/week":
        return send_summary(chat_id, "hafta", lang, em)
    if cmd in ("/top", "/topics"):
        return send_details(chat_id, cmd[1:], None, lang, em)
    send(chat_id, bot.tr(lang, "unknown"))


# ----------------------------------------------------------- Mini App data -----
def verify_init_data(init_data):
    if not init_data or not BOT_TOKEN:
        return None
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    recv = pairs.pop("hash", None)
    if not recv:
        return None
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, recv):
        return None
    try:
        if time.time() - int(pairs.get("auth_date", "0")) > INIT_DATA_MAX_AGE:
            return None                            # stale: a replayed old initData
        return json.loads(pairs.get("user", "{}"))
    except (ValueError, TypeError):
        return None


def _post_link(channel, mid):
    return f"https://t.me/{str(channel).lstrip('@')}/{mid}"


_STATS = (None, None)                  # (fingerprint, stats): the data changes about once a day


def build_stats():
    """Counts of every final day and their split by topic, kept while the final days and the
    active channels stay the same."""
    global _STATS
    try:
        mark = q("""select (select (count(*), max(period), sum(econ), sum(pos), sum(neg))::text
                             from indices where period_type='kun') i,
                           (select (count(*), max(coalesce(changed_at, added_at)),
                                    string_agg(photo_key, ',' order by handle))::text
                             from channels where active) c""", one=True)
    except psycopg.errors.UndefinedTable:
        mark = None
    if mark is not None and _STATS[0] == mark:
        return _STATS[1]
    out = _build_stats()
    if mark is not None:
        _STATS = (mark, out)
    return out


def _build_stats():
    """The Mini App sums days into weeks, months, quarters and years exactly as indicator.py
    does, so each figure equals the published Indekslar row (and open periods use the same
    arithmetic)."""
    try:
        days, chans, topics = q_many(
            ("""select period d, posts, nonad, econ, pos, neg from indices
                where period_type='kun' order by period""", None),
            (f"""select {DAY}::text d, channel, count(*) n, count(*) filter (where {COUNTED}) e
                 from posts where {DAY} in {FINAL_DAYS} group by 1, 2""", None),
            # a post counts in each of its topics; its share of ESI (wp, wg) is split between them
            (f"""select {DAY}::text d, t, count(*) n,
                        count(*) filter (where {POS}) p, count(*) filter (where {NEG}) g,
                        round(sum(case when {POS} then 1.0 / k else 0 end), 4)::float wp,
                        round(sum(case when {NEG} then 1.0 / k else 0 end), 4)::float wg
                 from (select *, cardinality({TOPICS_OF}) k from posts
                       where {COUNTED} and {DAY} in {FINAL_DAYS}) x, unnest({TOPICS_OF}) t
                 group by 1, 2""", None))
    except psycopg.errors.UndefinedTable:
        return {"days": [], "topics": [], "channels": [], "channels_total": 0}
    day_ix = {r["d"]: i for i, r in enumerate(days)}
    recent = {r["d"] for r in days[-30:]}
    per_day, per_channel, recent_channels = {}, {}, set()
    for r in chans:
        per_day[r["d"]] = per_day.get(r["d"], 0) + 1
        per_channel[r["channel"]] = per_channel.get(r["channel"], 0) + r["n"]
        if r["d"] in recent:
            recent_channels.add(r["channel"])
    try:
        names, pics = channels.titles(q), channels.pictures(q)
        active = [r["handle"] for r in channels.listing(q) if r["active"]]
    except psycopg.errors.UndefinedTable:
        names, pics, active = channels.NAMES, {}, []
    # every active channel is offered in the filters, also one added after the last final day
    for c in active:
        per_channel.setdefault(c, 0)
    chan_order = [c for c, _ in sorted(per_channel.items(), key=lambda x: -x[1])]
    chan_ix = {c: i for i, c in enumerate(chan_order)}
    return {
        # [day, posts, nonad, econ, pos, neg, channels collected]
        "days": [[r["d"], r["posts"], r["nonad"], r["econ"], r["pos"], r["neg"], per_day.get(r["d"], 0)]
                 for r in days],
        # [index into days, topic, counted posts, positive, negative, ESI share: positive, negative]
        "topics": [[day_ix[r["d"]], r["t"], r["n"], r["p"], r["g"], r["wp"], r["wg"]]
                   for r in topics if r["d"] in day_ix],
        "channels": [{"id": c, "name": names.get(c, str(c).lstrip("@")), "pic": pics.get(c)} for c in chan_order],
        # [index into days, index into channels, economic posts] (what the posts list shows)
        "chan_days": [[day_ix[r["d"]], chan_ix[r["channel"]], r["e"]] for r in chans if r["d"] in day_ix and r["e"]],
        "channels_total": len(recent_channels),
    }


_MD_LINK = re.compile(r"\[([^\]]*)\]\((?:https?|tg)://[^)]*\)")
_URL = re.compile(r"(?:https?://|t\.me/)\S+")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]")
_BOILERPLATE = re.compile(r"^(batafsil|батафсил|подробнее|подробно|читайте|читать далее|obuna|обуна бўл|подпис|"
                          r"subscribe|kanalimiz|каналимиз|bizni kuzating|бизни кузатинг|расмий саҳифа|"
                          r"катталар канали|распространите|будьте в курсе|яқинларингиз соғ|"
                          r"«?\w+»? канали обуначилари|@\w+$)", re.IGNORECASE)
# a channel's slogan after the text of a line: "@OPER_UZ – ОПЕРАТИВ ... КАНАЛИ!", "@SHOPIRLAR KANALI",
# "ДунёУз - Тв да кўрсатмайдиган хабарлар канали!", "Катталар канали @SHOPIRLAR га обуна бўлинг", "Батафсил ..."
_TAIL = re.compile(r"\s*(?:@\w{4,}\s*(?:[-–—][^\n]{0,80})?\s(?:kanali|канали)\W*|ДунёУз\s*-\s*Тв[^\n]*|"
                   r"Катталар канали[^\n]*|(?:^|(?<=[.!?…])\s)(?-i:Батафсил|Batafsil)\b[^\n]*)$", re.IGNORECASE)
_TAIL_WORDS = ("@", "дунёуз", "катталар канали", "батафсил", "batafsil")   # one of them is in every tail (_TAIL is slow)
_TAGS = re.compile(r"(?:^|\s)#\w+")                                  # "#Тезкор #Диққат" labels
_WORDS = re.compile(r"[^\s|•·*_—–-]")
_TWO_LETTERS = re.compile(r"\w\W*\w")
_EDGE = "|" + "".join(c for c in map(chr, range(0x3001)) if c.isspace())
# short lines that only ask to share the post or name the channel: "Яқинларга ҳам улашинг!",
# "Бу видеони аёлларга юбориб қўйинг.", "ГРУППАЛАРГА ТАРҚАТИБ ҚЎЯМИЗ.", "новостей вместе с @oblakouz"
_SHARE = re.compile(r"(?:юбориб|тарқатиб|yuborib|tarqatib)\W+(?:\w+\W+)?(?:қўй|қўя|qo.y|qo.ya)|"
                    r"\b(?:улашинг|юборинг|ulashing|yuboring)\b|@\w+\W*$", re.IGNORECASE)


def _clean_lines(raw):
    """Lines of a post for reading: no markdown, links, emoji, hashtags or channel footers."""
    lines = []
    for line in _EMOJI.sub("", str(raw or "")).splitlines():
        if not _WORDS.search(_URL.sub("", _MD_LINK.sub("", line))):
            continue                          # links only: "Telegram | Instagram", "Read more"
        line = _URL.sub("", re.sub(r"\*\*|__|~~|`", "", _MD_LINK.sub(r"\1", line)))
        if any(word in line.lower() for word in _TAIL_WORDS):
            line = _TAIL.sub("", line)
        line = _TAGS.sub(" ", line).lstrip(_EDGE).rstrip(_EDGE + "—–:")   # "#BREAKING | ..." -> "..."
        if not _TWO_LETTERS.search(line):
            continue                          # what a footer left: "К" of "ККатталар канали"
        if not _BOILERPLATE.match(line) and not (len(line) < 90 and _SHARE.search(line)):
            lines.append(" ".join(line.split()))
    return lines


def _cut(text, limit):
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(".,;:—– ") + "…"


def _same(a, b):
    key = lambda s: re.sub(r"[\W_]+", "", str(s)).lower()
    return bool(key(a)) and key(a) == key(b)


def post_parts(raw, body_limit=100, headline=None):
    """(headline, text) of a post, with at most `body_limit` characters of text. The model's
    headline (labels v6) wins: when it is the post's own first line the text is the rest, else
    the text is the whole post. Without one: the first line (or the first sentence of a
    one-line post) and the rest."""
    lines = _clean_lines(raw)
    head = _TAGS.sub(" ", " ".join(str(headline or "").split())).strip(" |:—–-")   # "#Тезкор" is no headline
    if head:
        head = " ".join(head.split())
        rest = lines[1:] if lines and _same(lines[0], head) else lines
        return _cut(head, 240), _cut(" ".join(rest), body_limit)
    if not lines:
        return "", ""
    head, rest = lines[0], " ".join(lines[1:])
    if not rest:
        m = re.match(r"(.{20,200}?[.!?…])\s+(.+)", head)
        if m:
            head, rest = m.group(1), m.group(2)
    return _cut(head, 240), _cut(rest, body_limit)


POST_ORDER = {"new": "date_utc desc, message_id desc", "old": "date_utc, message_id",
              "views": "views desc, date_utc desc"}
PAGE = 30


def _date(v):
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        return None


def posts_page(body, channel_limit=20):
    """Counted (economic) posts of final days, filtered and sorted, 30 per page."""
    lo, hi = _date(body.get("from")), _date(body.get("to"))
    if not lo or not hi:
        return {"ok": False, "error": "bad_input"}
    lo, hi = min(lo, hi), max(lo, hi)
    where, params = [COUNTED, f"{DAY} between %s and %s", f"{DAY} in {FINAL_DAYS}"], [lo, hi]
    topics = [t for t in body.get("topics") or [] if t in TOPICS]
    if topics:
        where.append(f"{TOPICS_OF} && %s::text[]"); params.append(topics)
    channels = [str(c) for c in body.get("channels") or [] if isinstance(c, str)][:channel_limit]
    if channels:
        where.append("channel = any(%s)"); params.append(channels)
    tone = body.get("tone")
    if tone in ("pos", "neg"):
        where.append(POS if tone == "pos" else NEG)
    elif tone == "neu":
        where.append(f"not ({POS}) and not ({NEG})")
    cond = " and ".join(where)
    offset = max(0, _int(body.get("offset")) or 0)
    queries = [(f"select count(*) n from posts where {cond}", params)]
    if not body.get("count_only"):
        queries.append((f"""select channel, message_id, date_utc, views, primary_topic, raw_text,
                                   {TOPICS_OF} ts, headline,
                                   case when {POS} then 1 when {NEG} then -1 else 0 end tone
                            from posts where {cond}
                            order by {POST_ORDER.get(body.get("sort"), POST_ORDER["new"])}
                            limit {PAGE} offset %s""", params + [offset]))
    try:
        total, *rows = q_many(*queries)
    except psycopg.errors.UndefinedTable:              # before the pipeline's first DB sync
        return {"ok": True, "total": 0, "items": [], "more": False}
    total = total[0]["n"]
    if body.get("count_only"):
        return {"ok": True, "total": total}
    items = []
    for r in rows[0]:
        local = r["date_utc"].astimezone(timezone.utc) + timedelta(hours=5)
        head, text = post_parts(r["raw_text"], 320, r["headline"])
        items.append({"ch": r["channel"], "at": local.strftime("%Y-%m-%dT%H:%M"), "v": r["views"],
                      "t": r["primary_topic"], "ts": list(r["ts"]), "s": r["tone"], "head": head, "text": text,
                      "link": _post_link(r["channel"], r["message_id"])})
    return {"ok": True, "total": total, "items": items, "more": offset + len(items) < total}


# ------------------------------------------------------------ Excel file ------
EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXCEL_WAIT = 45                        # seconds a second file waits for its turn: the server has one core
BOT_FILE_MAX = 50 * 1000 * 1000        # bytes: Telegram takes no larger file from a bot
_EXCEL_LOCK = threading.Lock()


def whole_post(raw, headline):
    """A post's headline and its whole text, line by line (post_parts gives an excerpt in one line)."""
    lines = _clean_lines(raw)
    head = post_parts("", 0, headline)[0] or (lines[0] if lines else "")
    return head, "\n".join(lines[1:] if lines and _same(lines[0], head) else lines)


def excel_file(body):
    """The Excel file of a period for an admin (_excel.py): {"file": bytes, "name", "caption"}."""
    lo, hi = _date(body.get("from")), _date(body.get("to"))
    if not lo or not hi:
        return {"ok": False, "error": "bad_input"}
    lo, hi = min(lo, hi), max(lo, hi)
    lang = body.get("lang") if body.get("lang") in excel.LANGS else "uz"
    if not _EXCEL_LOCK.acquire(timeout=EXCEL_WAIT):
        return {"ok": False, "error": "busy"}
    try:
        t0 = time.time()
        made = excel.build(DB_URL, lo, hi, lang, LEADER_SQL, whole_post, _post_link)
    finally:
        _EXCEL_LOCK.release()
    if not made:
        return {"ok": False, "error": "no_data"}
    data, n, base = made
    print(f"EXCEL {lo}..{hi} {lang}: {n} posts of {base or '-'}, {len(data) / 1e6:.1f} MB, {time.time() - t0:.1f} s")
    when = bot.day_label(lo, lang) if lo == hi else bot.range_label(lo, hi, lang)
    facts = [(bot.tr(lang, "excel_posts"), bot.num(n, lang))]
    if base is not None:
        facts.append((excel.WORDS[lang]["sheets"]["base"], bot.num(base, lang)))
    return {"ok": True, "file": data, "name": f"{bot.BRAND.replace(' ', '_')}_{lo}_{hi}.xlsx",
            "caption": bot.facts_text(when, facts)}


def send_file(chat_id, made):
    """A Mini App cannot save a file on a phone, so in Telegram the bot sends it to the chat."""
    if len(made["file"]) > BOT_FILE_MAX:
        return {"ok": False, "error": "excel_big"}
    try:
        tg("sendDocument", {"chat_id": chat_id, "caption": made["caption"], "parse_mode": "HTML"},
           files={"document": (made["name"], made["file"], EXCEL_TYPE)}, timeout=120)
        return {"ok": True}
    except botsetup.TgError as e:
        print("sendDocument failed:", e)
        return {"ok": False, "error": "excel_send"}


# ------------------------------------------------------- Mini App actions -----
def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _password(body):
    """The password an admin typed, or None for a random one."""
    pw = body.get("password")
    return pw if isinstance(pw, str) and pw else None


ERROR_CODES = {"invalid": 401, "locked": 429, "too_many": 429, "blocked": 403, "expired": 403,
               "other_account": 403, "forbidden": 403, "not_found": 404, "no_request": 404,
               "exists": 409, "last_channel": 409, "not_channel": 404,
               "tg_unavailable": 503, "login_taken": 409, "self": 409, "self_role": 409,
               "no_access": 403, "web_busy": 429, "web_expired": 410, "web_denied": 403,
               "web_off": 404, "unauthorized": 401, "no_data": 404, "busy": 503, "excel_big": 413, "excel_send": 502}
WEB_ONLY_TELEGRAM = ("login", "quick", "logout", "request")    # these change whose Telegram account it is


def channel_info(handle):
    """Title and picture of a public Telegram channel, from the Bot API (it answers for any public one)."""
    if not BOT_TOKEN:
        return {"ok": False, "error": "tg_unavailable"}
    try:
        r = requests.get(f"{API}/getChat", params={"chat_id": handle}, timeout=10)
        data = r.json()
    except (requests.RequestException, ValueError):
        return {"ok": False, "error": "tg_unavailable"}
    if not data.get("ok"):
        return {"ok": False, "error": "not_channel" if r.status_code in (400, 403) else "tg_unavailable"}
    chat = data["result"]
    if chat.get("type") != "channel":
        return {"ok": False, "error": "not_channel"}
    photo = chat.get("photo") or {}
    return {"ok": True, "title": chat.get("title") or handle,
            "photo": photo.get("small_file_id"), "photo_uid": photo.get("small_file_unique_id")}


# -------------------------------------------------------- channel pictures ----
PICTURE_EVERY = 24 * 3600              # seconds between two looks at the channels' pictures...
PICTURE_AGAIN = 15 * 60                # ...and after a failed one; four times longer after each next failure
PICTURE_SIDE = 160                     # pixels: Telegram's small chat photo, sharp enough for a 40 px circle
_PICTURES = {}                         # key -> JPEG, so that an open page does not ask the database 20 times


def small_jpeg(raw):
    """Whatever picture Telegram gave, as a small JPEG of our own."""
    from PIL import Image

    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im.thumbnail((PICTURE_SIDE, PICTURE_SIDE))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue()


def telegram_file(file_id):
    """The bytes of a file. Its address holds the bot's token, and so does the text of an error: never print them."""
    path = tg("getFile", {"file_id": file_id}, timeout=10)["file_path"]
    r = requests.get(f"{API.replace('/bot', '/file/bot', 1)}/{path}", timeout=10)
    if r.status_code != 200:
        raise botsetup.TgError(str(r.status_code))
    return r.content


def update_picture(handle, info):
    """Keeps a channel's picture as Telegram has it now (`info`: channel_info) -> "new", "same" or "failed"; after
    a failure the channel keeps the one it had."""
    try:
        if not info["ok"]:
            raise botsetup.TgError(info["error"])
        have = q("select photo_uid from channels where handle=%s", (handle,), one=True)["photo_uid"]
        if info.get("photo_uid") == have:
            return "same"
        jpeg = small_jpeg(telegram_file(info["photo"])) if info.get("photo") else None
        channels.set_picture(q, handle, info.get("photo_uid"), jpeg)
        return "new"
    except Exception as e:
        print("CHANNEL PICTURE failed:", handle, e if isinstance(e, botsetup.TgError) else type(e).__name__)
        return "failed"


def keep_pictures(wait=time.sleep):
    """The own server's background work (deploy/serve.py): the channels' pictures when it starts, then once a day."""
    again = PICTURE_AGAIN
    while True:
        try:
            ensure_schema()
            done = [update_picture(h, channel_info(h)) for h in leader.active(q)]
            print(f"CHANNEL PICTURES: {len(done)} channels, {done.count('new')} new, {done.count('failed')} failed")
            failed = "failed" in done
        except Exception as e:
            print("CHANNEL PICTURES failed:", type(e).__name__)
            failed = True
        wait(again if failed else PICTURE_EVERY)
        again = min(4 * again, PICTURE_EVERY) if failed else PICTURE_AGAIN


def app_action(user, action, body):
    """One Mini App action for a verified Telegram user -> (http code, json)."""
    if action == "login":
        r = auth.login(q, user, body.get("login"), body.get("password"))
        if r["ok"]:
            welcome_after_login(user)
    elif action == "quick":                           # back after a sign-out, nothing to type
        r = come_back(user)
    elif action == "lang":                            # the Mini App's language is the bot's too
        r = {"ok": bot.set_lang(q, user["id"], body.get("lang"))}
    elif action == "logout":
        r = auth.logout(q, user["id"])
    elif action == "request":
        r = auth.create_request(q, user, body)
        if r["ok"]:
            notify_new_request(r.pop("request"))
    else:
        state, acc = who(user)
        if state != "ok":
            r = {"ok": False, "error": "forbidden"}
        elif action == "view":                        # the owner's or an admin's view, from any view
            r = auth.set_view(q, acc, str(body.get("role") or ""))
            if r["ok"]:
                view_menus(user["id"], acc, r["role"], bot.lang_of(q, user))
        elif action == "posts":                       # any signed-in user
            r = posts_page(body, channel_limit=50 if acc.get("role") == "leader" else 20)
        elif action in ("prefs_set", "leader_stats", "digest"):
            if acc.get("role") != "leader":
                r = {"ok": False, "error": "forbidden"}
            elif action == "prefs_set":
                r = leader.set_prefs(q, acc["id"], user["id"], body, TOPICS)
            elif action == "leader_stats":
                r = leader.leader_stats(q, body.get("channels", []), LEADER_SQL)
            elif not isinstance(body.get("on"), bool):
                r = {"ok": False, "error": "bad_input"}
            else:
                r = bot.set_digest(q, user["id"], body["on"])
        elif not acc.get("is_admin"):
            r = {"ok": False, "error": "forbidden"}
        elif action == "admin":
            r = {**auth.overview(q), "channels": channels.listing(q)}
        elif action == "excel":                       # {"file": ...}: the handler hands it over
            r = excel_file(body)
        elif action == "channel_add":
            r = channels.add(q, user["id"], body.get("handle"), channel_info)
            if r["ok"]:
                update_picture(r["channel"]["handle"], r.pop("info"))
        elif action == "channel_rename":
            r = channels.rename(q, str(body.get("handle") or ""), body.get("name"))
        elif action == "channel_delete":
            r = channels.remove(q, str(body.get("handle") or ""))
        elif action in ("channel_pause", "channel_resume"):
            r = channels.set_active(q, str(body.get("handle") or ""), action == "channel_resume")
        elif action == "grant":                       # the person who asked is in at once
            r = auth.grant(q, user["id"], _int(body.get("request_id")), body.get("role"), str(body.get("term")))
            req = r.pop("request", None)
            if r["ok"]:
                r["delivered"] = bool(welcome_after_login({"id": req["telegram_id"]}))
        elif action == "check_login":
            r = {"ok": True, "state": auth.login_status(q, auth.normalize_login(body.get("login")))}
        elif action == "create":
            r = auth.create_account(q, user["id"], body.get("role"), str(body.get("term")), body.get("login") or None,
                                    _password(body))
        elif action == "reset":
            r = auth.reset_password(q, _int(body.get("id")), _password(body))
        elif action in ("block", "unblock"):
            r = auth.set_status(q, _int(body.get("id")), "blocked" if action == "block" else "active")
        elif action == "delete":
            r = auth.delete_account(q, _int(body.get("id")), user["id"])
        elif action == "extend":
            r = auth.extend(q, _int(body.get("id")), str(body.get("term")))
        elif action == "role":
            r = auth.set_role(q, _int(body.get("id")), str(body.get("role") or ""), user["id"])
        elif action in ("reject", "close"):           # close = handled, the requester is not told
            r = auth.finish_request(q, user["id"], _int(body.get("request_id")),
                                    "rejected" if action == "reject" else "done")
            req = r.pop("request", None)
            if r["ok"] and action == "reject":
                send(req["telegram_id"], bot.tr(bot.lang_of(q, {"id": req["telegram_id"]}), "rejected"))
        else:
            r = {"ok": False, "error": "unknown_action"}
    code = 200 if r.get("ok") else ERROR_CODES.get(r.get("error"), 400)
    return code, r


# ------------------------------------------------------ Vercel entry point -----
def _jsonable(v):
    """JSON value for what psycopg returns. Times go out as ISO 8601 with a 'T' and
    milliseconds: iOS Safari cannot parse str(datetime) ('2026-10-06 10:00:00+00:00')."""
    if isinstance(v, datetime):
        return v.isoformat(timespec="milliseconds")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return str(v)


class handler(BaseHTTPRequestHandler):
    def _json(self, code, obj, cookie=None):
        body = json.dumps(obj, ensure_ascii=False, default=_jsonable).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:                     # "" clears it
            self.send_header("Set-Cookie", f"{web.COOKIE}={cookie}; Path=/api; HttpOnly; Secure; "
                                           f"SameSite=Strict; Max-Age={web.MAX_H * 3600 if cookie else 0}")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, name, data):
        self.send_response(200)
        self.send_header("Content-Type", EXCEL_TYPE)
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _picture(self, key):
        """A channel's picture. Nobody is asked to sign in (an <img> cannot): only those the app gave the key to
        know it, and the picture is a public one anyway. It never changes under its key, so a browser keeps it."""
        data = _PICTURES.get(key)
        if not data and re.fullmatch(r"[0-9a-f]{32}", key):
            data = channels.picture(q, key)
            if data:
                _PICTURES[key] = data
        self.send_response(200 if data else 404)
        self.send_header("Content-Type", "image/jpeg" if data else "text/plain")
        self.send_header("Content-Length", str(len(data or b"")))
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if data else "no-store")
        self.end_headers()
        self.wfile.write(data or b"")

    def _user(self, init):
        user = verify_init_data(init)
        return user if user and "id" in user else None

    # ---------------------------------------------------- browser sessions ---
    def _cookie(self):
        try:
            jar = SimpleCookie(self.headers.get("Cookie") or "")
        except CookieError:
            return ""
        return jar[web.COOKIE].value if web.COOKIE in jar else ""

    def _ip(self):
        """The visitor's address: Caddy puts it last in X-Forwarded-For (it drops what clients send)."""
        fwd = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        return fwd or self.client_address[0]

    def _web_ok(self):
        """A browser call: sign-in is on, the custom header is there (another site cannot send it
        without CORS, which this API never allows) and the Origin, if sent, is this host."""
        if not WEB_LOGIN:
            return False
        origin = self.headers.get("Origin")
        return not origin or urlparse(origin).netloc == self.headers.get("Host", "")

    def _web_user(self):
        ensure_schema()
        tg_id = web.session_user(q, self._cookie(), ADMIN_ID)
        return {"id": tg_id} if tg_id else None

    def _web_step(self, step, body):
        ip, agent = self._ip(), self.headers.get("User-Agent", "")
        if step == "begin":
            try:
                link = bot_link(WEB)
            except botsetup.TgError:
                r = {"ok": False, "error": "tg_unavailable"}
            else:
                r = web.begin(q, ip, agent)
                if r["ok"]:
                    link += r["link"]
                    r = {"ok": True, "request": r["token"], "number": r["number"], "link": link, "qr": web.qr(link)}
        elif step == "poll":
            r = web.poll(q, body.get("request"), ip, agent, ADMIN_ID)
            if r.get("session"):
                return self._json(200, {"ok": True, "state": "in"}, cookie=r["session"])
        elif step == "logout":
            web.end(q, self._cookie())
            return self._json(200, {"ok": True}, cookie="")
        else:
            r = {"ok": False, "error": "unknown_action"}
        return self._json(200 if r.get("ok") else ERROR_CODES.get(r.get("error"), 400), r)

    def do_POST(self):
        init = self.headers.get("X-Telegram-Init-Data")
        if init is not None:                       # Mini App action
            return self._app_action(init)
        if self.headers.get("X-ESM-Web") is not None:  # the same, from a browser session
            return self._app_action(None)
        if WEBHOOK_SECRET and self.headers.get("X-Telegram-Bot-Api-Secret-Token") != WEBHOOK_SECRET:
            self.send_response(401); self.end_headers(); self.wfile.write(b"unauthorized"); return
        try:
            n = int(self.headers.get("content-length", 0))
            update = json.loads(self.rfile.read(n) or b"{}")
            msg = update.get("message") or {}
            print(f"UPDATE from {msg.get('from', {}).get('id')} "
                  f"| token={'set' if BOT_TOKEN else 'MISSING'} db={'set' if DB_URL else 'MISSING'} "
                  f"admin={'set' if ADMIN_ID else 'MISSING'}")
            handle_update(update)
        except Exception as e:
            import traceback
            print("HANDLE ERROR:", repr(e))
            traceback.print_exc()
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")

    def _app_action(self, init):
        try:
            n = int(self.headers.get("content-length", 0) or 0)
        except ValueError:
            n = 0
        if n > 16384:
            return self._json(413, {"ok": False, "error": "too_large"})
        raw = self.rfile.read(n) if n else b""     # read it before replying, or the client sees a reset
        browser = init is None
        if browser and not self._web_ok():
            return self._json(404, {"ok": False, "error": "web_off"})
        query = parse_qs(urlparse(self.path).query)
        step = query.get("web", [""])[0]
        user = None
        if not (browser and step):
            try:
                user = self._web_user() if browser else self._user(init)
            except Exception as e:
                print("SESSION ERROR:", repr(e))
                return self._json(500, {"ok": False, "error": "server"})
            if not user:
                return self._json(401, {"ok": False, "error": "unauthorized"})
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
        except ValueError:
            return self._json(400, {"ok": False, "error": "bad_json"})
        action = query.get("action", [""])[0] or str(body.get("action", ""))
        try:
            ensure_schema()
            if browser and step:
                return self._web_step(step, body)
            if browser and action in WEB_ONLY_TELEGRAM:
                return self._json(403, {"ok": False, "error": "forbidden"})
            code, out = app_action(user, action, body)
            if "file" in out:
                if browser:
                    return self._file(out["name"], out["file"])
                out = send_file(user["id"], out)
                code = 200 if out["ok"] else ERROR_CODES[out["error"]]
            return self._json(code, out)
        except ConnectionError:                    # the page was closed before its answer (a long Excel file)
            print("the browser left:", action)
        except Exception as e:
            print("ACTION ERROR:", action, repr(e))    # never logs the body (passwords)
            return self._json(500, {"ok": False, "error": "server"})

    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        if query.get("cron") == ["digest"]:
            return self._cron()
        if "health" in query:                     # deploy/setup.sh, health.yml: the database answers and its
            try:                                  # tables are up to date (a new release updates them right here)
                ensure_schema()
                q("select 1")
                return self._json(200, {"ok": True})
            except Exception as e:
                print("health error:", repr(e))
                return self._json(503, {"ok": False})
        if "pic" in query:
            try:
                ensure_schema()
                return self._picture(query["pic"][0])
            except Exception as e:
                print("PICTURE ERROR:", repr(e))
                return self._json(500, {"error": "server"})
        init = self.headers.get("X-Telegram-Init-Data", "")
        browser = not init and self.headers.get("X-ESM-Web") is not None
        if not init and not browser:
            self.send_response(200); self.end_headers()
            self.wfile.write(f"{bot.BRAND} bot is running.".encode())
            return
        if browser and not self._web_ok():
            return self._json(404, {"error": "web_off"})
        try:
            user = self._web_user() if browser else self._user(init)
        except Exception as e:
            print("SESSION ERROR:", repr(e))
            return self._json(500, {"error": "server"})
        if not user:
            if browser:                              # no session: the sign-in page
                return self._json(200, {"auth": "web_login"})
            return self._json(401, {"error": "unauthorized"})
        try:
            state, acc = who(user)
            lang = (bot.user_row(q, user["id"]) or {}).get("lang")
            if state != "ok":
                out = {"auth": state, "lang": lang, "request_open": auth.has_open_request(q, user["id"])}
                back = auth.quick_account(q, user["id"]) if state == "login" and not browser else None
                if back:                             # signed out here: the way back is one tap
                    out["quick"] = {"name": person(back) or back["login"], "role": back["role"]}
                return self._json(200, out)
            out = {"auth": "ok", "lang": lang, "me": me_json(acc), "web": web_host()}
            if acc.get("role") == "leader":
                prefs = leader.prefs(q, acc["id"], user["id"])
                return self._json(200, {**out, "prefs": prefs,
                                        "leader": leader.leader_stats(q, prefs["channels"], LEADER_SQL)})
            return self._json(200, {**out, "stats": build_stats()})
        except Exception as e:
            print("data error:", repr(e))
            return self._json(500, {"error": "server"})

    def _cron(self):
        """The morning summaries: Vercel cron (vercel.json) or the server's timer
        (deploy/uzei-digest.timer). Only with the CRON_SECRET, and only where the webhook points."""
        if not CRON_SECRET or not hmac.compare_digest(self.headers.get("Authorization", ""),
                                                      f"Bearer {CRON_SECRET}"):
            return self._json(401, {"ok": False, "error": "unauthorized"})
        try:
            if not webhook_here(self.headers.get("Host", "")):
                return self._json(200, {"ok": True, "sent": 0, "skipped": "webhook elsewhere"})
            return self._json(200, run_digest())
        except Exception as e:
            import traceback
            print("DIGEST ERROR:", repr(e))
            traceback.print_exc()
            return self._json(500, {"ok": False, "error": "server"})
