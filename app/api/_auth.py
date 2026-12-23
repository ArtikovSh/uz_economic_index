"""
Access control for the bot and the Mini App: only people an admin let in can use them.

Telegram itself vouches for who a person is (Mini App initData, bot updates), so nobody needs a
login or a password: an admin lets a Telegram account in, and that verified identity is the session.

* Asking: a person sends an access request from the Mini App; an admin approves it with a role
  and a term, and that Telegram account is in at once (grant).
* Inviting: an admin makes an account and a one-time link to the bot; the first Telegram account
  to open it within a week is in (create_invite, accept_invite), and the admin is told who it was.
* Signing out unbinds the account; the same Telegram account comes back with one tap
  (quick_login), unless an admin has blocked, reset or moved the account in the meantime.
* The older way still works: an account with a login + password, shown once and stored only as a
  scrypt hash. The first successful sign-in binds it to that Telegram account, and it cannot be
  used from another one until it is signed out. Failed sign-ins are rate-limited per Telegram
  account and per login.
* BOT_ADMIN_ID is always an admin (the owner) and needs no account.
* The owner and every admin may look through another role ("view"): the app and the bot show
  what that role sees, and they can switch back from any view. Only the view changes.

All functions take `q(sql, params=(), one=False)`, the app's query helper.
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

import psycopg

ROLES = ("analyst", "economist", "admin", "leader")
TERMS = {"30": 30, "90": 90, "0": None}           # days; "0" = no expiry
LOGIN_RE = re.compile(r"[a-z][a-z0-9._-]{2,31}")  # the Mini App checks the same rules as you type
RESERVED_LOGINS = ("admin",)                       # the owner's display name
PASSWORD_MIN, PASSWORD_MAX = 8, 64
REASONS = ("access", "reset", "other")
TG_MAX_FAILS, TG_LOCK_MIN = 5, 15                 # per Telegram account
LOGIN_MAX_FAILS, LOGIN_LOCK_MIN = 10, 30          # per login
OPEN_REQUESTS_MAX = 3
NO_PASSWORD = ""                                   # password_hash of an account without one: nothing matches it
INVITE_DAYS = 7                                    # an unused invitation link stops working after this
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"   # no 0/O, 1/l/I

SCHEMA = """
create table if not exists accounts (
    id             bigserial primary key,
    login          text        not null unique,
    password_hash  text        not null,
    role           text        not null check (role in ('analyst','economist','admin','leader')),
    status         text        not null default 'active' check (status in ('active','blocked')),
    expires_at     timestamptz,
    telegram_id    bigint      unique,
    last_tg        bigint,                -- last Telegram account it was bound to (kept on sign-out)
    reserved_tg    bigint,
    tg_username    text,
    tg_name        text,
    full_name      text,
    organization   text,
    request_id     bigint,
    created_at     timestamptz not null default now(),
    created_by     bigint,
    bound_at       timestamptz,
    last_seen_at   timestamptz,
    failed_logins  integer     not null default 0,
    locked_until   timestamptz
);
create table if not exists access_requests (
    id             bigserial primary key,
    telegram_id    bigint      not null,
    tg_username    text,
    tg_name        text,
    full_name      text        not null,
    organization   text,
    reason         text        not null check (reason in ('access','reset','other')),
    message        text,
    status         text        not null default 'new' check (status in ('new','done','rejected')),
    created_at     timestamptz not null default now(),
    handled_at     timestamptz,
    handled_by     bigint
);
create index if not exists idx_requests_open on access_requests (status, created_at);
create table if not exists auth_failures (
    telegram_id    bigint primary key,
    failures       integer     not null default 0,
    last_at        timestamptz not null default now(),
    locked_until   timestamptz
);
-- an admin's chosen view (another role's eyes, to check what it sees); null = their own role
alter table accounts add column if not exists view_role text;
-- signing in without a password: the Telegram account that may come back with one tap after a
-- sign-out, and the one-time invitation link (its sha256)
alter table accounts add column if not exists quick_tg bigint;
alter table accounts add column if not exists invite_hash text;
alter table accounts add column if not exists invite_until timestamptz;
create unique index if not exists idx_accounts_invite on accounts (invite_hash);
-- (whoever was in, or was approved but had not signed in yet, before that column existed)
update accounts set quick_tg = coalesce(telegram_id, reserved_tg)
 where quick_tg is null and (telegram_id is not null or (reserved_tg is not null and bound_at is null));
