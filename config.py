import os
import socks

# =============================================================================
# Telegram access — from env only (GitHub secrets TG_API_ID / TG_API_HASH /
# TG_SESSION_STRING; get the API pair at my.telegram.org). Validated where used,
# so scripts that never touch Telegram (DB and Sheets sync) run without them.
# =============================================================================
API_ID = os.getenv("TG_API_ID", "").strip()
API_HASH = os.getenv("TG_API_HASH", "").strip()

# Headless session for CI (an authorized Telethon StringSession). Empty locally,
# where the file-based 'session_lda_index.session' is used instead.
SESSION_STRING = os.getenv("TG_SESSION_STRING", "").strip()

# News channels to track. To add one, paste its EXACT @username from the Telegram
# app. Candidates to verify: Review.uz, Qalampir, Yuz.uz, Repost.uz, @cbu_uz,
# @stat_uz, @soliqqomitasi, Norma.uz.
CHANNELS = [
    "@gazetauz", "@kunuzofficial", "@daryo", "@spotuz", "@uzdaily",
]

# --- Scrape window ---------------------------------------------------------
# Each run collects ONE full Tashkent calendar day: SCRAPE_DAYS_BACK days before
# "today" in Tashkent, i.e. yesterday (the server timer starts it at 05:00). The next
# run fetches that day again for its views and forwards (catchup.py): a post keeps its
# labels, only the counts get newer. Days a run missed are collected first.
SCRAPE_DAYS_BACK = int(os.getenv("SCRAPE_DAYS_BACK", "1"))
TZ_OFFSET_HOURS = int(os.getenv("TZ_OFFSET_HOURS", "5"))          # Tashkent = UTC+5

# =============================================================================
# Paths / storage (see store.py). Both tables are append-only: a row is added once
# it is final and is never changed afterwards.
# =============================================================================
OUTPUT_DIR = "output"          # rendered Excel report
DATA_DIR = "data"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

MESSAGES_DIR = os.path.join(DATA_DIR, "messages")      # "Xabarlar": every final post, one file per month
MASTER_CSV = os.path.join(DATA_DIR, "messages.csv")    # the single-file layout before monthly files
INDICES_CSV = os.path.join(DATA_DIR, "indices.csv")    # "Indekslar": day/week/month/quarter/year rows
PENDING_CSV = os.path.join(DATA_DIR, "pending.csv")    # posts whose day is not final yet
CHECKED_CSV = os.path.join(DATA_DIR, "checked.csv")    # (day, channel) fetched without error, even with no posts

# =============================================================================
# LLM classifier (OpenAI). Every post is labelled once.
# There is no rule-based fallback: a post the model could not label waits in
# pending.csv and is retried on the next run, so the index never mixes labelling
# methods. Only a post that fails on its own in two runs (e.g. blocked by the API) is
# stored as non-economic, so that one post can never hold back every later day.
# =============================================================================
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
# Empty = "sticky" (the model of the latest labels), else gpt-6-luna.
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "").strip()
OPENAI_REASONING_EFFORT = os.getenv("OPENAI_REASONING_EFFORT", "").strip() or "high"


# Posts per request: smaller batches answer faster and never hit a timeout.
LLM_BATCH_SIZE = int(os.getenv("LLM_BATCH_SIZE") or 25)
LLM_MAX_CHARS = int(os.getenv("LLM_MAX_CHARS", "1000"))      # truncate each post
LLM_RPM = float(os.getenv("LLM_RPM") or 30)                  # requests/minute
# 4 requests in flight and 240 a run (6,000 posts), so a whole relabel fits in one night.
LLM_WORKERS = int(os.getenv("LLM_WORKERS") or 4)
LLM_MAX_REQUESTS = int(os.getenv("LLM_MAX_REQUESTS") or 240)  # per run
LLM_TIME_BUDGET_MIN = float(os.getenv("LLM_TIME_BUDGET_MIN", "30"))  # stop labelling after this
# bump when the rules change: posts with an older label are labelled again by rebuild.py
# (v6: tone of plans and agreements counts; v7: stricter ad and economic filters, no labels as headlines;
#  v8: travel disruptions, defence and state staff not economic, company appointments are; gold and
#  copper prices are exports; tax revenue is not a tax rise; health and home products are ads;
#  v9: a transport topic: trains, flights, buses, metro, routes, airports, freight and transit;
#  v10: the daily running, safety and comfort of transport is not economic)
LLM_LABEL_VERSION = "v10"

# =============================================================================
# Index parameters (see METHODOLOGY.md)
# =============================================================================
TONE_THRESHOLD = 0.15    # sentiment above +0.15 is positive, below -0.15 negative

# =============================================================================
# Proxy (local runs only — e.g. export_session.py). Telegram is DPI-reset on some
# UZ networks; GitHub Actions needs no proxy.
# =============================================================================
USE_PROXY = os.getenv("USE_PROXY", "0") == "1"
PROXY_HOST = os.getenv("PROXY_HOST", "127.0.0.1")
PROXY_PORT = int(os.getenv("PROXY_PORT", "10808"))
PROXY = (socks.SOCKS5, PROXY_HOST, PROXY_PORT) if USE_PROXY else None
