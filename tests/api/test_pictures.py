"""The channels' pictures: the server takes them from Telegram once a day and gives them to the app."""
import io
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from PIL import Image

from test_auth import DATA_TABLES, OWNER, REPO_API, TOKEN, U, call, fresh_db, index, server  # noqa: F401

SEEDS = ["@gazetauz", "@kunuzofficial", "@daryo", "@spotuz", "@uzdaily"]


def picture(colour, side=160, kind="JPEG"):
    out = io.BytesIO()
    Image.new("RGB", (side, side), colour).save(out, kind)
    return out.getvalue()


class Telegram:
    """getChat, getFile and the file itself, as api.telegram.org answers them."""

    def __init__(self):
        self.photos = {h: (h[1:] + "-1", picture((40 * i, 90, 160))) for i, h in enumerate(SEEDS)}   # id, bytes
        self.gone, self.asked, tg = set(), [], self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, code, data, kind="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                url = urllib.parse.urlparse(self.path)
                if url.path.startswith(f"/file/bot{TOKEN}/photos/"):
                    uid = url.path.rsplit("/", 1)[1]
                    tg.asked.append(("file", uid))
                    found = [data for have, data in tg.photos.values() if have == uid]
                    return self.answer(200, found[0], "image/jpeg") if found else self.answer(404, b"{}")
                assert url.path == f"/bot{TOKEN}/getChat", url.path
                handle = urllib.parse.parse_qs(url.query)["chat_id"][0]
                tg.asked.append(("getChat", handle))
                if handle in tg.gone:
                    return self.answer(400, b'{"ok": false, "description": "Bad Request: chat not found"}')
                chat = {"type": "channel", "title": handle[1:].title()}
                if handle in tg.photos:
                    uid = tg.photos[handle][0]
                    chat["photo"] = {"small_file_id": "f-" + uid, "small_file_unique_id": uid,
                                     "big_file_id": "B-" + uid, "big_file_unique_id": "B" + uid}
                self.answer(200, json.dumps({"ok": True, "result": chat}).encode())

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.api = f"http://127.0.0.1:{self.http.server_address[1]}/bot{TOKEN}"

    def get_file(self, method, params=None, files=None, timeout=30):
        assert method == "getFile"
        self.asked.append((method, params["file_id"]))
        return {"file_path": "photos/" + params["file_id"].removeprefix("f-")}

    def files(self):
        return [name for kind, name in self.asked if kind == "file"]


@pytest.fixture
def telegram(monkeypatch):
    tg = Telegram()
    monkeypatch.setattr(index, "API", tg.api)
    monkeypatch.setattr(index, "tg", tg.get_file)
    monkeypatch.setattr(index, "_PICTURES", {})
    yield tg
    tg.http.shutdown()
    tg.http.server_close()


@pytest.fixture
def archive():
    index.q(DATA_TABLES)
    index.q((Path(REPO_API).parents[1] / "db/schema.sql").read_text(encoding="utf-8"), None)
    yield
    index.q(DATA_TABLES)
    index._STATS = (None, None)


def rounds(n=1):
    """n rounds of the background work -> how long it rests after each."""
    class Enough(Exception):
        pass
    waits = []

    def wait(seconds):
        waits.append(seconds)
        if len(waits) == n:
            raise Enough
    with pytest.raises(Enough):
        index.keep_pictures(wait)
    return waits


def keys():
    return {r["handle"]: r["photo_key"] for r in index.q("select handle, photo_key from channels")}


