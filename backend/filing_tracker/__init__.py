"""📑 Filings tab (2026-12-16) — StockTwits @FilingTracker posts, the price since each post, and the 🔥 Hottest
attributes of each name. A FACT TABLE: nothing here judges a post or claims it predicts anything.

Modules (spec `filings`, rev 2):
- `feed`       — reads the @FilingTracker stream through `stocktwits_client.fetch_user_stream` and stores each post
                 (`filing_tracker_posts`, `filing_tracker_state`).
- `progress`   — price at post, High / Low and last since the post (`filing_tracker_progress`).
- `attributes` — sector / theme / heat / fundamentals from the 🔥 Hottest engines.
- `board`      — the served payload of `GET /chart-maps/filings`.
"""