alter table accounts        enable row level security;
alter table access_requests enable row level security;
alter table auth_failures   enable row level security;
"""


def now():
    return datetime.now(timezone.utc)


# ------------------------------------------------------------ passwords ----
def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return "scrypt$16384$8$1$%s$%s" % (base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def check_password(password, stored):
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt),
                              n=int(n), r=int(r), p=int(p), dklen=len(base64.b64decode(digest)))
        return hmac.compare_digest(calc, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


def new_password():
    """12 random characters in three groups of four, e.g. K7m4-Qx2p-9Ldw."""
    raw = "".join(secrets.choice(_ALPHABET) for _ in range(12))
    return "-".join(raw[i:i + 4] for i in range(0, 12, 4))


def password_problems(password, login=""):
    """Rules an admin-typed password breaks: length | mix (letter and digit) | space | login."""
    out = []
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        out.append("length")
    if not (re.search(r"[^\W\d_]", password) and re.search(r"\d", password)):
        out.append("mix")
    if re.search(r"\s", password):
        out.append("space")
    if login and login.lower() in password.lower():
        out.append("login")
    return out


def normalize_login(value):
    return str(value or "").strip().lower()[:64]


def login_status(q, name):
    """free | taken | bad for a login an admin typed (already normalised)."""
    if not LOGIN_RE.fullmatch(name) or name in RESERVED_LOGINS:
        return "bad"
    taken = q("select 1 x from accounts where lower(login)=%s", (name,), one=True)
    return "taken" if taken else "free"


_DUMMY_HASH = None


def _dummy_hash():
    """Checked when the login does not exist, so both cases take the same time."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_hex(8))
    return _DUMMY_HASH


# ------------------------------------------------------------- helpers -----
def _clean(value, limit):
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(value or ""))
    return " ".join(text.split())[:limit]


def _tg_name(user):
    return " ".join(filter(None, [user.get("first_name"), user.get("last_name")]))[:120]


def _expired(acc):
    return bool(acc.get("expires_at")) and acc["expires_at"] <= now()


def account_state(acc):
    """active (bound and valid) | pending (not signed in yet) | expired | blocked."""
    if acc["status"] == "blocked":
        return "blocked"
    if _expired(acc):
        return "expired"
    return "active" if acc.get("telegram_id") else "pending"


def next_login(q, role):
    rows = q("select login from accounts where login like %s", (role + ".%",)) or []
    nums = [int(m.group(1)) for r in rows
            if (m := re.fullmatch(re.escape(role) + r"\.(\d+)", r["login"]))]
    return "%s.%02d" % (role, (max(nums) + 1) if nums else 1)


# ------------------------------------------------------------- identity ----
VIEW_KEY = "owner_view"                            # bot_settings row: the owner's chosen view


def owner_view(q):
    """The role the owner sees the bot and the Mini App with (to check what each role sees);
    admin unless they picked another one."""
    try:
        row = q("select value from bot_settings where key=%s", (VIEW_KEY,), one=True)
    except psycopg.errors.UndefinedTable:          # before the bot's tables exist
        return "admin"
    role = row["value"].get("role") if row and isinstance(row["value"], dict) else None
    return role if role in ROLES else "admin"


