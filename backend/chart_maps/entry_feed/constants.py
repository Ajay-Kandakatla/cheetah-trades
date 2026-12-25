"""🧭 Entry feed — the switches, names and research parameters (BUILD SPEC entry-quality 2026-12-23 §5 B1).

Read at CALL time everywhere (`EC.NAME`, never `from constants import NAME`) so a test can monkeypatch any of them.
Nothing here is a rule of a trader: the feed only re-labels what each strategy's own pass already decided. UNMEASURED.
"""
from chart_maps.gajjala import constants as GC

# ── the switch (brief: "Keep the new worktree prototype default off until separately tested") ─────────────────────
ENTRY_FEED_PUBLISH_ON = False               # brief-decided default OFF — the hooks (B2/B3/B4) publish nothing while False

# ── the schema ─────────────────────────────────────────────────────────────────────────────────────────────────────
FEED_SCHEMA = 1                             # MINE — bump when CANDIDATE_KEYS change shape
ID_PREFIX = f"c{FEED_SCHEMA}-"              # derived — "c1-"
ID_HASH_LEN = 24                            # MINE — hex chars of the sha256 kept in a candidate id (spec §5 B1)
ID_PENDING = "pending"                      # spec §5 B1 — the id part when no entry bar printed yet

# ── retention ──────────────────────────────────────────────────────────────────────────────────────────────────────
FEED_EVENTS_TTL_DAYS = GC.LEDGER_TTL_DAYS   # derived (30) — HIS CALL #14 (feed event retention), the house ledger TTL
_DAY_SEC = 86400

# ── the collections the feed WRITES (publish.py only, its own handle) ────────────────────────────────────────────
SNAPSHOT = "entry_feed_snapshot"            # _id "{session}|{strategy}|{side}" — the whole candidate list, replaced
EVENTS = "entry_feed_events"                # _id "{candidate id}|{feed_state}" — one doc per transition, insert-only
STATE = "entry_feed_state"                  # _id "seq" — the server-side event counter ($inc)
STATUS = "entry_feed_status"                # _id "{strategy}" — the publisher's own health (never a pass doc's errors)
WRITE_COLLS = (SNAPSHOT, EVENTS, STATE, STATUS)
SEQ_ID = "seq"

# ── the strategies fed (GG1 is retired, never fed) ───────────────────────────────────────────────────────────────
GG, LUK, SF = "gajjala", "luk", "stockfessor"
STRATEGIES = (GG, LUK, SF)
SF_VARIANT = "stockfessor"                  # MINE — SF has no gajjala.variant.Variant; its own key
SIDES = ("long", "short")
