#!/usr/bin/env python3
"""deals.py — BabyBasket India: "what's new in baby products" scanner+poster.

One GitHub Actions run = one post to the channel:
  1. SCAN   Google News RSS (keyless, legit) across baby-product queries
            with recency filters — launches, deals, offers in India.
  2. SCORE  freshness + launch/deal keywords + baby-relevance,
            minus finance junk (IPO/stock noise that follows brand news).
  3. DEDUPE against state/posted.json (committed by the workflow).
  4. POST   one formatted message with source link (+ Amazon search link
            with the Associates tag once configured) + disclosure.

$0 forever: no keys, no APIs, no scraping — plain RSS + Bot API.
"""

import datetime
import html
import json
import os
import pathlib
import re
import sys
import urllib.parse
import urllib.request

TOKEN = os.environ.get("BABY_BOT_TOKEN", "")
CHANNEL = os.environ.get("BABY_CHANNEL", "-1006005007661")  # BabyBasket India
AMAZON_TAG = os.environ.get("AMAZON_TAG", "").strip()        # e.g. babybas-21
STATE = pathlib.Path("state/posted.json")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

# recency-filtered queries (when:Nd) + finance noise excluded
QUERIES = (
    "baby product launch india when:3d -IPO -stock -shares",
    "new baby products india when:3d -IPO -stock",
    "baby deals offers india when:2d -IPO -stock",
    "baby care products launch india when:3d -IPO",
    "newborn products india when:3d -IPO -stock",
    "baby stroller car seat india when:5d -IPO -stock",
    "baby products discount offer india when:2d -IPO -stock",
    "maternity baby shopping sale india when:3d -IPO -stock",
)

LAUNCH = ("launch", "launches", "launched", "introduces", "introduced",
          "unveils", "unveiled", "unveil", "debut", "rolls out", "new range",
          "new line", "expands", "adds")
DEAL = ("deal", "discount", "price", "under ₹", "under rs", "₹", "rs.",
        "sale", "offer", "cashback", "free", "coupon", "starting at")
BABY = ("baby", "newborn", "infant", "toddler", "stroller", "diaper",
        "nappy", "feeding", "bottle", "crib", "nursery", "toy", "toys",
        "maternity", "babycare", "baby care", "car seat", "sterilizer",
        "wipes", "shampoo", "lotion", "pram", "parenting")
NOISE = ("ipo", "stock", "shares", "q1", "q2", "q3", "q4", "profit",
         "revenue", "results for the", "analyst", "nse", "bse",
         "acquires stake", "dividend",
         # crime/death — never postable on a parents' channel
         "rape", "raped", "murder", "killed", "arrested", "abduct",
         "sold for", "rescued", "rescue", "abuse", "death", "dies",
         "dead", "stillborn", "kidnap",
         # B2B market-research spam (IndexBox etc.)
         "market to 20", "market forecast", "market size", "cagr",
         "market to 2035", "market to 2030", "forecast to 20",
         "outlook", "industry report")
INDIA = ("india", "indian", "₹", "rs.", "mumbai", "delhi", "bangalore",
         "bengaluru", "chennai", "hyderabad", "pune", "kolkata",
         "gurgaon", "noida")


