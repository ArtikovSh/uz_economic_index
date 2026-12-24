"""The Excel file an admin takes from the panel: the indices, the topics and the economic posts of a period; up to
three months also the full base, every collected post with why it is or is not in the index.

The tables and figures are those of the pipeline's own reports (report_tables.py: Google Sheets, the daily
workbook), read from the database; only closed periods are there, so a figure never changes later. Dates and
numbers are real Excel dates and numbers. A post's text is always text, also when it starts with "=".
"""
import io
from datetime import timedelta

import psycopg
import xlsxwriter

import _bot as bot

LANGS = ("uz", "ru", "en")
KINDS = ("kun", "hafta", "oy", "chorak", "yil")
CELL_MAX = 32767                       # characters Excel keeps in one cell
LINKS_MAX = 65530                      # clickable links Excel allows on one sheet; the rest stay plain text
BASE_DAYS = 92                         # the longest period with the full base (as in js/excel.js): a year of it is a
                                       # 55 MB file, more than a bot may send
WORDS = {
    "uz": {
        "sheets": {"kun": "Kunlik", "hafta": "Haftalik", "oy": "Oylik", "chorak": "Choraklik", "yil": "Yillik",
                   "topics": "Mavzular", "posts": "Xabarlar", "base": "Butun baza"},
        "date": "Sana", "weekday": "Hafta kuni", "period": "Davr", "start": "Boshlanish", "end": "Tugash",
        "days": "Kunlar", "days_all": "Kunlar (jami)", "all": "Jami xabarlar", "nonad": "Reklama emas",
        "econ": "Iqtisodiy", "pos": "Ijobiy", "neu": "Neytral", "neg": "Salbiy", "eai": "EAI, %", "esi": "ESI",
        "d_eai": "EAI farqi", "d_esi": "ESI farqi", "channels": "Kanallar", "topic": "Mavzu", "n": "Xabarlar",
        "t_esi": "Mavzu ESI", "share": "ESI’ga hissa", "time": "Vaqt", "channel": "Kanal", "head": "Sarlavha",
        "text": "Matn", "tone": "Ohang", "views": "Ko‘rishlar", "forwards": "Forwardlar", "link": "Havola",
        "counted": "Indeksda", "why": "Sabab", "yes": "ha", "no": "yo‘q", "ad": "reklama", "digest": "dayjest",
        "foreign": "xorijiy", "other": "iqtisodiy emas", "no_topic": "Iqtisodiy emas",
        "week": "{n}-hafta ({a}–{b})", "quarter": "{q} chorak {y}",
        "months": ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr",
                   "Noyabr", "Dekabr"],
    },
    "ru": {
        "sheets": {"kun": "По дням", "hafta": "По неделям", "oy": "По месяцам", "chorak": "По кварталам",
                   "yil": "По годам", "topics": "Темы", "posts": "Новости", "base": "Вся база"},
        "date": "Дата", "weekday": "День недели", "period": "Период", "start": "Начало", "end": "Конец",
        "days": "Дней", "days_all": "Дней всего", "all": "Всего новостей", "nonad": "Без рекламы",
        "econ": "Экономические", "pos": "Позитив", "neu": "Нейтрально", "neg": "Негатив", "eai": "EAI, %",
        "esi": "ESI", "d_eai": "Изменение EAI", "d_esi": "Изменение ESI", "channels": "Каналы", "topic": "Тема",
        "n": "Новости", "t_esi": "ESI темы", "share": "Вклад в ESI", "time": "Время", "channel": "Канал",
        "head": "Заголовок", "text": "Текст", "tone": "Тональность", "views": "Просмотры", "forwards": "Пересылки",
        "link": "Ссылка", "counted": "В индексе", "why": "Причина", "yes": "да", "no": "нет", "ad": "реклама",
        "digest": "дайджест", "foreign": "зарубежная", "other": "не экономическая", "no_topic": "Не экономика",
        "week": "{n}-я неделя ({a}–{b})", "quarter": "{q} квартал {y}",
        "months": ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь",
                   "Ноябрь", "Декабрь"],
    },
    "en": {
        "sheets": {"kun": "Daily", "hafta": "Weekly", "oy": "Monthly", "chorak": "Quarterly", "yil": "Yearly",
                   "topics": "Topics", "posts": "News", "base": "Full base"},
        "date": "Date", "weekday": "Weekday", "period": "Period", "start": "Start", "end": "End", "days": "Days",
        "days_all": "Days in period", "all": "All posts", "nonad": "Non-ad", "econ": "Economic", "pos": "Positive",
        "neu": "Neutral", "neg": "Negative", "eai": "EAI, %", "esi": "ESI", "d_eai": "EAI change",
        "d_esi": "ESI change", "channels": "Channels", "topic": "Topic", "n": "Posts", "t_esi": "Topic ESI",
        "share": "Share of ESI", "time": "Time", "channel": "Channel", "head": "Headline", "text": "Text",
        "tone": "Tone", "views": "Views", "forwards": "Forwards", "link": "Link", "counted": "In the index",
        "why": "Reason", "yes": "yes", "no": "no", "ad": "ad", "digest": "digest", "foreign": "foreign",
        "other": "not economic", "no_topic": "Not economic", "week": "Week {n} ({a}–{b})", "quarter": "{q} quarter {y}",
        "months": ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                   "October", "November", "December"],
    },
}
# column -> (kind of value, width); a header never gets less room than its own words
COLS = {
    "date": ("date", 12), "weekday": ("text", 14), "period": ("text", 30), "start": ("date", 12), "end": ("date", 12),
    "days": ("int", 9), "days_all": ("int", 9), "all": ("int", 9), "nonad": ("int", 9), "econ": ("int", 9),
    "pos": ("int", 9), "neu": ("int", 9), "neg": ("int", 9), "eai": ("share", 9), "esi": ("balance", 9),
    "d_eai": ("change", 9), "d_esi": ("change", 9), "channels": ("int", 9), "topic": ("text", 22), "n": ("int", 9),
    "t_esi": ("balance", 9), "share": ("balance", 9), "time": ("time", 8), "channel": ("text", 30),
    "head": ("long", 52), "text": ("long", 80), "tone": ("text", 13), "views": ("int", 13), "forwards": ("int", 11),
    "link": ("link", 42), "counted": ("text", 10), "why": ("text", 17),
}
COUNTS = ("all", "nonad", "econ", "pos", "neu", "neg")
DAY_COLS = ("date", "weekday", *COUNTS, "eai", "esi", "channels")
PERIOD_COLS = ("period", "start", "end", "days", "days_all", *COUNTS, "eai", "esi", "d_eai", "d_esi")
TOPIC_COLS = ("date", "topic", "n", "pos", "neu", "neg", "t_esi", "share")
POST_COLS = ("date", "time", "channel", "head", "text", "topic", "tone", "views", "forwards", "link")
BASE_COLS = (*POST_COLS[:7], "counted", "why", *POST_COLS[7:])
ROMAN = ("I", "II", "III", "IV")


