"""
Signing in from a plain browser (https://esm.pul-kredit.uz) without a login or a password, on the
own server only (WEB_LOGIN=on). Telegram says who the person is, as in the Mini App.

1. The page asks for a sign-in request (begin) and shows a QR code, a button and a two-digit
   number. The QR code and the button hold a link to the bot; the browser also gets a secret of
   its own, which is not in the link.
2. The person opens the link in Telegram and the bot asks which of three numbers the page shows
   (open_link, answer). Another number or "Bu men emasman" cancels the request.
3. The page has been asking all along (poll) and now gets a session cookie.

Why a number: a bare link could be sent to somebody else ("open this"), and their tap would let the
sender in as them. Only the person in front of the page sees the number. A link seen by others is
harmless: it can only confirm a sign-in, never receive it.

The session stands for that Telegram account: everything after it (role, view, block, expiry) is
checked exactly as for the Mini App. It ends after a week without use or 30 days in all, on
sign-out, with the button in the bot, or as soon as the account is no longer bound to that Telegram
account (sign-out in Telegram, a new link or password, deletion).

Only hashes of the tokens are stored. All functions take `q(sql, params=(), one=False)`, the app's
query helper.
"""
import hashlib
import random
import secrets

REQUEST_TTL_S = 180                      # a QR code works for 3 minutes
CONFIRMED_TTL_S = 300                    # once confirmed, the page has 5 minutes to come back from Telegram and ask
REQUESTS_MAX, REQUESTS_WINDOW_MIN = 60, 10   # sign-in pages per address (an office shares one)
IDLE_H, MAX_H = 7 * 24, 30 * 24          # a session ends after a week without use or 30 days in all
COOKIE = "esm_session"

SCHEMA = """
create table if not exists web_requests (
    no           bigserial   primary key,
    browser      text        not null unique,       -- sha256 of the secret the browser holds
    link         text        not null unique,       -- sha256 of the token in the link to the bot
    number       integer     not null,              -- on the page; to be picked in the bot
    state        text        not null default 'new' check (state in ('new','opened','ok','used','no')),
    telegram_id  bigint,                             -- who opened the link
    account_id   bigint,                             -- null for the owner
    expires_at   timestamptz not null,
    ip           text,
    agent        text,
    created_at   timestamptz not null default now()
);
create table if not exists web_sessions (
    id            text        primary key,          -- sha256 of the cookie
    telegram_id   bigint      not null,
    account_id    bigint,                            -- null for the owner
    created_at    timestamptz not null default now(),
    last_seen_at  timestamptz not null default now(),
    ip            text,
    agent         text
);
create index if not exists idx_web_sessions_tg on web_sessions (telegram_id);
alter table web_requests enable row level security;
alter table web_sessions enable row level security;
"""


