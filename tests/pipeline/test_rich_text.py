"""Posts in Telegram's rich format (headings) keep their text."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from telethon.tl import types as t

import scraper
from rich_text import message_text, rich_message_text


def plain(s):
    return t.TextPlain(text=s)


RICH = t.RichMessage(
    blocks=[
        t.PageBlockHeading1(text=t.TextBold(text=plain("Dollar kursi pasaydi"))),
        t.PageBlockParagraph(text=t.TextConcat(texts=[plain("Markaziy bank "), t.TextItalic(text=plain("yangi kursni")),
                                                    plain(" e'lon qildi.")])),
        t.PageBlockHeading2(text=plain("Asosiy raqamlar")),
        t.PageBlockList(items=[t.PageListItemText(text=plain("USD: 11 900")),
                               t.PageListItemText(text=plain("EUR: 13 800"))]),
        t.PageBlockDivider(),
        t.PageBlockBlockquote(text=plain("Iqtibos"), caption=t.TextEmpty()),
    ],
    photos=[], documents=[])


def test_headings_paragraphs_and_lists_become_text():
    text = rich_message_text(SimpleNamespace(rich_message=RICH))
    assert text == ("**Dollar kursi pasaydi**\n\nMarkaziy bank yangi kursni e'lon qildi.\n\n"
                    "**Asosiy raqamlar**\n\n• USD: 11 900\n\n• EUR: 13 800\n\nIqtibos")


def test_ordinary_text_wins_and_a_post_without_text_stays_empty():
    assert message_text(SimpleNamespace(text="Oddiy post", rich_message=RICH)) == "Oddiy post"
    assert message_text(SimpleNamespace(text="", rich_message=None)) == ""


def test_a_table_is_kept_row_by_row():
    table = t.PageBlockTable(title=plain("Kurslar"), rows=[
        t.PageTableRow(cells=[t.PageTableCell(text=plain("USD")), t.PageTableCell(text=plain("11 900"))])])
    assert rich_message_text(SimpleNamespace(rich_message=t.RichMessage(
        blocks=[table], photos=[], documents=[]))) == "Kurslar\n\nUSD | 11 900"


def test_the_scraper_stores_a_rich_post():
    start = datetime(2026, 12, 17, 19, tzinfo=timezone.utc)
    msgs = [SimpleNamespace(id=2, date=start + timedelta(hours=2), text="", rich_message=RICH, views=5, forwards=1),
            SimpleNamespace(id=1, date=start + timedelta(hours=1), text="", rich_message=None, views=3, forwards=0)]

    class Client:
        async def iter_messages(self, channel, offset_date):
            for m in msgs:
                yield m

    rows = asyncio.run(scraper.fetch_channel_day(Client(), "@darakchi", start, start + timedelta(days=1)))
    assert [r["message_id"] for r in rows] == [2]
    assert rows[0]["raw_text"].startswith("**Dollar kursi pasaydi**")