def period_label(kind, start, end, w):
    if kind == "hafta":
        return w["week"].format(n=start.isocalendar()[1], b=f"{end:%d.%m.%Y}",
                                a=f"{start:%d.%m}" if start.year == end.year else f"{start:%d.%m.%Y}")
    if kind == "oy":
        return f"{w['months'][start.month - 1]} {start.year}"
    if kind == "chorak":
        return w["quarter"].format(q=ROMAN[(start.month - 1) // 3], y=start.year)
    return str(start.year)


def _change(now, before):
    return None if now is None or before is None else round(now - before, 1)


class _Sheet:
    """One table: a header that stays in sight, filters, a format per column; rows are written in order."""

    def __init__(self, book, formats, title, cols, w, height=None):
        self.ws = book.add_worksheet(title)
        self.cols, self.f, self.height, self.r, self.links = cols, formats, height, 0, 0
        for i, key in enumerate(cols):
            self.ws.set_column(i, i, max(COLS[key][1], len(w[key]) + 5))     # room for the filter's arrow
        self.ws.set_row(0, 22)
        for i, key in enumerate(cols):
            words = COLS[key][0] in ("text", "long", "link", "date", "time")
            self.ws.write_string(0, i, w[key], formats["head" if words else "head_num"])
        self.ws.freeze_panes(1, 0)
        self.ws.set_landscape()
        self.ws.set_paper(9)
        self.ws.fit_to_pages(1, 0)
        self.ws.repeat_rows(0)

    def add(self, values):
        self.r += 1
        if self.height:
            self.ws.set_row(self.r, self.height)
        for i, (key, v) in enumerate(zip(self.cols, values)):
            kind = COLS[key][0]
            if v is None or v == "":
                continue
            if kind in ("text", "long"):
                self.ws.write_string(self.r, i, v[:CELL_MAX], self.f[kind])
            elif kind == "link":
                self.links += 1
                if self.links <= LINKS_MAX:
                    self.ws.write_url(self.r, i, v, self.f["link"], v)
                else:
                    self.ws.write_string(self.r, i, v, self.f["text"])
            elif kind in ("date", "time"):
                self.ws.write_datetime(self.r, i, v, self.f[kind])
            else:
                self.ws.write_number(self.r, i, v, self.f[kind])

    def close(self):
        """The filters and the colours of the balances: teal above zero, orange below, as in the app."""
        self.ws.autofilter(0, 0, self.r, len(self.cols) - 1)
        for i, key in enumerate(self.cols):
            if COLS[key][0] == "balance" and self.r:
                for sign, look in ((">", "up"), ("<", "down")):
                    self.ws.conditional_format(1, i, self.r, i, {"type": "cell", "criteria": sign, "value": 0,
                                                                 "format": self.f[look]})


def _formats(book):
    top, right = {"valign": "top"}, {"align": "right", "indent": 2}    # numbers end under their header's last letter
    number, signed = {**top, **right}, "+0.0;-0.0;0.0"
    head = {"bold": True, "valign": "vcenter", "bg_color": "#E8EEFC", "font_color": "#1A378F", "bottom": 1,
            "bottom_color": "#BFD0F7"}
    looks = {
        "head": head, "head_num": {**head, **right},
        "text": top, "long": {**top, "text_wrap": True}, "link": {**top, "font_color": "#2449C2", "underline": 1},
        "date": {**top, "num_format": "dd.mm.yyyy", "align": "left"},
        "time": {**top, "num_format": "hh:mm", "align": "left"},
        "int": {**number, "num_format": "#,##0"}, "share": {**number, "num_format": "0.0"},
        "balance": {**number, "num_format": signed}, "change": {**number, "num_format": signed},
        "up": {"font_color": "#0E7490"}, "down": {"font_color": "#C2410C"},
    }
    return {name: book.add_format(look) for name, look in looks.items()}


def build(db_url, lo, hi, lang, sql, parts, link):
    """(the .xlsx file, how many economic posts are in it, how many posts its full base has or None) for the days
    lo..hi; None when no final day is among them.

    `sql`: the pieces every count shares (index.LEADER_SQL); `parts(raw, headline)`: a post's headline and whole
    text; `link(channel, id)`: its address. Everything is read in one transaction on its own connection: a sync
    in between cannot make the tables disagree, and the app's other requests do not wait."""
    w, day = WORDS[lang], sql["DAY"]
    out = io.BytesIO()
    with psycopg.connect(db_url, prepare_threshold=None, connect_timeout=10) as db:
        db.isolation_level, db.read_only = psycopg.IsolationLevel.REPEATABLE_READ, True
        periods = db.execute("""select period_type, start_date, end_date, days, days_expected, posts, nonad, econ,
                                       pos, neu, neg, eai, esi from indices order by start_date""").fetchall()
        final = [r[1] for r in periods if r[0] == "kun"]
        if not any(lo <= d <= hi for d in final):
            return None
        first, last = final[0], final[-1]
        # a longer period belongs to the file when all its days that have data were chosen
        inside = lambda a, b: max(a, first) >= lo and min(b, last) <= hi
        chosen = f"{day} between %s and %s and {day} in {sql['FINAL_DAYS']}"
        # day -> (channels that posted, economic posts)
        of_day = {d: (c, n) for d, c, n in db.execute(f"""
            select {day}, count(distinct channel), count(*) filter (where {sql['COUNTED']})
            from posts where {chosen} group by 1""", (lo, hi))}
        topics = db.execute(f"""
            select d, t, count(*), count(*) filter (where s = 1), count(*) filter (where s = -1), sum(s / k::float8)
            from (select {day} d, {sql['TOPICS_OF']} ts, cardinality({sql['TOPICS_OF']}) k,
                         case when {sql['POS']} then 1 when {sql['NEG']} then -1 else 0 end s
                  from posts where {sql['COUNTED']} and {chosen}) x, unnest(ts) t
            group by 1, 2 order by 1, 3 desc, 2""", (lo, hi)).fetchall()

        # constant_memory: rows go to a temporary file as they come, so a year of posts takes little memory
        book = xlsxwriter.Workbook(out, {"constant_memory": True})
        book.set_properties({"title": bot.BRAND, "author": bot.BRAND})
        f = _formats(book)
        for kind in KINDS:
            rows = [r[1:] for r in periods if r[0] == kind]
            if not any(inside(a, b) for a, b, *_ in rows):
                continue                                   # no closed month in a week's file: no empty sheet
            sheet = _Sheet(book, f, w["sheets"][kind], DAY_COLS if kind == "kun" else PERIOD_COLS, w)
            by_end = {r[1]: r for r in rows}
            for a, b, days, expected, *counts, eai, esi in rows:
                if not inside(a, b):
                    continue
                eai, esi = (None if x is None else round(float(x), 1) for x in (eai, esi))
                if kind == "kun":
                    sheet.add([a, bot.WEEKDAYS[lang][a.weekday()], *counts, eai, esi, of_day.get(a, (0, 0))[0]])
                else:
                    before = by_end.get(a - timedelta(days=1), [None] * 12)
                    sheet.add([period_label(kind, a, b, w), a, b, days, expected, *counts, eai, esi,
                               _change(eai, before[10]), _change(esi, before[11])])
            sheet.close()

        sheet = _Sheet(book, f, w["sheets"]["topics"], TOPIC_COLS, w)
        for d, t, n, pos, neg, share in topics:
            sheet.add([d, bot.topic_name(lang, t), n, pos, n - pos - neg, neg, round(100 * (pos - neg) / n, 1),
                       100 * share / of_day[d][1]])
        sheet.close()

        # the posts, read once: the economic ones and, on its own sheet, the full base
        tones = {1: w["pos"].lower(), 0: w["neu"].lower(), -1: w["neg"].lower()}
        names = {"non_economic": w["no_topic"]}
        whole = (hi - lo).days < BASE_DAYS
        sheet = _Sheet(book, f, w["sheets"]["posts"], POST_COLS, w, height=30)      # two lines of a post in sight
        base = _Sheet(book, f, w["sheets"]["base"], BASE_COLS, w, height=30) if whole else None
        with db.cursor(name="excel") as cur:
            cur.itersize = 2000
            cur.execute(f"""select (date_utc at time zone 'UTC') + interval '5 hours', channel, message_id, headline,
                                   raw_text, {sql['TOPICS_OF']}, views, forwards,
                                   case when {sql['POS']} then 1 when {sql['NEG']} then -1 else 0 end,
                                   case when {sql['COUNTED']} then null when is_ad then 'ad' when is_digest then 'digest'
                                        when is_foreign then 'foreign' else 'other' end
                            from posts where {chosen}{'' if whole else ' and ' + sql['COUNTED']}
                            order by date_utc, channel, message_id""", (lo, hi))
            for at, channel, mid, headline, raw, ts, views, forwards, tone, why in cur:
                head, text = parts(raw, headline)
                row = [at.date(), at.time(), channel, head, text,
                       ", ".join(names.get(t) or bot.topic_name(lang, t) for t in ts)]
                rest = [views, forwards, link(channel, mid)]
                if not why:
                    sheet.add([*row, tones[tone], *rest])
                if whole:
                    base.add([*row, None if why else tones[tone], w["no" if why else "yes"], why and w[why], *rest])
        sheet.close()
        if whole:
            base.close()
        book.close()
    return out.getvalue(), sheet.r, base.r if whole else None
