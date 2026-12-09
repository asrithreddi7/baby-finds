# 🍼 BabyBasket India — baby-finds

Automated "what's new in baby products" posts to the Telegram channel
[@babybasketindia](https://t.me/babybasketindia). $0 forever:
Google News RSS (keyless) + Telegram Bot API, running on GitHub Actions.

## How it works
- `deals.yml` — cron 3×/day (10:00, 13:30, 18:30 IST), `workflow_dispatch` for manual runs
- `deals.py` — scan (6 recency-filtered RSS queries) → score (freshness +
  launch/deal keywords + baby relevance + India bonus, minus crime/market-spam/
  finance noise) → hard product-news gate → dedupe vs `state/posted.json` →
  post one item with source link + (when configured) Amazon Associates link
  + affiliate disclosure
- Quiet days = no post (by design; junk-free beats frequent)

## Secrets
- `BABY_BOT_TOKEN` — @freidaybot (channel admin)
- `AMAZON_TAG` — Associates tracking id (optional; set when approved)
