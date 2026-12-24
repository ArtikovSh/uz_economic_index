"""The app's own files (app/public): what a page names is there, and nothing comes from another site."""
import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[2] / "app" / "public"
HTML = (PUBLIC / "index.html").read_text(encoding="utf-8")


def test_every_module_is_asked_for_at_once():
    """A module that is not named in index.html waits for the one importing it: a round trip each."""
    named = re.findall(r'<link rel="modulepreload" href="(/js/[^"]+)">', HTML)
    files = {"/" + f.relative_to(PUBLIC).as_posix() for f in (PUBLIC / "js").rglob("*.js")} - {"/js/app.js"}
    assert len(named) == len(set(named)) and set(named) == files


def test_what_the_page_names_exists():
    for path in re.findall(r'(?:href|src)="(/[^"]+)"', HTML):
        assert (PUBLIC / path.lstrip("/")).is_file(), path


def test_the_fonts_are_ours_and_all_there():
    css = (PUBLIC / "css" / "fonts.css").read_text(encoding="utf-8")
    named = re.findall(r"url\(['\"]?(/fonts/[^'\")]+)", css)
    assert sorted(named) == sorted("/fonts/" + f.name for f in (PUBLIC / "fonts").glob("*.woff2"))
    assert css.count("font-display: swap") == css.count("@font-face") == len(named)


def test_nothing_comes_from_another_site():
    """An office network may block other sites. telegram.org is asked only inside Telegram; t.me is a link."""
    hosts = set()
    for f in PUBLIC.rglob("*"):
        if f.suffix in (".html", ".css", ".js"):
            hosts |= set(re.findall(r"(?:https?:)?//([a-z0-9-]+(?:\.[a-z0-9-]+)+)", f.read_text(encoding="utf-8")))
    assert hosts <= {"www.w3.org", "telegram.org", "t.me"}, hosts
