"""
Quality check of the LLM labels on a fixed sample of real posts. No table is touched:
the labels go to eval/ (committed by eval.yml) so they can be read and judged by hand.

Sample: the control posts of gold_set.py + EVAL_SIZE random posts (fixed seed, so
every run labels the same posts). Every reasoning effort in EVAL_EFFORTS
is run, to compare accuracy, speed and cost.

Output:
  eval/openai_<effort>.csv   one row per post: text, labels, outcome (+ expected)
  eval/REPORT.md                 control-set score, mistakes, speed, tokens, cost

With EVAL_MONTH=YYYY-MM it checks the current rules on a stored month instead, before the
month is labelled again: the posts a review found mislabelled + a fixed sample of the month
(by stored outcome) are labelled once more, at the pipeline's reasoning effort, and set
against the stored labels in eval/compare_<month>.csv and eval/COMPARE_<month>.md.

With EVAL_REVIEW=<file in eval/> it scores every reasoning effort in EVAL_EFFORTS against a
full hand review: all posts the review found mislabelled + EVAL_SIZE posts of the same days it
found right. The truth is the stored label (hand corrections applied) with the review's topic
fixes on top. Output: eval/review_<effort>.csv and eval/REVIEW.md.

With EVAL_SENTIMENT=YYYY-MM-DD..YYYY-MM-DD it labels every counted economic post of those days
twice, at the first effort of EVAL_EFFORTS: with SYSTEM_PROMPT and with the household candidate
SYSTEM_PROMPT_HOUSEHOLD, and shows how the tone and the daily ESI move (the set of counted posts
is the stored one, so only the sentiment rule differs). Output: eval/sentiment.csv, eval/SENTIMENT.md.
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd

import config
import llm_classifier as lc
from corrections import MANUAL
from gold_set import GOLD, outcome
from indicator import TONE_THRESHOLD, has_ad_marker
from store import load_ledger, load_pending

OUT = "eval"
SIZE = int(os.getenv("EVAL_SIZE", "174"))
EFFORTS = [e.strip() for e in os.getenv("EVAL_EFFORTS", "low,medium").split(",") if e.strip()]
PARALLEL = int(os.getenv("EVAL_PARALLEL", "4"))
BUDGET_MIN = float(os.getenv("EVAL_BUDGET_MIN", "10"))     # per setting
SEED = 2026
PRICES = {"gpt-6-luna": (0.10, 0.50), "gpt-5-mini": (0.25, 2.00)}   # $ per 1M tokens in/out
LABELS = ["is_ad", "is_digest", "is_economic", "is_foreign", "primary_topic",
          "sentiment", "headline"]
MONTH = os.getenv("EVAL_MONTH", "").strip()
REVIEW = os.getenv("EVAL_REVIEW", "").strip()
SENTIMENT = os.getenv("EVAL_SENTIMENT", "").strip()      # YYYY-MM-DD..YYYY-MM-DD
# per stored outcome: how many posts of the month to check again
STRATA = {"reklama": 70, "boshqa": 150, "iqt+": 60, "iqt0": 45, "iqt-": 45}
# posts the review of 2026-01 found mislabelled (channel, local time): ads that are news,
# "economic" posts about staff, aid abroad or advice, labels taken for headlines
REVIEWED = [("@spotuz", "2026-01-23 21:33"), ("@shopirlar", "2026-01-21 16:38"),
            ("@uzbekistanofficial", "2026-01-18 16:40"), ("@qoraxabar", "2026-01-16 11:51"),
            ("@kunuzofficial", "2026-01-31 18:02"), ("@platformauzb", "2026-01-29 10:55"),
            ("@gazetauz", "2026-01-30 00:38"), ("@darakchi", "2026-01-30 09:47"),
            ("@daryouz_dunyo_yangilillar_uz", "2026-01-15 19:52"), ("@shopirlar", "2026-01-27 16:33"),
            ("@daryo", "2026-01-12 18:08"), ("@oper_uz", "2026-01-18 17:53"),
            ("@shopirlar", "2026-01-15 17:02")]


def sample():
    """The control posts first, then SIZE random stored posts in date order."""
    posts = pd.concat([load_ledger(), load_pending()], ignore_index=True)
    posts = posts[posts["raw_text"].fillna("").astype(str).str.strip() != ""]
    rnd = posts.sample(n=min(SIZE, len(posts)), random_state=SEED).sort_values("date")
    rows = [{"set": "gold", "channel": ch, "message_id": "", "date": "", "text": text,
             "expected": want, "why": why} for ch, want, why, text in GOLD]
    rows += [{"set": "sample", "channel": r.channel, "message_id": r.message_id, "date": r.date,
              "text": str(r.raw_text)[:config.LLM_MAX_CHARS], "expected": "", "why": ""}
             for r in rnd.itertuples()]
    return pd.DataFrame(rows)


def stored_outcome(r):
    """reklama / boshqa / iqt+ / iqt0 / iqt- of a stored post (its flags are frozen in the table)."""
    if int(r["is_ad"]) == 1:
        return "reklama"
    if int(r["econ"]) != 1:
        return "boshqa"
    return {1: "iqt+", -1: "iqt-"}.get(int(r["tone"]), "iqt0")


def month_sample(ledger, month):
    """The reviewed posts of the month, then a fixed sample per stored outcome and up to 20
    posts whose stored headline is a hashtag."""
    m = ledger[ledger["date_local"].astype(str).str.startswith(month)]
    m = m[m["raw_text"].fillna("").astype(str).str.strip() != ""].copy()
    m["old"] = m.apply(stored_outcome, axis=1)
    key = list(zip(m["channel"].astype(str), m["date_local"].astype(str).str[:16]))
    reviewed = m[[k in set(REVIEWED) for k in key]].assign(set="reviewed")
    parts = [reviewed]
    rest = m.drop(reviewed.index)
    for name, n in STRATA.items():
        group = rest[rest["old"] == name]
        parts.append(group.sample(n=min(n, len(group)), random_state=SEED).assign(set=name))
    rest = rest.drop(pd.concat(parts[1:]).index)
    tags = rest[rest["headline"].fillna("").astype(str).str.startswith("#")]
    parts.append(tags.sample(n=min(20, len(tags)), random_state=SEED).assign(set="hashtag"))
    out = pd.concat(parts)
    return pd.DataFrame({
        "set": out["set"], "channel": out["channel"].astype(str), "message_id": out["message_id"],
        "date": out["date_local"].astype(str),
        "text": out["raw_text"].astype(str).str[:config.LLM_MAX_CHARS],
        "old": out["old"], "old_topic": out["primary_topic"], "old_headline": out["headline"],
    }).reset_index(drop=True)


def compare(model):
    """Label a sample of MONTH with the current rules and set it against the stored labels."""
    df = month_sample(load_ledger(), MONTH)
    print(f"--- compare {MONTH}: {len(df)} posts, effort {lc.OPENAI_REASONING_EFFORT}", flush=True)
    out, stats = label(df, model)
    ok = out["outcome"].notna()
    out.loc[ok & out["text"].apply(has_ad_marker), "outcome"] = "reklama"   # the pipeline's own ad rule
    out["new"] = out["outcome"]
    econ_both = out["new"].fillna("").str.startswith("iqt") & out["old"].str.startswith("iqt")
    out["changed"] = ok & ((out["new"] != out["old"]) | (econ_both & (out["primary_topic"] != out["old_topic"])))
    cols = ["set", "channel", "message_id", "date", "old", "new", "old_topic", "primary_topic",
            "old_headline", "headline", "changed", "text"]
    out[cols].to_csv(os.path.join(OUT, f"compare_{MONTH}.csv"), index=False, encoding="utf-8",
                     lineterminator="\n")
    done, both = out[ok], out[ok & econ_both]
    moves = done[done["new"] != done["old"]].groupby(["old", "new"]).size().sort_values(ascending=False)
    hashtag = lambda col: int(done[col].fillna("").astype(str).str.startswith("#").sum())
    lines = [f"# Yangi qoidalar {MONTH} namunasida — {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
             f"- Postlar: {len(out)} (javob olindi: {ok.sum()}); model `{model}`, "
             f"effort `{lc.OPENAI_REASONING_EFFORT}`",
             f"- Natija o'zgarmadi: {int((done['new'] == done['old']).sum())} / {len(done)}",
             f"- Ikkalasida ham iqtisodiy, mavzu o'zgardi: "
             f"{int((both['primary_topic'] != both['old_topic']).sum())} / {len(both)}",
             f"- '#' bilan boshlangan sarlavha: eski {hashtag('old_headline')}, yangi {hashtag('headline')}",
             "", "O'zgarishlar (eski -> yangi):"]
    lines += [f"- {a} -> {b}: {n}" for (a, b), n in moves.items()] or ["- yo'q"]
    t_in, t_out = sum(s["tokens"][0] for s in stats), sum(s["tokens"][1] for s in stats)
    price = PRICES.get(model)
    lines += ["", f"- So'rovlar: {len(stats)}, xato: {sum(1 for s in stats if s['error'])}; "
                  f"tokenlar: kirish {t_in:,}, chiqish {t_out:,}"
              + (f"; narx ~${(t_in * price[0] + t_out * price[1]) / 1e6:.3f}" if price else "")]
    lines += [f"- Xato: {e[:300]}" for e in sorted({s["error"] for s in stats if s["error"]})]
    with open(os.path.join(OUT, f"COMPARE_{MONTH}.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("\n".join(lines), flush=True)
    return 0 if ok.any() else 1


def review_sample(path):
    """The reviewed days: every flagged post, then SIZE posts the review left as they were."""
    flags = pd.read_csv(path, dtype=str)
    flags["message_id"] = flags["message_id"].astype(int)
    days = sorted(flags["day"].unique())
    ledger = load_ledger()
    m = ledger[ledger["date_local"].astype(str).str[:10].isin(days)].copy()
    m = m[m["raw_text"].fillna("").astype(str).str.strip() != ""]
    m["message_id"] = m["message_id"].astype(int)
    key = list(zip(m["channel"].astype(str), m["message_id"]))
    flagged = set(zip(flags["channel"], flags["message_id"]))
    hand = m["label_model"].astype(str).str.endswith(MANUAL)       # the review changed its outcome
    m["set"] = ["index" if h else "topic" if k in flagged else "clean" for k, h in zip(key, hand)]
    clean = m[m["set"] == "clean"]
    m = pd.concat([m[m["set"] != "clean"],
                   clean.sample(n=min(SIZE, len(clean)), random_state=SEED)])
    m["truth"] = m.apply(stored_outcome, axis=1)
    topic = flags[flags["field"] == "topic"].set_index(["channel", "message_id"])["new"].to_dict()
    m["truth_topic"] = [topic.get((c, i), t) for c, i, t in
                        zip(m["channel"], m["message_id"], m["primary_topic"])]
    return pd.DataFrame({
        "set": m["set"], "channel": m["channel"].astype(str), "message_id": m["message_id"],
        "date": m["date_local"].astype(str), "text": m["raw_text"].astype(str).str[:config.LLM_MAX_CHARS],
        "truth": m["truth"], "truth_topic": m["truth_topic"],
    }).reset_index(drop=True)


def review(model):
    """Every effort of EFFORTS against the hand review in REVIEW."""
    df = review_sample(os.path.join(OUT, REVIEW))
    nf, nt = int((df["set"] == "index").sum()), int((df["set"] == "topic").sum())
    nc = int((df["set"] == "clean").sum())
    print(f"--- review {REVIEW}: {nf} + {nt} flagged, {nc} clean posts", flush=True)
    lines = [f"# Reasoning effort taqqoslash: {REVIEW} — {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
             f"Model `{model}`. Indeks natijasi qo'lda tuzatilgan {nf} ta post, faqat mavzusi xato {nt} ta post, "
             f"to'g'ri deb topilgan {nc} ta post.", "",
             "| Effort | Tuzatilganlar: indeks to'g'ri | To'g'rilar buzildi | Mavzu to'g'ri (iqt.) "
             "| Javob yo'q | 1 000 post narxi | O'rtacha javob |",
             "|---|---|---|---|---|---|---|"]
    price = PRICES.get(model)
    for effort in EFFORTS:
        lc.OPENAI_REASONING_EFFORT = effort
        out, stats = label(df, model)
        ok = out["outcome"].notna()
        out.loc[ok & out["text"].apply(has_ad_marker), "outcome"] = "reklama"
        out["right"] = ok & (out["outcome"] == out["truth"])
        econ = ok & out["truth"].str.startswith("iqt") & out["outcome"].fillna("").str.startswith("iqt")
        out["topic_right"] = econ & (out["primary_topic"] == out["truth_topic"])
        out.to_csv(os.path.join(OUT, f"review_{effort}.csv"), index=False, encoding="utf-8",
                   lineterminator="\n")
        fl = ok & (out["set"] == "index")
        cl = ok & (out["set"] == "clean")
        t_in, t_out = sum(s["tokens"][0] for s in stats), sum(s["tokens"][1] for s in stats)
        cost = (t_in * price[0] + t_out * price[1]) / 1e6 if price else float("nan")
        secs = [s["seconds"] for s in stats if not s["error"]]
        lines.append(f"| {effort} | {int(out[fl]['right'].sum())}/{int(fl.sum())} "
                     f"| {int((~out[cl]['right']).sum())}/{int(cl.sum())} "
                     f"| {int(out['topic_right'].sum())}/{int(econ.sum())} | {int((~ok).sum())} "
                     f"| ${1000 * cost / max(1, ok.sum()):.2f} "
                     f"| {sum(secs) / len(secs):.0f} s |" if secs else f"| {effort} | ishlamadi | | | | | |")
        print(lines[-1], flush=True)
    lines += ["", "Ustunlar: qo'lda tuzatilgan postlardan nechtasi indeks uchun to'g'ri natija oldi "
              "(reklama / boshqa / iqt+ / iqt0 / iqt-); to'g'ri deb topilganlardan nechtasi endi boshqacha; "
              "ikkalasida ham iqtisodiy postlarda mavzu mos kelgani."]
    with open(os.path.join(OUT, "REVIEW.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    return 0


def sentiment_compare(model):
    """The current and the household sentiment rule on the stored economic posts of SENTIMENT."""
    import prompts
    start, end = (SENTIMENT.split("..") + [SENTIMENT])[:2]
    ledger = load_ledger()
    day = ledger["date_local"].astype(str).str[:10]
    m = ledger[(day >= start) & (day <= end) & (pd.to_numeric(ledger["econ"]) == 1)].copy()
    m = m[m["raw_text"].fillna("").astype(str).str.strip() != ""]
    df = pd.DataFrame({"channel": m["channel"].astype(str), "message_id": m["message_id"],
                       "day": m["date_local"].astype(str).str[:10],
                       "text": m["raw_text"].astype(str).str[:config.LLM_MAX_CHARS],
                       "stored": pd.to_numeric(m["tone"]).astype(int), "topic": m["primary_topic"],
                       "headline": m["headline"]}).reset_index(drop=True)
    effort = EFFORTS[0]
    lc.OPENAI_REASONING_EFFORT = effort
    print(f"--- sentiment {SENTIMENT}: {len(df)} economic posts, effort {effort}", flush=True)
    sign = lambda v: None if v is None or pd.isna(v) else (1 if v > TONE_THRESHOLD else -1 if v < -TONE_THRESHOLD else 0)
    costs = {}
    for name, text in (("current", prompts.SYSTEM_PROMPT), ("household", prompts.SYSTEM_PROMPT_HOUSEHOLD)):
        lc.SYSTEM_PROMPT = text
        out, stats = label(df, model)
        df[name] = [sign(v) for v in out["sentiment"]]
        df[name + "_s"] = out["sentiment"]
        price = PRICES.get(model)
        t_in, t_out = sum(x["tokens"][0] for x in stats), sum(x["tokens"][1] for x in stats)
        costs[name] = (t_in * price[0] + t_out * price[1]) / 1e6 if price else float("nan")
    lc.SYSTEM_PROMPT = prompts.SYSTEM_PROMPT
    df.drop(columns="text").assign(text=df["text"].str[:300]).to_csv(
        os.path.join(OUT, "sentiment.csv"), index=False, encoding="utf-8", lineterminator="\n")
    ok = df["current"].notna() & df["household"].notna()
    d = df[ok]
    word = {1: "ijobiy", 0: "neytral", -1: "salbiy"}
    lines = [f"# Kayfiyat qoidasi: hozirgi va aholi nazari — {SENTIMENT}, "
             f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
             f"Model `{model}`, effort `{effort}`. Indeksga kirgan {len(df)} ta iqtisodiy post "
             f"(javob olindi: {int(ok.sum())}); har biri ikki qoida bilan bir martadan belgilandi. "
             f"Narx: hozirgi ${costs['current']:.3f}, aholi ${costs['household']:.3f}.", "",
             "## Belgi qanday o'zgardi (qator: hozirgi qoida, ustun: aholi nazari)", "",
             "| | ijobiy | neytral | salbiy |", "|---|---|---|---|"]
    for a in (1, 0, -1):
        lines.append(f"| **{word[a]}** | " + " | ".join(
            str(int(((d["current"] == a) & (d["household"] == b)).sum())) for b in (1, 0, -1)) + " |")
    lines += ["", "## Kunlik ESI (bir xil postlar to'plami, faqat kayfiyat qoidasi farq qiladi)", "",
              "| Kun | Postlar | E'lon qilingan | Hozirgi qoida (qayta) | Aholi nazari |", "|---|---|---|---|---|"]
    esi = lambda t: f"{100 * ((t == 1).sum() - (t == -1).sum()) / len(t):+.1f}" if len(t) else "—"
    for day_, g in d.groupby("day"):
        lines.append(f"| {day_} | {len(g)} | {esi(g['stored'])} | {esi(g['current'])} | {esi(g['household'])} |")
    lines.append(f"| **jami** | {len(d)} | {esi(d['stored'])} | {esi(d['current'])} | {esi(d['household'])} |")
    moved = d[d["current"] != d["household"]]
    lines += ["", f"## Belgisi o'zgargan postlar: {len(moved)} ta", ""]
    for (a, b), g in moved.groupby(["current", "household"]):
        lines += [f"### {word[a]} → {word[b]}: {len(g)}", ""]
        lines += [f"- {r.day} {r.channel}: {str(r.headline)[:110]} ({r.current_s:+.1f} → {r.household_s:+.1f})"
                  for r in g.itertuples()] + [""]
    with open(os.path.join(OUT, "SENTIMENT.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("\n".join(lines[:30]), flush=True)
    return 0 if ok.any() else 1


def tokens(usage):
    """(input, output incl. reasoning, reasoning) tokens of one reply."""
    u = usage or {}
    return (u.get("input_tokens", 0), u.get("output_tokens", 0),
            (u.get("output_tokens_details") or {}).get("reasoning_tokens", 0))


def label(df, model):
    """Label df in parallel batches; returns (df with labels, per-request stats)."""
    size = config.LLM_BATCH_SIZE
    batches = [df.index[i:i + size] for i in range(0, len(df), size)]
    deadline = time.time() + 60 * BUDGET_MIN

    def one(ix):
        meta, t0 = {}, time.time()
        try:
            labs = lc.classify_batch(model, df.loc[ix, "text"].tolist(),
                                     df.loc[ix, "channel"].tolist(), deadline, meta)
            return ix, labs, time.time() - t0, meta.get("usage"), None
        except Exception as e:                                # noqa: BLE001 — reported
            return ix, None, time.time() - t0, meta.get("usage"), f"{type(e).__name__}: {e}"

    df = df.copy()
    for c in LABELS + ["outcome", "error"]:
        df[c] = None
    stats = []
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        for ix, labs, secs, usage, err in pool.map(one, batches):
            stats.append({"posts": len(ix), "seconds": secs, "tokens": tokens(usage), "error": err})
            if err:
                df.loc[ix, "error"] = err[:300]
                continue
            for i, lab in zip(ix, labs):
                for c in LABELS:
                    df.at[i, c] = lab[c]
                df.at[i, "outcome"] = outcome(lab)
    return df, stats


def summary(name, model, df, stats):
    ok = df["outcome"].notna()
    gold = df[(df["set"] == "gold") & ok]
    wrong = gold[gold["outcome"] != gold["expected"]]
    smp = df[(df["set"] == "sample") & ok]
    t_in = sum(s["tokens"][0] for s in stats)
    t_out = sum(s["tokens"][1] for s in stats)
    t_reason = sum(s["tokens"][2] for s in stats)
    secs = [s["seconds"] for s in stats if not s["error"]]
    price = PRICES.get(model)
    lines = [f"## {name} — `{model}`", "",
             f"- Nazorat to'plami: **{len(gold) - len(wrong)}/{len(GOLD)}** to'g'ri"
             + (f" ({len(GOLD) - len(gold)} ta javob yo'q)" if len(gold) < len(GOLD) else ""),
             f"- So'rovlar: {len(stats)} ta, har birida {config.LLM_BATCH_SIZE} tagacha post, "
             f"{PARALLEL} tadan parallel; xato: {sum(1 for s in stats if s['error'])}",
             f"- Javob vaqti: o'rtacha {sum(secs) / len(secs):.0f} s, eng uzoq {max(secs):.0f} s"
             if secs else "- Javob vaqti: —",
             f"- Tokenlar: kirish {t_in:,}, chiqish {t_out:,} (shundan reasoning {t_reason:,})"]
    if price and (t_in or t_out):
        cost = (t_in * price[0] + t_out * price[1]) / 1e6
        per_post = cost / max(1, ok.sum())
        lines.append(f"- Narx: ${cost:.4f} ({ok.sum()} post) — 1 000 post uchun ~${1000 * per_post:.2f}")
    if len(smp):
        dist = smp["outcome"].value_counts().to_dict()
        lines.append("- Tasodifiy namunada: " + ", ".join(f"{k} {v}" for k, v in sorted(dist.items())))
    errs = sorted({s["error"] for s in stats if s["error"]})
    if errs:
        lines += ["", "Xatolar:"] + [f"- {e[:300]}" for e in errs]
    if len(wrong):
        lines += ["", "Nazorat to'plamidagi xatolar:"]
        lines += [f"- {r.why}: kutilgan {r.expected}, javob {r.outcome}" for r in wrong.itertuples()]
    return "\n".join(lines) + "\n"


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    model = lc.candidate_models(None)[0]
    if SENTIMENT:
        return sentiment_compare(model)
    if REVIEW:
        return review(model)
    if MONTH:
        return compare(model)
    df = sample()
    print(f"{len(df)} posts ({(df['set'] == 'gold').sum()} control)", flush=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    report = [f"# LLM baholash — {stamp}", "",
              f"Namuna: {len(GOLD)} ta nazorat posti + {len(df) - len(GOLD)} ta tasodifiy post "
              f"(seed {SEED}). Belgilar `{OUT}/` dagi CSV fayllarda.", ""]
    failed = False
    for effort in EFFORTS:
        lc.OPENAI_REASONING_EFFORT = effort
        name = f"openai_{effort}"
        print(f"--- {name}: {model}", flush=True)
        try:
            out, stats = label(df, model)
        except Exception as e:                                # noqa: BLE001 — reported
            report.append(f"## {name}\n\nIshlamadi: {type(e).__name__}: {e}\n")
            failed = True
            continue
        out.to_csv(os.path.join(OUT, f"{name}.csv"), index=False, encoding="utf-8",
                   lineterminator="\n")
        part = summary(name, model, out, stats)
        print(part, flush=True)
        report.append(part)
        failed |= out["outcome"].isna().all()
    with open(os.path.join(OUT, "REPORT.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(report))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
