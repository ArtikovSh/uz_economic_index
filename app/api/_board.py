"""
The board widget (Bot API 10.4): one message per person with a day / week / month switch,
the Mini App's speedometer for leaders, EAI and ESI with a bar chart for everybody else.

The widget's HTML (_widgets/*.html, one per kind and language) never changes after it is sent;
its numbers travel as chat_data (at most 1024 bytes), so the bot updates the same message every
morning with editMessageWidgetData and the switch there moves to the new values. The HTML reads
them with TelegramWidget.chatData and redraws on the chatDataChanged event.
"""
import json
import zlib
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path

import _bot as bot
import _leader as leader

HTML_LIMIT, HTML_ZIPPED_LIMIT, DATA_LIMIT = 32768, 4096, 1024
HERE = Path(__file__).resolve().parent / "_widgets"
KINDS = ("kun", "hafta", "oy")
BARS = 7                                   # periods in the bar chart

LABELS = {
    "uz": {"tabs": ["Kun", "Hafta", "Oy"], "eai": "E’tibor (EAI), %", "esi": "Kayfiyat (ESI)",
           "n": ["oldingi kunga", "oldingi haftaga", "oldingi oyga"], "pp": "f.b.", "dec": ",",
           "prev": ["Oldingi kun", "Oldingi hafta", "Oldingi oy"], "change": "O‘zgarish", "pts": "ball",
           "none": "Xabar yo‘q", "tone": {"pos": "Ijobiy", "neu": "Neytral", "neg": "Salbiy"},
           "months": ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr",
                      "Noyabr", "Dekabr"],
           "short": ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"]},
    "ru": {"tabs": ["День", "Неделя", "Месяц"], "eai": "Внимание (EAI), %", "esi": "Настроение (ESI)",
           "n": ["к пред. дню", "к пред. неделе", "к пред. месяцу"], "pp": "п.п.", "dec": ",",
           "prev": ["Пред. день", "Пред. неделя", "Пред. месяц"], "change": "Изменение", "pts": "п.",
           "none": "Новостей нет", "tone": {"pos": "Позитив", "neu": "Нейтрально", "neg": "Негатив"},
           "months": ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь",
                      "Октябрь", "Ноябрь", "Декабрь"],
           "short": ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]},
    "en": {"tabs": ["Day", "Week", "Month"], "eai": "Attention (EAI), %", "esi": "Sentiment (ESI)",
           "n": ["vs previous day", "vs previous week", "vs previous month"], "pp": "pp", "dec": ".",
           "prev": ["Previous day", "Previous week", "Previous month"], "change": "Change", "pts": "pts",
           "none": "No posts", "tone": {"pos": "Positive", "neu": "Neutral", "neg": "Negative"},
           "months": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                      "October", "November", "December"],
           "short": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]},
}
# The two kinds of board: "leader", and "analyst" for everybody else. Each person's board is remembered
# under its kind (bot_users.board_key), so with another name they would all get a new board.
WIDGET_KEYS = {"analyst": ("tabs", "eai", "esi", "n", "pp", "dec"),
               "leader": ("tabs", "prev", "change", "pts", "none", "tone")}
HEIGHT = {"analyst": 256, "leader": 310}             # px: the content plus a little air


def html(role, lang):
    """The widget's HTML for a kind of board ('analyst' or 'leader') in a language, its labels built in."""
    labels = {k: LABELS[lang][k] for k in WIDGET_KEYS[role]}
    src = (HERE / f"{role}.html").read_text(encoding="utf-8")
    return src.replace("/*L*/{}", json.dumps(labels, ensure_ascii=False, separators=(",", ":")))


def fits(html_text, data):
    """Telegram's limits: HTML 32 KB and 4 KB zlib-compressed, data 1 KB."""
    raw = html_text.encode()
    return (len(raw) <= HTML_LIMIT and len(zlib.compress(raw, 9)) <= HTML_ZIPPED_LIMIT
            and len(data.encode()) <= DATA_LIMIT)


