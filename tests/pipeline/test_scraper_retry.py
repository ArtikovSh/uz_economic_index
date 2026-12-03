"""run_scraper: a channel Telegram fails for a while is collected again after a pause;
a lasting error is reported at once, without waiting."""
import asyncio
from datetime import datetime, timezone

import pytest
from telethon import errors

import scraper

START = datetime(2026, 12, 1, 19, tzinfo=timezone.utc)
END = datetime(2026, 12, 2, 19, tzinfo=timezone.utc)
GAVE_UP = ValueError("Request was unsuccessful 6 time(s)")


class Client:
    def __init__(self):
        self.connected, self.reconnects = True, 0

    def is_connected(self):
        return self.connected

    async def connect(self):
        self.connected, self.reconnects = True, self.reconnects + 1

    async def disconnect(self):
        self.connected = False


@pytest.fixture
def world(monkeypatch):
    """plan: {channel: [outcome per try]} - an exception to raise, or a number of messages."""
    w = {"plan": {}, "calls": [], "sleeps": [], "client": Client()}

    async def open_client():
        return w["client"]

    async def fetch(client, ch, start, end):
        w["calls"].append(ch)
        outcome = w["plan"][ch].pop(0) if len(w["plan"][ch]) > 1 else w["plan"][ch][0]
        if isinstance(outcome, BaseException):
            raise outcome
        return [{"channel": ch, "message_id": i, "date": "2026-12-02 08:00:00", "views": 0,
                 "forwards": 0, "raw_text": "x", "scraped_at": "2026-12-03 00:07:00"} for i in range(outcome)]

    async def sleep(s):
        w["sleeps"].append(s)

    monkeypatch.setattr(scraper, "open_client", open_client)
    monkeypatch.setattr(scraper, "fetch_channel_day", fetch)
    monkeypatch.setattr(scraper.asyncio, "sleep", sleep)
    return w


def run(**kw):
    return asyncio.run(scraper.run_scraper(["@a", "@gazetauz", "@daryo"], START, END, **kw))


def test_a_short_outage_is_collected_on_the_next_pass(world):
    world["plan"] = {"@a": [2], "@gazetauz": [GAVE_UP, 3], "@daryo": [errors.RpcCallFailError(None), 1]}
    df, failures = run()
    assert failures == {}
    assert sorted(df["channel"].value_counts().items()) == [("@a", 2), ("@daryo", 1), ("@gazetauz", 3)]
    assert world["calls"] == ["@a", "@gazetauz", "@daryo", "@gazetauz", "@daryo"]   # @a only once
    assert world["sleeps"] == [scraper.RETRY_PAUSE]


def test_a_lasting_outage_is_reported_with_the_last_error(world):
    world["plan"] = {"@a": [2], "@gazetauz": [GAVE_UP], "@daryo": [GAVE_UP, GAVE_UP, 4]}
    df, failures = run(rounds=2, pause=60)
    assert failures == {"@gazetauz": "ValueError: Request was unsuccessful 6 time(s)"}
    assert set(df["channel"]) == {"@a", "@daryo"}
    assert world["calls"].count("@gazetauz") == 3                    # first try + 2 retries
    assert world["sleeps"] == [60, 60]


def test_a_lasting_error_is_not_waited_for(world):
    world["plan"] = {"@a": [2], "@gazetauz": [ValueError('No user has "gazetauz" as username')], "@daryo": [1]}
    _, failures = run()
    assert list(failures) == ["@gazetauz"]
    assert world["calls"].count("@gazetauz") == 1
    assert world["sleeps"] == []


def test_a_flood_wait_longer_than_the_pause_is_waited_out(world):
    flood = errors.FloodWaitError(None, capture=400)
    world["plan"] = {"@a": [2], "@gazetauz": [flood, 3], "@daryo": [1]}
    _, failures = run(pause=150)
    assert failures == {}
    assert world["sleeps"] == [405]


def test_a_dropped_connection_is_reopened_before_the_retry(world):
    def drop(*_):
        world["client"].connected = False
        return ConnectionError("Connection reset")
    world["plan"] = {"@a": [2], "@gazetauz": [drop(), 3], "@daryo": [1]}
    _, failures = run()
    assert failures == {}
    assert world["client"].reconnects == 1


def test_pause_is_capped_for_very_long_flood_waits():
    assert scraper.retry_pause([errors.FloodWaitError(None, capture=86400)], 150) == scraper.MAX_FLOOD_PAUSE
    assert scraper.retry_pause([GAVE_UP], 150) == 150