def _h(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _token(value):
    """A token as it came from outside, or None when it cannot be one of ours."""
    return value if isinstance(value, str) and 16 <= len(value) <= 64 else None


def _cleanup(q):
    q("delete from web_requests where created_at < now() - interval '1 day'")
    q("""delete from web_sessions where last_seen_at < now() - make_interval(hours => %s)
           or created_at < now() - make_interval(hours => %s)""", (IDLE_H, MAX_H))


# ------------------------------------------------------------- sign in -----
def begin(q, ip, agent):
    """A new sign-in request: {"ok", "token" (the browser's secret), "link" (for the bot), "number"}
    or the error web_busy."""
    _cleanup(q)
    ip = (ip or "")[:64]
    recent = q("select count(*) n from web_requests where ip=%s and created_at > now() - make_interval(mins => %s)",
               (ip, REQUESTS_WINDOW_MIN), one=True)["n"]
    if recent >= REQUESTS_MAX:
        return {"ok": False, "error": "web_busy"}
    browser, link, number = secrets.token_urlsafe(32), secrets.token_urlsafe(24), 10 + secrets.randbelow(90)
    q("""insert into web_requests (browser, link, number, expires_at, ip, agent)
         values (%s, %s, %s, now() + make_interval(secs => %s), %s, %s)""",
      (_h(browser), _h(link), number, REQUEST_TTL_S, ip, (agent or "")[:300]))
    return {"ok": True, "token": browser, "link": link, "number": number}


def _choices(number, seed):
    """Three numbers to pick from, the right one among them. The same ones every time the link is
    opened, so opening it twice does not tell which is right."""
    rnd = random.Random(seed)
    out = {number}
    while len(out) < 3:
        out.add(rnd.randint(10, 99))
    out = sorted(out)
    rnd.shuffle(out)
    return out


def open_link(q, link, tg_id):
    """A signed-in person opened the link in the bot -> the request with the numbers to offer, or None:
    unknown, too old, already finished, or opened by somebody else."""
    if not _token(link):
        return None
    row = q("""update web_requests set state='opened', telegram_id=%s
               where link=%s and expires_at > now() and (state='new' or (state='opened' and telegram_id=%s))
               returning no, number, link, agent""", (tg_id, _h(link), tg_id), one=True)
    if row:
        row["choices"] = _choices(row.pop("number"), row.pop("link"))
    return row


def answer(q, no, tg_id, number, account_id):
    """Their pick in the bot (0 = "Bu men emasman") -> {"ok": was it the right number, "agent"}, or None
    when it is too late. One pick only: a wrong one cancels the request."""
    return q("""update web_requests set
                  state = case when number=%s then 'ok' else 'no' end, account_id=%s,
                  expires_at = greatest(expires_at, now() + make_interval(secs => %s))
                where no=%s and telegram_id=%s and state='opened' and expires_at > now()
                returning state='ok' as ok, agent""",
             (number, account_id, CONFIRMED_TTL_S, no, tg_id), one=True)


def _still_bound(q, tg_id, acc_id, owner_id):
    if acc_id is None:
        return bool(owner_id) and str(tg_id) == str(owner_id)
    return bool(q("select 1 x from accounts where id=%s and telegram_id=%s", (acc_id, tg_id), one=True))


def poll(q, token, ip, agent, owner_id):
    """The waiting page: {"ok", "state": new | opened}, then once {"ok", "session"}; or an error:
    web_expired | web_denied."""
    row = q("select *, expires_at <= now() as stale from web_requests where browser=%s",
            (_h(token),), one=True) if _token(token) else None
    if not row or row["state"] == "used":
        return {"ok": False, "error": "web_expired"}
    if row["state"] == "no":
        return {"ok": False, "error": "web_denied"}
    if row["stale"]:
        return {"ok": False, "error": "web_expired"}
    if row["state"] != "ok":
        return {"ok": True, "state": row["state"]}
    won = q("update web_requests set state='used' where no=%s and state='ok' returning no", (row["no"],), one=True)
    if not won or not _still_bound(q, row["telegram_id"], row["account_id"], owner_id):
        return {"ok": False, "error": "web_expired"}
    session = secrets.token_urlsafe(32)
    q("insert into web_sessions (id, telegram_id, account_id, ip, agent) values (%s, %s, %s, %s, %s)",
      (_h(session), row["telegram_id"], row["account_id"], (ip or "")[:64] or None, (agent or "")[:300] or None))
    return {"ok": True, "session": session}


def qr(text):
    """The QR code of a text for the page to draw: {"size", "path" (SVG, one unit a module)}, or None
    without the library: the button beside it does the same."""
    try:
        import segno
    except ImportError:
        return None
    rows = [bytes(r) for r in segno.make(text, error="m", micro=False).matrix]
    path = []
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            run = 0
            while x + run < len(row) and row[x + run]:
                run += 1
            if run:
                path.append(f"M{x} {y}h{run}v1h-{run}z")
            x += run or 1
    return {"size": len(rows), "path": "".join(path)}


# ------------------------------------------------------------- sessions ----
def session_user(q, session, owner_id):
    """The Telegram id a session cookie stands for, or None (unknown, idle, too old, unbound)."""
    if not _token(session):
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
    """Every browser session of a Telegram account (the button in the bot), and any request it is confirming."""
    row = q("""with gone as (delete from web_sessions where telegram_id=%s returning 1)
               select count(*) n from gone""", (tg_id,), one=True)
    q("update web_requests set state='no' where telegram_id=%s and state in ('opened','ok')", (tg_id,))
    return row["n"]


def device(agent):
    """'Chrome / Windows' from a User-Agent, for the bot's messages."""
    a = agent or ""
    browser = next((name for key, name in (("Edg/", "Edge"), ("OPR/", "Opera"), ("YaBrowser", "Yandex"),
                                           ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
                                           ("Safari/", "Safari")) if key in a), "")
    system = next((name for key, name in (("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iPadOS"),
                                          ("Windows", "Windows"), ("Mac OS X", "macOS"),
                                          ("Linux", "Linux")) if key in a), "")
    return " / ".join(filter(None, (browser, system))) or "?"