def set_owner_view(q, role):
    """Only the view changes: the owner stays the owner, may switch again from any view,
    and no account is touched."""
    if role not in ROLES:
        return {"ok": False, "error": "bad_input"}
    q("""insert into bot_settings (key, value) values (%s, %s::jsonb)
         on conflict (key) do update set value = excluded.value, changed_at = now()""",
      (VIEW_KEY, json.dumps({"role": role})))
    return {"ok": True, "role": role}


def principal(q, tg_id, owner_id, seen=True):
    """(state, account) for a verified Telegram user; state: ok | login | blocked | expired.
    "role" is the role the app and the bot act on: for the owner and for admins, their chosen view.
    "real_role" is the account's own role, "can_view" whether they may switch views.
    `seen`: they are here themselves (not when the bot only writes to them)."""
    if owner_id and str(tg_id) == str(owner_id):
        role = owner_view(q)
        return "ok", {"id": None, "login": "admin", "role": role, "is_admin": role == "admin",
                      "owner": True, "real_role": "admin", "can_view": True, "expires_at": None}
    acc = q("select * from accounts where telegram_id=%s", (tg_id,), one=True)
    if not acc:
        return "login", None
    if acc["status"] == "blocked":
        return "blocked", acc
    if _expired(acc):
        return "expired", acc
    if seen:
        q("""update accounts set last_seen_at=now()
             where id=%s and (last_seen_at is null or last_seen_at < now() - interval '5 minutes')""", (acc["id"],))
    real = acc["role"]
    view = acc.get("view_role")
    acc["role"] = view if real == "admin" and view in ROLES else real
    acc["real_role"], acc["can_view"] = real, real == "admin"
    acc["is_admin"] = acc["role"] == "admin"
    acc["owner"] = False
    return "ok", acc


def set_view(q, acc, role):
    """Look through `role` (the owner or an admin): only the view changes, never the account's
    role or rights, and the way back is open from any view. Others: forbidden."""
    if not acc or not acc.get("can_view"):
        return {"ok": False, "error": "forbidden"}
    if acc.get("owner"):
        return set_owner_view(q, role)
    if role not in ROLES:
        return {"ok": False, "error": "bad_input"}
    row = q("update accounts set view_role=%s where id=%s and role='admin' returning id",
            (None if role == "admin" else role, acc["id"]), one=True)
    return {"ok": True, "role": role} if row else {"ok": False, "error": "forbidden"}


def _fail(q, tg_id, acc):
    q("""insert into auth_failures (telegram_id, failures, last_at) values (%s, 1, now())
         on conflict (telegram_id) do update set
           failures = case when auth_failures.last_at < now() - interval '1 hour'
                           then 1 else auth_failures.failures + 1 end,
           last_at = now()""", (tg_id,))
    q("""update auth_failures set locked_until = now() + make_interval(mins => %s)
         where telegram_id=%s and failures >= %s""", (TG_LOCK_MIN, tg_id, TG_MAX_FAILS))
    if acc:
        q("""update accounts set failed_logins = failed_logins + 1,
               locked_until = case when failed_logins + 1 >= %s
                                   then now() + make_interval(mins => %s) else locked_until end
             where id=%s""", (LOGIN_MAX_FAILS, LOGIN_LOCK_MIN, acc["id"]))


def login(q, tg_user, login_name, password):
    """Sign in and bind the account to this Telegram account. Returns {"ok": ..., "error": ...}."""
    tg_id = tg_user["id"]
    login_name = _clean(login_name, 64).lower()
    password = str(password or "")[:128]
    f = q("select locked_until from auth_failures where telegram_id=%s", (tg_id,), one=True)
    if f and f["locked_until"] and f["locked_until"] > now():
        return {"ok": False, "error": "locked"}
    acc = q("select * from accounts where lower(login)=%s", (login_name,), one=True) if login_name else None
    if acc and acc["locked_until"] and acc["locked_until"] > now():
        return {"ok": False, "error": "locked"}
    # an unknown login and an account without a password take the same time as a wrong password
    good = check_password(password, (acc and acc["password_hash"]) or _dummy_hash())
    if not acc or not acc["password_hash"] or not good:
        _fail(q, tg_id, acc)
        return {"ok": False, "error": "invalid"}
    if acc["status"] == "blocked":
        return {"ok": False, "error": "blocked"}
    if _expired(acc):
        return {"ok": False, "error": "expired"}
    if (acc["telegram_id"] and acc["telegram_id"] != tg_id) or \
            (acc["reserved_tg"] and acc["reserved_tg"] != tg_id):
        return {"ok": False, "error": "other_account"}
    _bind(q, acc["id"], tg_user)
    return {"ok": True}


