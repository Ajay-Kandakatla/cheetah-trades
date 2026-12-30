"""Common Watch: names, order and switches (Ajay via Dot, 2026-12-26: a DISPLAY-ONLY review page at the Watch route).
Nothing here is a trading rule. Read at CALL time as CC.NAME so a test can monkeypatch. Order is ours, not measured."""
from chart_maps.gajjala import constants as GC

COMMON_WATCH_ON = True                        # the review commit flips this one line
API_PATH = "/chart-maps/common-watch"
CHART_PATH = API_PATH + "/chart/{source}/{symbol}"
MINE_PATH = "/chart-maps/common-watch/mine"
MINE_SYMBOL_PATH = MINE_PATH + "/{symbol}"    # DELETE only (2026-12-29): off his list, nothing else
RICH_PARAM = "rich"                          # ?rich=1 on CHART_PATH, honoured for GAJJALA only (2026-12-29)
VERSION = 1
CARDS_MAX = 5                                 # his ask: "max five cards per strategy"
FOLD_ROWS_MAX = GC.TILE_LIMIT_DEFAULT         # derived (24): rows sent per fold; the true total is always served

GAJJALA, LUK, STOCKFESSOR = "gajjala", "luk", "stockfessor"
MINERVINI, BNF, ANTONACCI, PATTERNS = "minervini", "bnf", "antonacci", "patterns"
GROWTH, LONG_TERM = "growth", "long_term"
BLOCKS = (("intraday", "Intraday", (GAJJALA, LUK, STOCKFESSOR)),
          ("swing", "Swing", (MINERVINI, BNF, ANTONACCI, PATTERNS)),
          ("long_term", "Long Term", (GROWTH, LONG_TERM)))
SOURCES = tuple(s for _k, _t, ss in BLOCKS for s in ss)
STORED = (GAJJALA, LUK, STOCKFESSOR, PATTERNS, GROWTH, LONG_TERM)      # stored reads, built first (research adapters memoized)
HEAVY = (BNF, MINERVINI, ANTONACCI)                 # their tabs' own memos, warmed one after another in this order
NAMES = {GAJJALA: "Gajjala", LUK: "Luk (shadow)", STOCKFESSOR: "Stock Fessor", MINERVINI: "Minervini (SEPA Short Term)",
         BNF: "BNF 25-day dip", ANTONACCI: "Antonacci Top 10", PATTERNS: "Chart Patterns",
         GROWTH: "🚀 Explosive Growth", LONG_TERM: "📅 Long Term"}
PLAYBOOK = {s: ("day" if k == "intraday" else k) for k, _t, ss in BLOCKS for s in ss}
TABS = {GAJJALA: "/chart-maps?tab=gajjala", LUK: "/chart-maps?tab=luk", STOCKFESSOR: "/chart-maps?tab=stockfessor",
        MINERVINI: "/sepa?view=short_term", BNF: "/chart-maps?tab=bnf_dip", ANTONACCI: "/sepa?view=antonacci",
        PATTERNS: "/chart-maps?tab=patterns", GROWTH: "/chart-maps?tab=growth",
        LONG_TERM: "/chart-maps?tab=long_term"}
GG_WATCH_TO = "/chart-maps?tab=gajjala_watch&view=gg"
SLOT_STATES = {GAJJALA: ("confirmed",), LUK: ("confirmed",), MINERVINI: ("armed",)}   # a source not named never holds a slot
SLOT_SIDES = {LUK: ("long",)}                 # a source not named: long only as well (every other source is long)
BLOCKED_CARDS = (MINERVINI,)                  # Ajay 2026-12-26: rows only the market blocks are drawn too, never a pick

HONESTY = "Display only. No proven edge. Not a buy list."
ORDER_NOTE = "Order is ours, not measured."
TITLE = "👀 Watch List"                       # Ajay 2026-12-26: the visible name (key, route and paths stay)
