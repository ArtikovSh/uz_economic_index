"""
Signing in from a plain browser (https://esm.pul-kredit.uz), on the own server only (WEB_LOGIN=on).

1. Login + password: the same account as in Telegram. The bot sends a 6-digit code to the
   Telegram account the login is bound to, so the login must have been used in Telegram once.
2. The code: valid for 2 minutes, one use, 5 tries. Right code -> a session cookie.

The session stands for that Telegram account: everything after it (role, view, block, expiry)
is checked exactly as for the Mini App. It ends after 8 hours idle or 24 hours in all, on
sign-out, with "Bu men emasman" in the bot, or as soon as the account is no longer bound to that
Telegram account (password reset, sign-out in Telegram, deletion).

The owner (BOT_ADMIN_ID) has no account: they sign in as "admin" with a browser password they
set in the Mini App; its code goes to their Telegram.

Only hashes are stored: of the challenge the browser holds, of the code (keyed by the challenge,
so a copy of the database cannot be brute-forced) and of the session cookie.
All functions take `q(sql, params=(), one=False)`, the app's query helper.
"""
import hashlib
import hmac
import json
import secrets

import _auth as auth

CODE_TTL_S = 120                     # the code works for 2 minutes
CODE_TRIES = 5                       # wrong codes before it is cancelled
RESEND_AFTER_S = 30                  # "send a new code" opens after this
CODES_MAX, CODES_WINDOW_MIN = 3, 10  # codes per Telegram account per window
IDLE_H, MAX_H = 8, 24                # a session ends after 8 h idle or 24 h in all
IP_MAX_FAILS, IP_LOCK_MIN = 20, 30   # wrong passwords or codes from one address
OWNER_LOGIN = "admin"
OWNER_KEY = "owner_web_password"     # bot_settings row: the owner's browser password (a hash)
COOKIE = "esm_session"

SCHEMA = """
create table if not exists web_challenges (
    id           text        primary key,          -- sha256 of the token the browser holds
    telegram_id  bigint      not null,
    account_id   bigint,                            -- null for the owner
    code_hash    text        not null,
    expires_at   timestamptz not null,
    tries        integer     not null default 0,
    sends        integer     not null default 1,
    sent_at      timestamptz not null default now(),
    used         boolean     not null default false,
    created_at   timestamptz not null default now()
);
create index if not exists idx_web_challenges_tg on web_challenges (telegram_id, created_at);
create table if not exists web_sessions (
    id            text        primary key,         -- sha256 of the cookie
    telegram_id   bigint      not null,
    account_id    bigint,                           -- null for the owner
    created_at    timestamptz not null default now(),
    last_seen_at  timestamptz not null default now(),
    ip            text,
    agent         text
);
create index if not exists idx_web_sessions_tg on web_sessions (telegram_id);
create table if not exists web_failures (
    ip            text        primary key,
    failures      integer     not null default 0,
    last_at       timestamptz not null default now(),
    locked_until  timestamptz
);
alter table web_challenges enable row level security;
alter table web_sessions   enable row level security;
alter table web_failures   enable row level security;
"""