def _bind(q, account_id, tg_user, seen=True):
    """From now on the account is this Telegram account's (one account per person), until they sign
    out or an admin moves it. `seen`: whether the person is here themselves (not when an admin
    approves their request)."""
    tg_id = tg_user["id"]
    q("""update accounts set telegram_id = nullif(telegram_id, %s), quick_tg = nullif(quick_tg, %s)
         where (telegram_id=%s or quick_tg=%s) and id<>%s""", (tg_id, tg_id, tg_id, tg_id, account_id))
    q("""update accounts set telegram_id=%s, last_tg=%s, quick_tg=%s, tg_username=%s, tg_name=%s, bound_at=now(),
           last_seen_at = case when %s then now() else last_seen_at end, failed_logins=0, locked_until=null,
           invite_hash=null, invite_until=null
         where id=%s""", (tg_id, tg_id, tg_id, tg_user.get("username"), _tg_name(tg_user), seen, account_id))
    q("delete from auth_failures where telegram_id=%s", (tg_id,))


def quick_account(q, tg_id):
    """The account this Telegram account signed out of and may open again with one tap, or None."""
    return q("""select * from accounts where quick_tg=%s and telegram_id is null and status='active'
                  and (expires_at is null or expires_at > now())
                order by bound_at desc nulls last limit 1""", (tg_id,), one=True)


def quick_login(q, tg_user):
    acc = quick_account(q, tg_user["id"])
    if not acc:
        return {"ok": False, "error": "no_access"}
    _bind(q, acc["id"], tg_user)
    return {"ok": True}


def logout(q, tg_id):
    q("update accounts set telegram_id=null where telegram_id=%s", (tg_id,))
    return {"ok": True}


# ------------------------------------------------------ access requests ----
def create_request(q, tg_user, data):
    full_name = _clean(data.get("full_name"), 80)
    if len(full_name) < 3:
        return {"ok": False, "error": "name"}
    reason = data.get("reason") if data.get("reason") in REASONS else "other"
    open_n = q("select count(*) n from access_requests where telegram_id=%s and status='new'",
               (tg_user["id"],), one=True)["n"]
    if open_n >= OPEN_REQUESTS_MAX:
        return {"ok": False, "error": "too_many"}
    row = q("""insert into access_requests
                 (telegram_id, tg_username, tg_name, full_name, organization, reason, message)
               values (%s,%s,%s,%s,%s,%s,%s) returning *""",
            (tg_user["id"], tg_user.get("username"), _tg_name(tg_user), full_name,
             _clean(data.get("organization"), 120) or None, reason,
             _clean(data.get("message"), 500) or None), one=True)
    return {"ok": True, "request": row}


def requester_account(q, tg_id):
    """The account a Telegram user has, last had or was given: shown with their request."""
    return q("""select * from accounts where telegram_id=%s or last_tg=%s or reserved_tg=%s
                order by (telegram_id = %s) desc nulls last, created_at desc limit 1""",
             (tg_id, tg_id, tg_id, tg_id), one=True)


def has_open_request(q, tg_id):
    """Whether they asked for access and wait for the answer (a question to the admin is not that)."""
    return bool(q("""select 1 x from access_requests
                     where telegram_id=%s and status='new' and reason in ('access','reset') limit 1""", (tg_id,), one=True))