def get(server, key):
    """As an <img> asks: no sign-in, no header of ours."""
    try:
        with urllib.request.urlopen(f"{server}?pic={urllib.parse.quote(key)}", timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_the_channels_get_their_pictures_and_the_app_shows_them(server, telegram, capsys):
    del telegram.photos["@uzdaily"]                                     # this one has no picture
    assert rounds() == [index.PICTURE_EVERY]
    assert "CHANNEL PICTURES: 5 channels, 4 new, 0 failed" in capsys.readouterr().out
    have = keys()
    assert have.pop("@uzdaily") is None and len(set(have.values())) == 4
    code, head, data = get(server, have["@daryo"])
    assert (code, head["Content-Type"]) == (200, "image/jpeg") and int(head["Content-Length"]) == len(data)
    assert head["Cache-Control"] == "public, max-age=31536000, immutable"
    im = Image.open(io.BytesIO(data))
    assert im.format == "JPEG" and im.size == (160, 160)
    assert all(abs(a - b) < 6 for a, b in zip(im.getpixel((80, 80)), (80, 90, 160)))
    index.q("truncate channels")                                        # an open page asks the database only once
    assert get(server, have["@daryo"])[2] == data


def test_every_list_of_channels_has_the_keys_and_none_has_the_bytes(server, telegram, archive):
    index.ensure_schema()
    assert [c["pic"] for c in index.build_stats()["channels"]] == [None] * 5
    rounds()
    have = keys()
    for channels in (index.build_stats()["channels"],                   # new pictures: the kept answer is made again
                     index.leader.leader_stats(index.q, [], vars(index))["channels"]):
        assert {c["id"]: c["pic"] for c in channels} == have and all(set(c) == {"id", "name", "pic"} for c in channels)
    listed = call(server, U(OWNER), "admin")[1]["channels"]
    assert {c["handle"]: c["pic"] for c in listed} == have and not {"photo", "photo_uid"} & set(listed[0])


def test_only_a_new_picture_is_downloaded(telegram):
    rounds()
    first, telegram.asked = keys(), []
    rounds()
    assert telegram.files() == [] and len(telegram.asked) == 5 and keys() == first
    telegram.photos["@daryo"] = ("daryo-2", picture("white", 640, "PNG"))
    del telegram.photos["@spotuz"]                                      # taken away by its owner
    rounds()
    now = keys()
    assert telegram.files() == ["daryo-2"] and now["@daryo"] not in (None, first["@daryo"]) and now["@spotuz"] is None
    assert Image.open(io.BytesIO(index.channels.picture(index.q, now["@daryo"]))).size == (160, 160)
    assert {h: k for h, k in now.items() if h not in ("@daryo", "@spotuz")} == {
        h: k for h, k in first.items() if h not in ("@daryo", "@spotuz")}


def test_a_failure_keeps_the_old_picture_and_is_tried_again_ever_later(telegram, capsys):
    rounds()
    first = keys()
    telegram.gone.add("@gazetauz")
    telegram.photos["@daryo"] = ("daryo-2", b"<html>not a picture</html>")
    again, day = index.PICTURE_AGAIN, index.PICTURE_EVERY
    assert rounds(5) == [again, 4 * again, 16 * again, 64 * again, day] and keys() == first
    out = capsys.readouterr().out
    assert "CHANNEL PICTURE failed: @gazetauz not_channel" in out and "@daryo UnidentifiedImageError" in out
    telegram.gone.clear()
    telegram.photos["@daryo"] = ("daryo-3", picture("black"))
    assert rounds() == [day] and keys()["@daryo"] != first["@daryo"]


def test_the_token_is_never_printed(telegram, capsys, monkeypatch):
    def broken(url, **kw):                                              # as requests tells it, with the address
        raise index.requests.ConnectionError(f"Max retries exceeded with url: {url}")
    real = index.requests.get
    monkeypatch.setattr(index.requests, "get", lambda url, **kw: (broken if "/file/" in url else real)(url, **kw))
    assert rounds() == [index.PICTURE_AGAIN]
    monkeypatch.setattr(index, "q", lambda *a, **kw: 1 / 0)             # and the thread outlives a database failure
    assert rounds() == [index.PICTURE_AGAIN]
    out = "".join(capsys.readouterr())
    assert "@daryo ConnectionError" in out and "CHANNEL PICTURES failed: ZeroDivisionError" in out and TOKEN not in out


def test_an_added_channel_has_its_picture_at_once(server, telegram, capsys):
    telegram.photos["@oper_uz"] = ("oper-1", picture("red"))
    code, r = call(server, U(OWNER), "channel_add", {"handle": "@oper_uz"})
    assert code == 200 and set(r["channel"]) == {"handle", "title"} and "info" not in r
    assert keys()["@oper_uz"] and telegram.asked[0] == ("getChat", "@oper_uz") and telegram.files() == ["oper-1"]
    telegram.photos["@x_news"] = ("x-1", b"broken")                     # added all the same, with its letter
    assert call(server, U(OWNER), "channel_add", {"handle": "@x_news"})[0] == 200
    assert keys()["@x_news"] is None and "@x_news UnidentifiedImageError" in capsys.readouterr().out


def test_unknown_keys(server, telegram, monkeypatch):
    code, head, body = get(server, "0" * 32)
    assert (code, head["Cache-Control"], body) == (404, "no-store", b"")
    monkeypatch.setattr(index.channels, "picture", lambda *a: 1 / 0)    # these do not even reach the database
    for key in ("", "x", "0" * 31, "A" * 32, "0" * 32 + "\n", "\0", "1' or '1'='1", "ё"):
        assert get(server, key)[0] == (404 if key else 200)             # an empty one is not a picture's address