def fetch(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def scan() -> list:
    items, seen_guids = [], set()
    for q in QUERIES:
        url = ("https://news.google.com/rss/search?q="
               + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en")
        try:
            xml = fetch(url)
        except Exception as e:                     # noqa: BLE001
            print(f"WARN query {q[:40]!r}: {str(e)[:100]}")
            continue
        for m in re.finditer(r"<item>(.*?)</item>", xml, re.S):
            blk = m.group(1)
            t = re.search(r"<title>(.*?)</title>", blk, re.S)
            l = re.search(r"<link>(.*?)</link>", blk, re.S)
            d = re.search(r"<pubDate>(.*?)</pubDate>", blk, re.S)
            g = re.search(r"<guid[^>]*>(.*?)</guid>", blk, re.S)
            if not (t and l):
                continue
            guid = html.unescape(g.group(1)) if g else html.unescape(t.group(1))
            if guid in seen_guids:
                continue
            seen_guids.add(guid)
            title = html.unescape(t.group(1)).strip()
            # "Headline text - Source Name" — rpartition returns
            # (before, sep, after): BEFORE = headline, AFTER = source
            head, _, src = title.rpartition(" - ")
            items.append({
                "guid": guid,
                "title": (head or title).strip(),
                "source": (src or "Google News").strip(),
                "link": html.unescape(l.group(1)).strip(),
                "date": html.unescape(d.group(1)) if d else "",
            })
    return items


def age_hours(pubdate: str) -> float:
    try:
        dt = datetime.datetime.strptime(
            pubdate, "%a, %d %b %Y %H:%M:%S %Z").replace(
            tzinfo=datetime.timezone.utc)
        return max(0.0, (datetime.datetime.now(datetime.timezone.utc)
                         - dt).total_seconds() / 3600)
    except (ValueError, TypeError):
        return 999.0


def score(it: dict) -> float:
    n = (" " + it["title"].lower() + " ")
    if any(k in n for k in NOISE):
        return -10.0
    # HARD relevance gate: Google News fuzzily over-matches — without this,
    # a Winnipeg donation story ranked #1 on recency alone (seen live).
    if not any(k in n for k in BABY):
        return -10.0
    s = 0.0
    h = age_hours(it["date"])
    s += 5.0 if h <= 24 else (3.0 if h <= 72 else (1.0 if h <= 120 else -2.0))
    s += 2.5 * sum(1 for k in LAUNCH if k in n)
    s += 2.0 * sum(1 for k in DEAL if k in n)
    s += 1.5 * sum(1 for k in BABY if k in n)
    s += 2.0 if any(k in n for k in INDIA) else -1.5   # India-first audience
    return round(s, 2)


def caption(it: dict) -> str:
    lines = [f"🍼 <b>{html.escape(it['title'])}</b>"]
    h = age_hours(it["date"])
    when = "just now" if h <= 6 else (
        f"{int(h)}h ago" if h <= 48 else f"{int(h // 24)}d ago")
    lines.append(f"📰 {html.escape(it['source'])} · {when}")
    lines.append("")
    lines.append(f"👉 <a href=\"{html.escape(it['link'])}\">Read the full story</a>")
    if AMAZON_TAG:
        q = urllib.parse.quote("baby products")
        lines.append("")
        lines.append(f"🛒 <a href=\"https://www.amazon.in/s?k={q}"
                     f"&tag={AMAZON_TAG}\">Shop baby essentials on Amazon</a>")
        lines.append("<i>As an Amazon Associate we earn from qualifying "
                     "purchases.</i>")
    lines.append("")
    lines.append("#BabyProductsIndia #NewLaunches #BabyBasketIndia")
    return "\n".join(lines)


def post(text: str) -> dict:
    data = urllib.parse.urlencode({
        "chat_id": CHANNEL, "text": text, "parse_mode": "HTML",
        "disable_web_page_preview": "false"}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def main() -> int:
    if not TOKEN:
        print("BABY_BOT_TOKEN not set"); return 1
    posted = json.loads(STATE.read_text()) if STATE.exists() else []
    done = {p.get("guid") for p in posted}

    items = scan()
    ranked = sorted((i for i in items if i["guid"] not in done),
                    key=lambda i: -score(i))
    print(f"scan: {len(items)} raw, {len(ranked)} unseen")
    if not ranked:
        print("nothing new — quiet run"); return 0
    for i in ranked[:3]:
        print(f"  {score(i):>5} | {i['title'][:70]}")

    # product-news gate: a parents' deals channel posts launches/deals,
    # not donation drives or health disasters (seen live in scoring)
    good = [i for i in ranked
            if score(i) >= 4.0
            and (any(k in (" " + i["title"].lower() + " ") for k in LAUNCH)
                 or any(k in (" " + i["title"].lower() + " ") for k in DEAL))]
    if not good:
        print("no postable product news today — skipping"); return 0
    top = good[0]

    res = post(caption(top))
    if not res.get("ok"):
        print(f"POST FAILED: {res}"); return 1
    posted.append({"guid": top["guid"], "title": top["title"],
                   "at": datetime.datetime.now(
                       datetime.timezone.utc).isoformat(timespec="seconds"),
                   "msg_id": res["result"]["message_id"]})
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(posted[-500:], indent=1, ensure_ascii=False))
    print(f"posted: {top['title']!r} (msg {res['result']['message_id']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