# ---------------------------------------------------------------- admin ----
def overview(q):
    accounts = q("""select id, login, role, status, expires_at, telegram_id, tg_username, tg_name,
                           full_name, organization, created_at, bound_at, last_seen_at,
                           password_hash <> '' as has_password, invite_until
                    from accounts order by created_at desc, id desc""") or []
    for a in accounts:
        a["state"] = account_state(a)
        a["bound"] = bool(a.pop("telegram_id"))
    requests = q("""select id, telegram_id, tg_username, tg_name, full_name, organization,
                           reason, message, created_at
                    from access_requests where status='new' order by created_at desc""") or []
    for r in requests:
        acc = requester_account(q, r["telegram_id"])
        r["account"] = {"id": acc["id"], "login": acc["login"], "state": account_state(acc), "role": acc["role"],
                        "has_password": bool(acc["password_hash"])} if acc else None
    handled = q("""select id, tg_username, tg_name, full_name, organization, reason, message, status,
                          created_at, handled_at
                   from access_requests where status<>'new'
                   order by handled_at desc nulls last, id desc limit 20""") or []
    count = {s: sum(1 for a in accounts if a["state"] == s)
             for s in ("active", "pending", "expired", "blocked")}
    return {"ok": True, "accounts": accounts, "requests": requests, "handled": handled, "count": count,
            "next_login": {r: _next_from([a["login"] for a in accounts], r) for r in ROLES}}


def _next_from(logins, role):
    nums = [int(m.group(1)) for x in logins if (m := re.fullmatch(re.escape(role) + r"\.(\d+)", x))]
    return "%s.%02d" % (role, (max(nums) + 1) if nums else 1)


def _open_request(q, request_id):
    return q("select * from access_requests where id=%s and status='new'", (request_id,), one=True)


def create_account(q, admin_tg, role, term, login_name=None, password=None):
    """New login + password (returned once), for somebody who cannot open a link. The admin may type
    either; otherwise the login is the role's next number and the password is random."""
    if role not in ROLES or term not in TERMS:
        return {"ok": False, "error": "bad_input"}
    if login_name:
        login_name = normalize_login(login_name)
        state = login_status(q, login_name)
        if state != "free":
            return {"ok": False, "error": "login_taken" if state == "taken" else "bad_login"}
    if password is not None and password_problems(str(password), login_name or next_login(q, role)):
        return {"ok": False, "error": "weak_password"}
    password = str(password) if password is not None else new_password()
    row = _add_account(q, role, login_name, password_hash=hash_password(password), expires_at=_term_end(term),
                       created_by=admin_tg)
    if isinstance(row, str):
        return {"ok": False, "error": row}
    return {"ok": True, "account": row, "password": password}


def _term_end(term):
    days = TERMS[term]
    return now() + timedelta(days=days) if days else None


def _add_account(q, role, login_name=None, **cols):
    """Insert an account -> its row, or an error code. Without a typed login it takes the role's
    next number, and tries again when two admins race for it."""
    for _ in range(3):
        cols.update(role=role, login=login_name or next_login(q, role))
        try:
            return q(f"""insert into accounts ({", ".join(cols)}) values ({", ".join(["%s"] * len(cols))})
                         returning id, login, role, expires_at, full_name""", tuple(cols.values()), one=True)
        except psycopg.errors.UniqueViolation:
            if login_name:
                return "login_taken"
    return "busy"


