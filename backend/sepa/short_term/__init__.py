"""📐 SEPA Short Term — research view beside the strict 8/8 list (spec sepa_short_term v2.1, 2026-12-24).

Research only. Unmeasured. Not the strict 8/8 list. Nothing in this package writes to Mongo, pushes, trades or feeds
a trade route; the live scanner, the live Cheat / High Tight Flag tabs, A+ gates, broker, orders and risk do not
import it (tests/test_sst_live_unchanged.py).

  rules  — the one definitions module: every rule, number, label and source (stdlib only, light to import).
  bars   — one read of price_cache, the closed-bar rule, completed weeks and months.

Import the submodules directly (`from sepa.short_term import rules`); this file imports nothing so the MCP server can
load `rules` without the app.
"""