# ------------------------------------------------------------- periods -----
def _d(v):
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def previous(kind, start):
    start = _d(start)
    if kind == "kun":
        return start - timedelta(days=1)
    if kind == "hafta":
        return start - timedelta(days=7)
    return (start.replace(day=1) - timedelta(days=1)).replace(day=1)


def end_of(kind, start):
    start = _d(start)
    if kind == "kun":
        return start
    if kind == "hafta":
        return start + timedelta(days=6)
    return start.replace(day=monthrange(start.year, start.month)[1])


def label(kind, start, lang):
    """'1-dekabr', '23–29-noyabr', 'Noyabr' (no year: the board shows the latest periods)."""
    start = _d(start)
    if kind == "kun":
        return bot.day_label(start, lang, False)
    if kind == "oy":
        return LABELS[lang]["months"][start.month - 1]
    end = end_of(kind, start)
    if start.month == end.month:
        return f"{start.day}–{bot.day_label(end, lang, False)}"
    return f"{bot.day_label(start, lang, False)} – {bot.day_label(end, lang, False)}"


def tick(kind, start, lang):
    start = _d(start)
    return str(start.day) if kind == "kun" else f"{start.day}.{start.month}" if kind == "hafta" \
        else LABELS[lang]["short"][start.month - 1]


def _r(v):
    return None if v is None else round(float(v), 1)


# --------------------------------------------------------------- data -------
def analyst_data(q, lang):
    """Day, week and month: label, EAI and ESI with their changes, the last ESI values (bars)
    and their ticks, as the widget's chat_data; None when there is no closed day yet."""
    out = []
    for kind in KINDS:
        rows = q("""select start_date, eai, esi from indices where period_type=%s
                    order by start_date desc limit %s""", (kind, BARS + 1)) or []
        if not rows:
            if kind == "kun":
                return None
            continue
        cur, by_start = rows[0], {r["start_date"]: r for r in rows}
        prev = by_start.get(previous(kind, cur["start_date"]))
        delta = lambda key: (_r(float(cur[key]) - float(prev[key]))
                             if prev and cur[key] is not None and prev[key] is not None else None)
        starts = [cur["start_date"]]
        for _ in range(BARS - 1):
            starts.insert(0, previous(kind, starts[0]))
        out.append({"p": label(kind, cur["start_date"], lang), "e": _r(cur["eai"]), "de": delta("eai"),
                    "s": _r(cur["esi"]), "ds": delta("esi"),
                    "b": [_r(by_start[s]["esi"]) if s in by_start else None for s in starts],
                    "x": [tick(kind, s, lang) for s in starts]})
    return json.dumps({"d": out}, ensure_ascii=False, separators=(",", ":"))


def latest_starts(q):
    """The latest closed day, week and month (their first days), as the indices table has them."""
    out = {}
    for kind in KINDS:
        row = q("select max(start_date) s from indices where period_type=%s", (kind,), one=True)
        if row and row["s"]:
            out[kind] = row["s"]
    return out


def leader_data(q, prefs, lang, sql):
    """A leader's mood for the latest day, week and month by their own channels and topics, with
    the previous period's: [label, mood, previous mood] each; None when there is no closed day."""
    starts = latest_starts(q)
    if "kun" not in starts:
        return None
    stats = leader.leader_stats(q, prefs.get("channels") or [], sql)
    if not stats.get("ok"):
        return None
    topics = prefs.get("topics") if prefs.get("topics") is not None else ["central_bank"]
    topics = topics or list(leader.TOPIC_ORDER)
    out = []
    for kind in KINDS:
        if kind not in starts:
            continue
        s = _d(starts[kind])
        p = previous(kind, s)
        mood = lambda a: leader._period(stats, a, end_of(kind, a), topics)["mood"]
        out.append([label(kind, s, lang), mood(s), mood(p)])
    return json.dumps({"d": out}, ensure_ascii=False, separators=(",", ":"))