# ------------------------------------------------- access without a password ----
def grant(q, admin_tg, request_id, role, term):
    """Let the person who asked in: their Telegram account works at once, with nothing to type. The
    account they already have (signed out, expired, blocked) is opened again with this role and
    term, else they get a new one. A password it had is dropped: only their Telegram account opens
    it now."""
    if role not in ROLES or term not in TERMS:
        return {"ok": False, "error": "bad_input"}
    req = _open_request(q, request_id)
    if not req:
        return {"ok": False, "error": "no_request"}
    tg_id = req["telegram_id"]
    if str(tg_id) == str(admin_tg):                      # an admin could take their own rights away
        return {"ok": False, "error": "self_role"}
    acc = q("""select id from accounts
               where telegram_id=%s or (telegram_id is null and (last_tg=%s or reserved_tg=%s))
               order by telegram_id nulls last, bound_at desc nulls last, id desc limit 1""",
            (tg_id, tg_id, tg_id), one=True)
    if acc:
        acc = q("""update accounts set role=%s, view_role=null, expires_at=%s, status='active', password_hash=%s,
                     full_name=%s, organization=coalesce(%s, organization), request_id=%s
                   where id=%s returning id, login, role, expires_at, full_name""",
                (role, _term_end(term), NO_PASSWORD, req["full_name"], req["organization"], req["id"], acc["id"]), one=True)
    else:
        acc = _add_account(q, role, password_hash=NO_PASSWORD, expires_at=_term_end(term), created_by=admin_tg,
                           full_name=req["full_name"], organization=req["organization"], request_id=req["id"])
        if isinstance(acc, str):
            return {"ok": False, "error": acc}
    _bind(q, acc["id"], {"id": tg_id, "username": req["tg_username"], "first_name": req["tg_name"]}, seen=False)
    q("""update access_requests set status='done', handled_at=now(), handled_by=%s
         where status='new' and (id=%s or (telegram_id=%s and reason in ('access','reset')))""",
      (admin_tg, req["id"], tg_id))
    return {"ok": True, "account": acc, "request": req}


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_invite(q, admin_tg, role, term, name=None):
    """A new account and the token of its one-time link (returned once; only its hash is stored)."""
    if role not in ROLES or term not in TERMS:
        return {"ok": False, "error": "bad_input"}
    token, until = secrets.token_urlsafe(24), now() + timedelta(days=INVITE_DAYS)
    row = _add_account(q, role, password_hash=NO_PASSWORD, expires_at=_term_end(term), created_by=admin_tg,
                       full_name=_clean(name, 80) or None, invite_hash=_token_hash(token), invite_until=until)
    if isinstance(row, str):
        return {"ok": False, "error": row}
    return {"ok": True, "account": row, "token": token, "until": until}


def renew_invite(q, account_id, admin_tg):
    """A new one-time link for an account whose link was lost or whose owner has a new Telegram
    account. The old link, the password and the Telegram account it was bound to stop working."""
    acc = (q("select id, telegram_id, status, expires_at from accounts where id=%s", (account_id,), one=True)
           if account_id else None)
    if not acc:
        return {"ok": False, "error": "not_found"}
    if acc["telegram_id"] is not None and str(acc["telegram_id"]) == str(admin_tg):
        return {"ok": False, "error": "self_link"}
    if acc["status"] == "blocked":
        return {"ok": False, "error": "blocked"}
    if _expired(acc):                                    # the link would let nobody in
        return {"ok": False, "error": "expired"}
    token = secrets.token_urlsafe(24)
    until = min(filter(None, (now() + timedelta(days=INVITE_DAYS), acc["expires_at"])))
    row = q("""update accounts set telegram_id=null, quick_tg=null, reserved_tg=null, password_hash=%s, failed_logins=0,
                 locked_until=null, created_by=%s, invite_hash=%s, invite_until=%s
               where id=%s returning id, login, role, expires_at, full_name""",
            (NO_PASSWORD, admin_tg, _token_hash(token), until, account_id), one=True)
    return {"ok": True, "account": row, "token": token, "until": until}


