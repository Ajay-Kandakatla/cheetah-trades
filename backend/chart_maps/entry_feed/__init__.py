"""🧭 Entry feed — one read-only, normalized feed of GG / Luk / Stock Fessor entry candidates (BUILD SPEC entry-quality
2026-12-23 §5 Phase B). A cached snapshot + an event log, written only by fenced, default-off, cron-only hooks right
after each strategy's A+ gate; served read-only. Never scans, never fetches on a request, never applies the Pounce
allow-list, never imports the lane. UNMEASURED. See docs/pounce/entry_feed.md.
"""