def _h(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _code_hash(token, code):
    return hmac.new(token.encode(), code.encode(), hashlib.sha256).hexdigest()


def _new_code():
    return "%06d" % secrets.randbelow(10 ** 6)


# ------------------------------------------------------------ addresses ----
def _ip_locked(q, ip):
    row = q("select locked_until from web_failures where ip=%s", (ip,), one=True) if ip else None
    return bool(row and row["locked_until"] and row["locked_until"] > auth.now())


def _ip_fail(q, ip):
    if not ip:
        return
    q("""insert into web_failures (ip, failures, last_at) values (%s, 1, now())
         on conflict (ip) do update set
           failures = case when web_failures.last_at < now() - interval '1 hour'
                           then 1 else web_failures.failures + 1 end,
           last_at = now()""", (ip,))
    q("""update web_failures set locked_until = now() + make_interval(mins => %s)
         where ip=%s and failures >= %s""", (IP_LOCK_MIN, ip, IP_MAX_FAILS))


def _cleanup(q):
    q("delete from web_challenges where created_at < now() - interval '1 day'")
    q("""delete from web_sessions where last_seen_at < now() - make_interval(hours => %s)
           or created_at < now() - make_interval(hours => %s)""", (IDLE_H, MAX_H))
    q("delete from web_failures where last_at < now() - interval '1 day'")


# ------------------------------------------------------ owner password -----
def owner_password_set(q):
    row = q("select value from bot_settings where key=%s", (OWNER_KEY,), one=True)
    return bool(row and isinstance(row["value"], dict) and row["value"].get("hash"))


def set_owner_password(q, password, owner_id):
    """The owner's browser password (same rules as an admin-typed one). Ends their open sessions."""
    password = str(password or "")
    if auth.password_problems(password, OWNER_LOGIN):
        return {"ok": False, "error": "weak_password"}
    q("""insert into bot_settings (key, value) values (%s, %s::jsonb)
         on conflict (key) do update set value = excluded.value, changed_at = now()""",
      (OWNER_KEY, json.dumps({"hash": auth.hash_password(password)})))
    end_all(q, owner_id)
    return {"ok": True}


def _owner_hash(q):
    row = q("select value from bot_settings where key=%s", (OWNER_KEY,), one=True)
    return (row["value"].get("hash") if row and isinstance(row["value"], dict) else None) or None


# ------------------------------------------------------------- sign in -----
def _codes_left(q, tg_id):
    row = q("""select coalesce(sum(sends), 0) n from web_challenges
               where telegram_id=%s and created_at > now() - make_interval(mins => %s)""",
            (tg_id, CODES_WINDOW_MIN), one=True)
    return CODES_MAX - row["n"]


def start(q, login_name, password, ip, owner_id):
    """Step 1. {"ok", "token", "code", "telegram_id"} - the caller sends the code - or an error:
    invalid | locked | blocked | expired | not_bound | too_many. Unknown login and wrong password
    answer alike and take the same time."""
    _cleanup(q)
    login_name = auth._clean(login_name, 64).lower()
    password = str(password or "")[:128]
    if _ip_locked(q, ip):
        return {"ok": False, "error": "locked"}
    if owner_id and login_name == OWNER_LOGIN:
        stored = _owner_hash(q)
        if not auth.check_password(password, stored or auth._dummy_hash()) or not stored:
            _ip_fail(q, ip)
            return {"ok": False, "error": "invalid"}
        tg_id, acc_id = int(owner_id), None
    else:
        acc = q("select * from accounts where lower(login)=%s", (login_name,), one=True) if login_name else None
        if acc and acc["locked_until"] and acc["locked_until"] > auth.now():
            return {"ok": False, "error": "locked"}
        if not auth.check_password(password, acc["password_hash"] if acc else auth._dummy_hash()) or not acc:
            _ip_fail(q, ip)
            if acc:
                q("""update accounts set failed_logins = failed_logins + 1,
                       locked_until = case when failed_logins + 1 >= %s
                                           then now() + make_interval(mins => %s) else locked_until end
                     where id=%s""", (auth.LOGIN_MAX_FAILS, auth.LOGIN_LOCK_MIN, acc["id"]))
            return {"ok": False, "error": "invalid"}
        if acc["status"] == "blocked":
            return {"ok": False, "error": "blocked"}
        if auth._expired(acc):
            return {"ok": False, "error": "expired"}
        if not acc["telegram_id"]:
            return {"ok": False, "error": "not_bound"}
        q("update accounts set failed_logins=0, locked_until=null where id=%s", (acc["id"],))
        tg_id, acc_id = acc["telegram_id"], acc["id"]
    if _codes_left(q, tg_id) <= 0:
        return {"ok": False, "error": "too_many"}
    q("update web_challenges set used=true where telegram_id=%s and not used", (tg_id,))  # one at a time
    token, code = secrets.token_urlsafe(24), _new_code()
    q("""insert into web_challenges (id, telegram_id, account_id, code_hash, expires_at)
         values (%s, %s, %s, %s, now() + make_interval(secs => %s))""",
      (_h(token), tg_id, acc_id, _code_hash(token, code), CODE_TTL_S))
    return {"ok": True, "token": token, "code": code, "telegram_id": tg_id}


def _challenge(q, token):
    if not isinstance(token, str) or not 16 <= len(token) <= 64:
        return None
    return q("select *, expires_at <= now() as stale, sent_at > now() - make_interval(secs => %s) as recent "
             "from web_challenges where id=%s", (RESEND_AFTER_S, _h(token)), one=True)


def resend(q, token):
    """A new code for the same challenge: after 30 s, within the per-account limit."""
    ch = _challenge(q, token)
    if not ch or ch["used"]:
        return {"ok": False, "error": "no_challenge"}
    if ch["recent"]:
        return {"ok": False, "error": "wait"}
    if _codes_left(q, ch["telegram_id"]) <= 0:
        return {"ok": False, "error": "too_many"}
    code = _new_code()
    q("""update web_challenges set code_hash=%s, expires_at = now() + make_interval(secs => %s),
           tries=0, sends = sends + 1, sent_at = now() where id=%s""",
      (_code_hash(token, code), CODE_TTL_S, ch["id"]))
    return {"ok": True, "code": code, "telegram_id": ch["telegram_id"]}


def cancel(q, token):
    """The code could not be delivered: the challenge is closed."""
    q("update web_challenges set used=true where id=%s", (_h(token),))


def _still_bound(q, tg_id, acc_id, owner_id):
    if acc_id is None:
        return bool(owner_id) and str(tg_id) == str(owner_id)
    row = q("select 1 x from accounts where id=%s and telegram_id=%s", (acc_id, tg_id), one=True)
    return bool(row)


def verify(q, token, code, ip, agent, owner_id):
    """Step 2. {"ok", "session", "telegram_id"} or an error: no_challenge | code_expired | bad_code |
    locked. The code is cancelled after 5 wrong tries."""
    if _ip_locked(q, ip):
        return {"ok": False, "error": "locked"}
    ch = _challenge(q, token)
    if not ch or ch["used"]:
        return {"ok": False, "error": "no_challenge"}
    if ch["stale"] or ch["tries"] >= CODE_TRIES:
        return {"ok": False, "error": "code_expired"}
    code = "".join(ch_ for ch_ in str(code or "") if ch_.isdigit())[:6]
    if not hmac.compare_digest(_code_hash(token, code), ch["code_hash"]):
        _ip_fail(q, ip)
        row = q("update web_challenges set tries = tries + 1 where id=%s returning tries", (ch["id"],), one=True)
        return {"ok": False, "error": "code_expired" if row["tries"] >= CODE_TRIES else "bad_code",
                "tries_left": max(0, CODE_TRIES - row["tries"])}
    q("update web_challenges set used=true where id=%s", (ch["id"],))
    if not _still_bound(q, ch["telegram_id"], ch["account_id"], owner_id):
        return {"ok": False, "error": "no_challenge"}
    session = secrets.token_urlsafe(32)
    q("insert into web_sessions (id, telegram_id, account_id, ip, agent) values (%s, %s, %s, %s, %s)",
      (_h(session), ch["telegram_id"], ch["account_id"], (ip or "")[:64] or None, (agent or "")[:300] or None))
    return {"ok": True, "session": session, "telegram_id": ch["telegram_id"]}


# ------------------------------------------------------------- sessions ----
def session_user(q, session, owner_id):
    """The Telegram id a session cookie stands for, or None (unknown, idle, too old, unbound)."""
    if not isinstance(session, str) or not 32 <= len(session) <= 64:
        return None
    s = q("""select * from web_sessions where id=%s
               and last_seen_at > now() - make_interval(hours => %s)
               and created_at   > now() - make_interval(hours => %s)""",
          (_h(session), IDLE_H, MAX_H), one=True)
    if not s or not _still_bound(q, s["telegram_id"], s["account_id"], owner_id):
        return None
    q("update web_sessions set last_seen_at=now() where id=%s and last_seen_at < now() - interval '1 minute'",
      (s["id"],))
    return s["telegram_id"]


def end(q, session):
    if isinstance(session, str) and session:
        q("delete from web_sessions where id=%s", (_h(session),))
    return {"ok": True}


def end_all(q, tg_id):
    """Every browser session of a Telegram account ("Bu men emasman", a new owner password)."""
    row = q("""with gone as (delete from web_sessions where telegram_id=%s returning 1)
               select count(*) n from gone""", (tg_id,), one=True)
    q("update web_challenges set used=true where telegram_id=%s and not used", (tg_id,))
    return row["n"]


def device(agent):
    """'Chrome / Windows' from a User-Agent, for the sign-in notice."""
    a = agent or ""
    browser = next((name for key, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("YaBrowser", "Yandex"),
                                           ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
                                           ("Safari/", "Safari")) if key in a), "")
    system = next((name for key, name in (("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iPadOS"),
                                          ("Windows", "Windows"), ("Mac OS X", "macOS"),
                                          ("Linux", "Linux")) if key in a), "")
    return " / ".join(filter(None, (browser, system))) or "?"