def accept_invite(q, tg_user, token):
    """Someone opened an invitation link: the account becomes this Telegram account's. A single
    statement takes the link, so of two people opening it only one gets in."""
    if not isinstance(token, str) or not 16 <= len(token) <= 64:
        return {"ok": False, "error": "bad_invite"}
    acc = q("""update accounts set invite_hash=null, invite_until=null
               where invite_hash=%s and invite_until > now() and telegram_id is null and status='active'
                 and (expires_at is null or expires_at > now())
               returning id, login, role, full_name, created_by""", (_token_hash(token),), one=True)
    if not acc:
        return {"ok": False, "error": "bad_invite"}
    _bind(q, acc["id"], tg_user)
    return {"ok": True, "account": acc}


def reset_password(q, account_id, password=None):
    """New password (typed by the admin or random); the account is unbound, so it must be signed in
    again with it: the one-tap way back is closed too."""
    acc = q("select login from accounts where id=%s", (account_id,), one=True) if account_id else None
    if not acc:
        return {"ok": False, "error": "not_found"}
    if password is not None and password_problems(str(password), acc["login"]):
        return {"ok": False, "error": "weak_password"}
    password = str(password) if password is not None else new_password()
    row = q("""update accounts set password_hash=%s, telegram_id=null, quick_tg=null, invite_hash=null,
                 invite_until=null, failed_logins=0, locked_until=null
               where id=%s returning id, login, role, expires_at""", (hash_password(password), account_id), one=True)
    return {"ok": True, "account": row, "password": password} if row else {"ok": False, "error": "not_found"}


def set_status(q, account_id, status):
    if status not in ("active", "blocked"):
        return {"ok": False, "error": "bad_input"}
    row = q("update accounts set status=%s where id=%s returning id, telegram_id",
            (status, account_id), one=True)
    return {"ok": bool(row), "account": row} if row else {"ok": False, "error": "not_found"}


def set_role(q, account_id, role, admin_tg):
    """A new role for an account; its login and password stay. An admin cannot change the role
    of the login they are signed in with (they could lock themselves out of the admin panel)."""
    if role not in ROLES:
        return {"ok": False, "error": "bad_input"}
    acc = q("select id, telegram_id from accounts where id=%s", (account_id,), one=True) if account_id else None
    if not acc:
        return {"ok": False, "error": "not_found"}
    if acc["telegram_id"] is not None and str(acc["telegram_id"]) == str(admin_tg):
        return {"ok": False, "error": "self_role"}
    row = q("update accounts set role=%s, view_role=null where id=%s returning id, login, role",   # a new role, own eyes
            (role, account_id), one=True)
    return {"ok": True, "account": row}


def extend(q, account_id, term):
    """Extend from the current end date if it is still ahead, else from today; "0" = no expiry."""
    if term not in TERMS:
        return {"ok": False, "error": "bad_input"}
    days = TERMS[term]
    row = q("""update accounts
               set expires_at = case when %s::int is null then null
                                     else greatest(now(), coalesce(expires_at, now())) + make_interval(days => %s::int) end
               where id=%s returning id, expires_at""", (days, days, account_id), one=True)
    return {"ok": True, "account": row} if row else {"ok": False, "error": "not_found"}


def delete_account(q, account_id, admin_tg):
    """Delete a login for good; an admin cannot delete the login they are signed in with."""
    acc = q("select id, telegram_id from accounts where id=%s", (account_id,), one=True)
    if not acc:
        return {"ok": False, "error": "not_found"}
    if acc["telegram_id"] is not None and str(acc["telegram_id"]) == str(admin_tg):
        return {"ok": False, "error": "self"}
    q("delete from accounts where id=%s", (account_id,))
    return {"ok": True, "account": acc}


def finish_request(q, admin_tg, request_id, status):
    """Close an open request: done (handled, nobody is told) or rejected (the caller tells them)."""
    row = q("""update access_requests set status=%s, handled_at=now(), handled_by=%s
               where id=%s and status='new' returning *""", (status, admin_tg, request_id), one=True)
    return {"ok": True, "request": row} if row else {"ok": False, "error": "no_request"}
