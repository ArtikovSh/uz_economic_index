"""
Plain text of a Telegram rich message (headings, paragraphs, lists, quotes, tables).

Channels can post in Telegram's rich format: the post then has an empty `message` and its
whole text in `rich_message.blocks` (page blocks, as in Instant View). Without this, such a
post looks like a post without text and is skipped. The result follows the markdown that
Telethon's `msg.text` gives for ordinary posts: headings in bold, one block per paragraph.
"""

HEADINGS = ("PageBlockTitle", "PageBlockSubtitle", "PageBlockHeader", "PageBlockSubheader",
            "PageBlockKicker") + tuple(f"PageBlockHeading{i}" for i in range(1, 7))
SKIP = ("PageBlockDivider", "PageBlockAnchor", "PageBlockAuthorDate", "PageBlockEmbed",
        "PageBlockMap", "PageBlockChannel", "PageBlockButtonRow", "TextImage", "TextEmpty")


def _name(obj):
    return type(obj).__name__


def rich(obj):
    """A RichText (TextPlain, TextBold, TextConcat, ...) as a plain string."""
    if obj is None or isinstance(obj, (int, float, bool, bytes)) or _name(obj) in SKIP:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, (list, tuple)):
        return "".join(rich(x) for x in obj)
    if hasattr(obj, "texts"):                                   # TextConcat
        return "".join(rich(t) for t in obj.texts)
    if hasattr(obj, "text"):                                    # every other RichText wraps .text
        return rich(obj.text)
    return ""


def _caption(obj):
    cap = getattr(obj, "caption", None)
    if cap is None:
        return ""
    return "\n".join(x for x in (rich(getattr(cap, "text", None)), rich(getattr(cap, "credit", None))) if x)


def _items(items, ordered=False):
    lines = []
    for n, item in enumerate(items or [], 1):
        mark = f"{getattr(item, 'num', None) or n}." if ordered else "•"
        body = rich(item.text) if hasattr(item, "text") else "\n".join(
            block_lines(getattr(item, "blocks", None) or []))
        if body.strip():
            lines.append(f"{mark} {body.strip()}")
    return lines


def block_lines(blocks):
    """Text lines of a list of page blocks; empty blocks are left out."""
    out = []
    for b in blocks or []:
        name = _name(b)
        if name in SKIP:
            continue
        if name in HEADINGS:
            t = rich(getattr(b, "text", None)).strip()
            out += [f"**{t}**"] if t else []
        elif name in ("PageBlockList", "PageBlockOrderedList"):
            out += _items(getattr(b, "items", None), ordered=name == "PageBlockOrderedList")
        elif name == "PageBlockTable":
            title = rich(getattr(b, "title", None)).strip()
            out += [title] if title else []
            for row in getattr(b, "rows", None) or []:
                cells = [rich(getattr(c, "text", None)).strip() for c in getattr(row, "cells", None) or []]
                if any(cells):
                    out.append(" | ".join(cells))
        elif name == "PageBlockDetails":
            t = rich(getattr(b, "title", None)).strip()
            out += ([f"**{t}**"] if t else []) + block_lines(getattr(b, "blocks", None))
        elif name in ("PageBlockCollage", "PageBlockSlideshow"):
            out += block_lines(getattr(b, "items", None))
            cap = _caption(b)
            out += [cap] if cap else []
        elif name == "PageBlockRelatedArticles":
            t = rich(getattr(b, "title", None)).strip()
            out += [t] if t else []
            out += [a.title for a in getattr(b, "articles", None) or [] if getattr(a, "title", None)]
        else:                       # paragraph, quote, pullquote, preformatted, footer, photo, video...
            t = rich(getattr(b, "text", None)).strip()
            cap = _caption(b)
            if t:
                out.append(t)
            if cap:
                out.append(cap)
            if hasattr(b, "blocks") and not t:
                out += block_lines(b.blocks)
    return out


def rich_message_text(msg):
    """The text of a rich message, or "" when the message has none."""
    rm = getattr(msg, "rich_message", None)
    if rm is None:
        return ""
    return "\n\n".join(line for line in block_lines(getattr(rm, "blocks", None)) if line.strip())


def message_text(msg):
    """The text to store for a message: its ordinary text, else the text of its rich message."""
    return msg.text or rich_message_text(msg)
