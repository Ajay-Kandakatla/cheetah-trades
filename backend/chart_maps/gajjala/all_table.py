"""📋 All strategies — the ranked table on 🚩 Gajjala's tab (SPEC 2026-11-13 REV 2 §3.2, WP-A). DISPLAY ORDER ONLY.

Ajay 2026-11-13, verbatim: "Hey can you build be a table like track record on Gajjals landing page.. Call all strategies.
I want this table to rank based how gajjals sees them.. He watches 18 stocks simultaneously I am unable to see that view
with car and tab lay out I will use this table format but I need tha track record like graph thoouhg So A+'s on top and
potental next and others close to strategies next liek EMA near kiss first, horizontal fade 9 EM Anad 25 EMA merge second
and VCP next reversal potental next with categories showing in the table"

WHAT. One row per (symbol, setup) for every card the five setup subs already list, built from those subs' OWN tiles
(tab.setup_tile — the stash still on them) and ranked in four tiers: 🎯 A+ (entry_marks.BREAK_STATES, newest break
first — tab._state_key) → 🧠 potential (potential.order_key, the ONE 🧠 engine) → forming, in his setup order
(constants.TABLE_SETUP_ORDER), each setup in its own sub's served order verbatim → a rule failed / stopped (same order).
The concatenation is cut at constants.TILE_LIMIT_MAX (tab._capped) FIRST; his 🚫 names then sit last IN THEIR TIER inside
the cut (tab.broker_bottom — the 2026-11-09 invariant: the list only reorders, it never pushes a row past the cut). The
first constants.GG_WATCH_N distinct names of the final order carry `in_watch` (a divider, never a cap).

Every row carries a lite spark of TODAY's bars (tab._tile_frame(doc, tf, v) — wide=False, never the 🎾 card's wide frame,
tab.py:1066 / 1431) in tape.LITE_KEYS shape, strided by catalysts.promo_tape.lite_payload, so the 🏁 mini draws it
preset with no per-row fetch. Tile bar session flags are support._SESSION_FLAG's ("pre" / "ah", chart_maps/support.py:1141;
an RTH bar carries none) — SPARK_SESSION inverts that map BY NAME into the tape's words (premarket / afterhours / rth).

PURE. No store, no fetch, no wall clock (`now` comes from tab.build). Every word the table prints is typed here and
nowhere else; every number is a served text from the tab's own formatters. Nothing here rings, gates, counts or
trades. UNMEASURED — no study says this order wins.

🩳 2026-11-16 — Ajay (screenshot of this table), verbatim: "Add a short interest colume fo this table when available".
A last head `si` ("Short interest") worded by the ONE house read (short_interest.read.si_block → its `chip` / `title`,
via si_cell); tab.build hands `block` an injected reader (`si_read`) called ONCE after the cut with the kept rows'
upper-cased symbols. The reader returns None when no short-interest store is reachable (the fault: SI_FAULT_TEXT is
served, every row kept) and a dict otherwise (a name absent from it = no record on file). A name with no FINRA record
prints NOTHING — never 0, never a dash. This module imports nothing from short_interest (the seam is the reader).
DISPLAY ONLY — GG's verified rule U10 (verified_rules.json): no short-interest threshold or filter anywhere; no rank,
tier, near order, gate or alert reads it. UNMEASURED.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from chart_maps import support as _SUP
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import entry_marks as EM
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import stages as SG                         # 📋 2026-12-03 — stages imports only constants
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import tape as TP
from chart_maps.gajjala import variant as V

log = logging.getLogger("chart_maps.gajjala.all_table")

ET = ZoneInfo("America/New_York")

# ── served words — the ONLY place the table's words are typed (the FE types none) ─────────────────────────────────
TIERS = ("aplus", "potential", "forming", "rest")                       # tier_key, rank order; tier = 1..4
TIER_WORDS = {"aplus": "🎯 A+", "potential": "🧠 potential",
              "forming": "forming — close to a setup", "rest": "a rule failed / stopped"}
# 2026-11-16 — Ajay (screenshot of this table): "Add a short interest colume fo this table when available". The house 🩳
# read (short_interest.read.si_block) words the cell; a name with no FINRA record on file prints NOTHING (never 0, never a
# dash). DISPLAY ONLY — GG's verified rule U10 (verified_rules.json:597): no short-interest threshold or filter anywhere.
HEADS = (("rank", "#"), ("symbol", "Ticker"), ("spark", "Tape"), ("category", "Category"), ("price", "Price"),
         ("plan", "Trigger / stop"), ("dist", "To trigger"), ("ema9", "To 9 EMA"), ("volume", "Volume"), ("float", "Float"),
         ("si", "Short interest"))
TITLE = "📋 All strategies — every card on his five setups, ranked the way he watches"
ORDER_TEXT = ("🎯 A+ first (newest break on top) · 🧠 potential next (trigger armed before building, then highest volume) · "
              "then forming, closest to a setup: 💋 EMA Kiss & Fly → ➖ Horizontal Fade (9 and 21 EMA merging) → "
              "🌀 Intraday VCP → 🎾 Reversal Squeeze → 🚩 Bull Flag, each in its own sub's order · then a rule failed / "
              "stopped · your 🚫 names last in their group")
WATCH_TEXT = ("GG's {n} — the first {n} names ({rows} rows; a name on two setups is listed twice). He watches {n} charts "
              "at once (your word, 2026-11-13). Every row below is still listed.")
EMPTY_TEXT_OPEN = "No card on any of his five setups right now — the next pass is at most {mins} away."
EMPTY_TEXT_CLOSED = "No card on any of his five setups on the {label} list."
MORE_TEXT = "{n} more rows below the {cap}-row transport cap — not shown this read"
FAULT_TEXT = "{n} row(s) could not be built this read — skipped, never hidden by a rule"
HONESTY = "display order only — no gate, count or alert changes · UNMEASURED"
# 2026-11-16 — Ajay: "Can you sort the table of all strategies by nearest to A+ support and then nearest to the EMA. please"
# (his answers: nearest = closest to the trigger; the EMA = the 9; a remembered toggle, GG's order one click away). A SECOND
# served order (`near_rank`) beside GG's (`rank`); the FE only picks which served rank to show — it never sorts.
SORT_GG, SORT_NEAR, SORT_VOL = "gg", "near", "vol"
# 📊 2026-12-02 — Ajay (screenshot of this table): "I need the top list by volume here" + "Highest volume traded from open
# is what I want to be on top". A THIRD served order (`vol_rank`) and HIS word makes it the served DEFAULT (a pick he
# already made in this browser still wins). "From open" = the regular session only (09:30 ET on): the card's own Volume
# number counts pre-market too (scanner._volume — Massive min.av), so this order reads the card's OWN stored 5-minute bars
# and sums the bars the support tape does NOT flag pre / AH (support._SESSION_FLAG). Closed bars only — the bar in
# progress is not in it yet (≤ 5 minutes behind the tape). DISPLAY ORDER ONLY — no gate, count or alert reads it.
SORTS = ((SORT_VOL, "Highest volume from the open"), (SORT_GG, "Gajjala's order"),
         (SORT_NEAR, "Nearest trigger → 9 EMA"))
SORT_DEFAULT = SORT_VOL
SORT_RANK_KEY = {SORT_GG: "rank", SORT_NEAR: "near_rank", SORT_VOL: "vol_rank"}
VOL_ORDER_TEXT = ("Most shares traded since the 09:30 open first (the card's own closed bars, regular session "
                  "only — pre-market not counted; the bar in progress joins when it closes) · a row with no bar since "
                  "the open yet sits after the ones that have one · your 🚫 names last")
RTH_VOL_TEXT = "{v} since 09:30"
RTH_VOL_FRAME_SUF = "5"                                             # the stored 5-minute tile frame (bars5) — both pages store it
NEAR_ORDER_TEXT = ("Nearest the trigger first (the To trigger number as printed, either side), then nearest the 9 EMA "
                   "(price vs the card's latest closed-bar 9 EMA) · a row with no trigger or no 9 EMA sits after the ones "
                   "that have it · your 🚫 names last")
EMA9_TITLE = "Price vs the card's 9 EMA on its latest closed bar ({tf}) — + above, − under"
# 🩳 2026-11-16 — the Short interest column's served keys and words (DISPLAY ONLY — U10).
SI_KEYS = ("si_text", "si_title", "si_stale", "si_asof")
SI_HEAD_TITLE = ("🩳 FINRA short interest at the last settlement, worded exactly as the 🩳 chip on every other board: "
                 "% of float when a float is on file, else % of shares outstanding, else the shares-short count · days to "
                 "cover · settlement m/d. Blank = no record on file — never 0. 'stale' = a newer settlement was due and "
                 "this app still holds the older one. Hover a cell for the settlement date. A data label — no rule, "
                 "rank or alert reads it.")
SI_FAULT_TEXT = ("🩳 short interest could not be read this build (no short-interest store reachable) — the column is "
                 "blank, not a count of zero")
# tile bar flag → the tape's session word, read off chart_maps/support.py:1141 BY NAME; a bar without `s` → SPARK_RTH
SPARK_SESSION = {flag: word for word, flag in _SUP._SESSION_FLAG.items()}
SPARK_RTH = "rth"
# 📋 2026-12-03 — Ajay (screenshot of this table, INV ×3 / AUID ×2), verbatim: "Where there are repeats here consolidate
# them" · "Show all tags and time stamps" · "Like it was in Bull, then in EMA then in Horizintal Fade and then Tennis ball
# and such but just need one with time stamp.. Its burying others". A per-NAME `names` block served BESIDE the unchanged
# per-card `rows` (docs/gajjala/all_table_one_row_per_name_2026_12_03.md): one row per name = its FIRST card in the picked
# order + one trail of every setup it was on today, built from the 🧭 stages engine (stages.py) over the tracker docs and
# rang A+ entries tab.build already holds, plus the card's break bar. A clock only beside the thing it clocks; an arrow
# only between two stored first-seen clocks. DISPLAY ONLY — no gate, count or alert reads it. UNMEASURED.
NAME_WORDS, CARD_WORDS = ("name", "names"), ("card", "cards")
NAMES_COUNT_TEXT = "{names} · {cards}"
NAMES_MORE_TEXT = "{names} ({cards}) below the {cap}-card transport cap — not shown this read"
NAMES_FAULT_TEXT = "the rows could not be folded by name this read — every card is listed on its own row"
WATCH_NAMES_TEXT = ("GG's {n} — the first {n} names. He watches {n} charts at once (your word, 2026-11-13). "
                    "Every name below is still listed.")
TRAIL_SRC = ("stage", "break")
TRAIL_MARKS = {"potential": SG.STAGE_WORDS["potential"].split()[0],
               **{s: SG.STAGE_WORDS[s] for s in SG.MILESTONE_STATES}}   # 🧠 · 🎯 A+ · triggered · stopped — NO partial / invalid
TRAIL_BREAK_WORD = "broke on the {at} bar"                              # the hover
TRAIL_BREAK_SHORT = TRAIL_BREAK_WORD.split(" on ")[0] + " {at}"         # the face: "broke {at}" — built, never retyped
TRAIL_MARK_WRAP = "({m})"
TRAIL_TAGS = (EM.GREEN_HEAD.split()[0], GT.VOL_DRIED_TEXT.split()[0])   # ("🟢", "💧")
TRAIL_NO_TIME = "no time on file"
TRAIL_JOINED = "first seen by a join pass — no first-seen time"
TRAIL_GONE = "no card now"
TRAIL_DIST = "{label} {v}"                                              # label = dict(HEADS)["dist"]
TRAIL_TITLE = ("One row per name — its first card in the picked order. Under it: every setup it was on today. "
               "An arrow joins setups in the order each was first seen as a {pot} potential (or its {aplus} alert rang) "
               "— that time is the {n}-minute pass that saw it. After a dot: setups with no first-seen time on file, "
               "or first seen on the same pass, in no time order — “{brk}” is the bar the break closed on; no time = none stored, never guessed. A state "
               "in brackets carries its own time. A dim setup has no card now. {green} / {dried} beside a setup belong "
               "to that setup's card. Hover or tap a setup for its own trigger / stop. Display only.")


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _et_of(t) -> Optional[datetime]:
    """An ET wall-clock bar stamp ("YYYY-MM-DD HH:MM", tab bars) → an aware ET datetime; an aware / naive ISO string is
    read the same way (naive = ET wall clock, the tile's own convention); anything else → None (never raises)."""
    if not isinstance(t, str) or len(t) < 16:
        return None
    try:
        d = datetime.strptime(t[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        try:
            d = datetime.fromisoformat(t.strip())
        except ValueError:
            return None
    return d.replace(tzinfo=ET) if d.tzinfo is None else d.astimezone(ET)


def tier_of(read: dict, is_potential: bool) -> str:
    """BREAK_STATES (entry_marks — aplus, triggered) → "aplus"; a 🧠 potential → "potential"; any other forming read →
    "forming"; everything else carded (partial, stopped) → "rest"."""
    st = (read or {}).get("state")
    if st in EM.BREAK_STATES:
        return TIERS[0]
    if is_potential:
        return TIERS[1]
    if st == "forming":
        return TIERS[2]
    return TIERS[3]


def spark_bars(doc: dict, tf: str, v=None) -> list:
    """TODAY's frame only — tab._tile_frame(doc, tf, v) with wide=False (the default; the 🎾 card's prior-session tail is
    never used here): [{t: epoch ms of the ET wall clock, c, s: premarket | afterhours | rth}]. A bar whose t / c does
    not parse is dropped."""
    out = []
    for b in GT._tile_frame(doc or {}, tf, v)["bars"]:
        if not isinstance(b, dict):
            continue
        d, c = _et_of(b.get("t")), GT._f(b.get("c"))
        if d is None or c is None:
            continue
        out.append({"t": int(d.timestamp() * 1000), "c": c, "s": SPARK_SESSION.get(b.get("s"), SPARK_RTH)})
    return out


def spark_of(tile: dict, *, doc: dict, read: dict, now: datetime, v=None, title: Optional[str] = None) -> dict:
    """The row's mini, tape.LITE_KEYS shape for GgEntryMiniTape (preset): `id` = "{SYM}|{setup}" (a row key, never a
    ledger id); bars = the Promo lite stride over spark_bars (t / c / s, every LITE_STRIDE-th + the last); ONE `alert`
    rule at the entry bar for a BREAK_STATES read whose entry bar parses, else none; tone = the tape composer's rule
    (the last close vs the trigger, tape.py) — None without a trigger or bars; `title` = the hover words."""
    from catalysts import promo_tape as PROMO
    read = read or {}
    g = tile.get("gajjala") or {}
    sym, setup = tile.get("symbol") or "", g.get("setup") or read.get("setup") or ""
    n = V.frame_minutes(tile.get("tf"), v)
    full = spark_bars(doc, tile.get("tf"), v)
    rules = []
    eb = _et_of(read.get("entry_bar_t"))
    if read.get("state") in EM.BREAK_STATES and eb is not None:
        rules.append({"key": "alert", "at": eb.isoformat(), "style": "solid", "tone": "alert",
                      "label": TP._w("alert", hhmm=eb.strftime("%H:%M"))})
    trig = GT._f(read.get("trigger"))
    tone = None
    if trig is not None and full:
        tone = "up" if full[-1]["c"] >= trig else "dn"
    return {"id": f"{sym}|{setup}", "ticker": sym, "tf": TP._w("tf", n=n), "lite": True,
            "bars": PROMO.lite_payload({"bars": full}, stride=PROMO.LITE_STRIDE)["bars"], "n_bars": len(full),
            "rules": rules, "title": title, "tone": tone, "note": None, "aria": TP._w("aria", sym=sym, n=n),
            "as_of": now.isoformat() if isinstance(now, datetime) else None}


def ema9_of(doc: dict, tf: str, v=None) -> Optional[float]:
    """The 9 EMA on the card frame's LATEST stored bar (tab._tile_frame — closed bars only; the curve tone is
    bars.EMA_TONES[0], never typed); None when the frame has no bar or the EMA is still warming on it (never 0)."""
    from chart_maps.gajjala import bars as B
    fr = GT._tile_frame(doc or {}, tf, v)
    n = len(fr.get("bars") or [])
    tone = B.EMA_TONES[0][0]
    vals = next((c.get("values") for c in fr.get("curves") or [] if isinstance(c, dict) and c.get("tone") == tone), None)
    if not n or not isinstance(vals, list) or len(vals) < n:
        return None
    e = GT._f(vals[n - 1])
    return e if e is not None and e > 0 else None


def rth_volume_of(doc: dict) -> Optional[float]:
    """📊 Shares traded since the open: the sum of `v` over the doc's stored 5-minute bars (today's frame only — the prior-session
    tail is a separate key and is never read) that carry NO pre / AH session flag (support._SESSION_FLAG's regular-session
    rule). None when no regular-session bar exists yet (pre-market, a doc with no frame) — never 0. A bar whose v does
    not parse is skipped."""
    tile = (doc or {}).get("tile") if isinstance((doc or {}).get("tile"), dict) else {}
    bars = tile.get(f"bars{RTH_VOL_FRAME_SUF}")
    flagged = set(SPARK_SESSION)
    tot, seen = 0.0, False
    for b in bars if isinstance(bars, list) else ():
        if not isinstance(b, dict) or b.get("s") in flagged:
            continue
        x = GT._f(b.get("v"))
        if x is None or x < 0:
            continue
        tot += x
        seen = True
    return tot if seen else None


def row_of(tile: dict, *, doc: dict, tier_key: str, pot_row: Optional[dict], scan_row: dict, now, v=None) -> dict:
    """One served row from the setup sub's OWN card (named keys only — never a "_"-prefixed stash, never bars/curves).
    state_word = the tile's served variant / grade label (long flag, near-kiss, VCP "B") else potential.state_word."""
    g = tile.get("gajjala") or {}
    sym = tile.get("symbol") or ""
    setup = g.get("setup") or ""
    read = ((doc or {}).get("setups") or {}).get(setup) or {}
    scan_row = scan_row or {}
    chips = g.get("chips") if isinstance(g.get("chips"), dict) else {}
    emoji, label = GT.SUB_META.get(setup, ("", setup))
    state = g.get("state")
    kind = pot_row.get("kind") if isinstance(pot_row, dict) else None
    state_word = g.get("variant_label") or g.get("grade_label") or PT.state_word(state, kind)
    category = f"{emoji} {label} · {state_word}"
    price = GT._f(g.get("_last"))
    price = price if price is not None else GT._f(scan_row.get("price"))
    change = GT._f(scan_row.get("change_pct"))
    volume = GT._f(chips.get("volume"))
    trig, stop = GT._f(g.get("trigger")), GT._f(g.get("stop"))
    dist = (trig - price) / price * 100 if (trig is not None and price is not None and trig > 0 and price > 0) else None
    e9 = ema9_of(doc, tile.get("tf"), v)
    e9_gap = (price - e9) / e9 * 100 if (e9 is not None and price is not None and price > 0) else None
    fl = chips.get("float") if isinstance(chips.get("float"), dict) else None
    rv = next((s.get("v") for s in tile.get("stats") or [] if isinstance(s, dict) and s.get("k") == GT.RVOL_STAT_KEY),
              None)
    state_label = g.get("state_label")
    rth_v = rth_volume_of(doc)
    return {"rank": None, "tier": TIERS.index(tier_key) + 1, "tier_key": tier_key, "tier_label": TIER_WORDS[tier_key],
            "symbol": sym, "name": tile.get("name"), "setup": setup, "setup_emoji": emoji, "setup_label": label,
            "state": state, "state_word": state_word, "state_label": state_label, "category_text": category,
            "kind": kind, "kind_label": pot_row.get("kind_label") if isinstance(pot_row, dict) else None,
            "href": tile.get("href"), "card_href": PT.deep_link(sym, setup, v), "tf": tile.get("tf"),
            "price": price, "price_text": GT._px(price), "change_pct": change, "change_text": GT._pct(change),
            "volume": volume, "volume_text": GT._compact(volume), "rth_volume": rth_v,
            "rth_volume_text": RTH_VOL_TEXT.format(v=GT._compact(rth_v)) if rth_v is not None else None, "rvol_text": rv if isinstance(rv, str) and rv else None,
            "float_text": (fl or {}).get("text") or None, "trigger": trig, "stop": stop,
            "risk_pct": GT._f(g.get("risk_pct")), "plan_text": g.get("plan_text"), "dist_pct": dist,
            "dist_text": GT._pct(dist), "ema9": e9, "ema9_text": GT._px(e9) if e9 is not None else None,
            "ema9_gap_pct": e9_gap, "ema9_gap_text": GT._pct(e9_gap),
            "ema9_title": EMA9_TITLE.format(tf=tile.get("tf") or "") if e9 is not None else None,
            "near_rank": None, "vol_rank": None, "entry_plan": GT.is_entry_plan(read), "in_watch": False,
            "vol_dried": chips.get("vol_dried") or None, **{k: None for k in SI_KEYS},
            "spark": spark_of(tile, doc=doc, read=read, now=now, v=v,
                              title=f"{category} · {state_label}" if state_label else category)}


def block(per_setup: dict, pots: list, *, reads_by: dict, flags, sess: dict, in_window: bool, now, v=None,
          scan_row: Callable, cad_min: int, si_read: Optional[Callable] = None, trackers: Optional[dict] = None,
          entries: Optional[dict] = None, session=None, is_today: bool = False) -> dict:
    """The served `table` block (SPEC §3.2 steps 1–7): tiers → concat → cut (tab._capped) → his 🚫 names last per tier
    INSIDE the cut (tab.broker_bottom) → rank 1..N → `in_watch` over the first GG_WATCH_N distinct names. A raising
    row is skipped and counted (faults_n / fault_text), never silent.
    🩳 2026-11-16: `si_read(symbols)` is called ONCE, after the cut and both ranks, with the kept rows' distinct
    upper-cased symbols. None (or a raise) = no short-interest store this build → `si_fault_text` = SI_FAULT_TEXT, every
    row kept, every si key None; a dict = the read ({SYM: si_block}; an absent name = no record on file, not a fault).
    📋 2026-12-03: `names` = names_block over the final rows and the pre-cut concat (`trackers` / `entries` = tab.build's
    trackers_today / words_entries, `session` / `is_today` its board session) — appended LAST with `names_fault_text`;
    a raise → `names` None + NAMES_FAULT_TEXT, every other key byte-identical."""
    reads_by = reads_by or {}
    pot_by = {(row["symbol"], row["setup"]): (key, row) for key, row, _d, _r in pots or []}
    tiers: dict = {k: [] for k in TIERS}
    faults = 0
    for setup in GC.TABLE_SETUP_ORDER:                              # his setup order — the stable input of every tier
        for idx, tile in enumerate(per_setup.get(setup) or []):
            try:
                sym = str(tile.get("symbol") or "").upper()
                doc = reads_by.get(sym) or {}
                read = (doc.get("setups") or {}).get(setup) or {}
                pot = pot_by.get((sym, setup))
                tk = tier_of(read, pot is not None)
                row = row_of(tile, doc=doc, tier_key=tk, pot_row=pot[1] if pot else None, scan_row=scan_row(sym),
                             now=now, v=v)
            except Exception as exc:                                # noqa: BLE001
                log.warning("gajjala all table: row %s/%s failed: %s", tile.get("symbol"), setup, exc)
                faults += 1
                continue
            if tk == TIERS[0]:
                k = GT._state_key(tile.get("gajjala") or {}, sym)
            elif tk == TIERS[1]:
                k = pot[0]
            else:
                k = (GC.TABLE_SETUP_ORDER.index(setup), idx)
            tiers[tk].append((k, row))
    rows = [r for t in TIERS for _k, r in sorted(tiers[t], key=lambda x: x[0])]
    n = len(rows)
    cut = GT._capped(rows)
    kept = cut["rows"]
    more_n = cut.get("more_n") or 0
    final = []
    for t in TIERS:                                                 # contiguous by construction
        final += GT.broker_bottom([r for r in kept if r["tier_key"] == t], flags)
    watch: list = []                                                # the first GG_WATCH_N DISTINCT names, final order
    for i, r in enumerate(final):
        r["rank"] = i + 1
        if r["symbol"] not in watch and len(watch) < GC.GG_WATCH_N:
            watch.append(r["symbol"])
        r["in_watch"] = r["symbol"] in watch
    watch_rows = sum(1 for r in final if r["in_watch"])
    for i, r in enumerate(near_order(final, flags)):
        r["near_rank"] = i + 1
    for i, r in enumerate(vol_order(final, flags)):
        r["vol_rank"] = i + 1
    si_fault = None
    if si_read is not None and final:
        syms = sorted({str(r.get("symbol") or "").upper() for r in final} - {""})   # ≤ TILE_LIMIT_MAX ≤ read.MAP_MAX_SYMBOLS
        try:
            si_by = si_read(syms)
        except Exception as exc:                                    # noqa: BLE001 — a raising fake; the real read returns None
            log.warning("gajjala all table: short interest read raised: %s", exc)
            si_by = None
        if si_by is None:                                           # no short-interest handle this build — the honest fault
            si_fault = SI_FAULT_TEXT
        else:
            attach_si(final, si_by if isinstance(si_by, dict) else {})
    empty = None
    if not final:
        empty = (EMPTY_TEXT_OPEN.format(mins=GT._mins(cad_min)) if in_window else
                 EMPTY_TEXT_CLOSED.format(label=(sess or {}).get("label")))
    names, names_fault = None, None
    try:                                                            # 📋 2026-12-03 — one row per name, beside `rows`
        names = names_block(final, rows, reads_by=reads_by, trackers=trackers, entries=entries, session=session,
                            clock=bool(is_today), cad_min=cad_min, v=v)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("gajjala all table: names block failed: %s", exc)
        names, names_fault = None, NAMES_FAULT_TEXT
    return {"title": TITLE, "heads": [{"key": k, "label": lb} for k, lb in HEADS], "order_text": ORDER_TEXT,
            "watch": {"n": GC.GG_WATCH_N, "rows": watch_rows,
                      "text": WATCH_TEXT.format(n=GC.GG_WATCH_N, rows=watch_rows)},
            "rows": final, "n": n, "more_n": more_n,
            "more_text": MORE_TEXT.format(n=more_n, cap=GC.TILE_LIMIT_MAX) if more_n else None,
            "faults_n": faults, "fault_text": FAULT_TEXT.format(n=faults) if faults else None,
            "empty_text": empty, "honesty": HONESTY, "tape_head": TP.TAPE_HEAD,
            "sorts": {"default": SORT_DEFAULT,
                      "options": [{"key": k, "label": lb, "rank_key": SORT_RANK_KEY[k],
                                   "text": {SORT_GG: ORDER_TEXT, SORT_NEAR: NEAR_ORDER_TEXT, SORT_VOL: VOL_ORDER_TEXT}[k]}
                                  for k, lb in SORTS],
                      "near_text": NEAR_ORDER_TEXT, "vol_text": VOL_ORDER_TEXT},
            "si_head_title": SI_HEAD_TITLE, "si_fault_text": si_fault,
            "names": names, "names_fault_text": names_fault}


# ── 📋 2026-12-03 — one row per name (SPEC allone REV 2 §3.2) ─────────────────────────────────────────────────────────
def _count(n: int, words: tuple) -> str:
    return f"{n} {words[0] if n == 1 else words[1]}"


def _sym_of(r) -> str:
    return str((r or {}).get("symbol") or "").upper()


def _trail_doc(doc):
    """[C7] A JOINED tracker doc (first_seen_mode == potential.FIRST_SEEN_MODES[1]) with a non-empty state_path → a
    shallow COPY whose FIRST path entry has at_et None (its first clock is the join pass, not a first sighting —
    entry_marks.first_on_potential's precedent); any other doc → the doc itself. Never mutates. → (doc, joined)."""
    if not isinstance(doc, dict) or doc.get("first_seen_mode") != PT.FIRST_SEEN_MODES[1]:
        return doc, False
    path = doc.get("state_path")
    if not isinstance(path, list) or not path:
        return doc, False
    path = list(path)
    path[0] = dict(path[0], at_et=None) if isinstance(path[0], dict) else path[0]
    return dict(doc, state_path=path), True


def _break_clock(read, session_iso) -> Optional[str]:
    """The read's break bar as an ET "HH:MM" close label (alerts.bar_close_et) when it is dated `session_iso`, else
    None. The bar the break closed on — never the time the name got on the setup."""
    from chart_maps.gajjala import alerts as AL                    # lazy (the entry_marks.py precedent)
    if not isinstance(read, dict) or not session_iso:
        return None
    d = AL.bar_close_et(read.get("entry_bar_t"))
    if d is None or d.date().isoformat() != session_iso:
        return None
    return d.strftime("%H:%M")


def _step_time(raw: list, read: dict, session_iso) -> tuple:
    """The STORED head clock of one trail step → (HH:MM | None, TRAIL_SRC word | None): the 🧭 stages engine's FIRST
    clock (raw[0].at_et) → "stage"; else the read's session-date break bar → "break"; else (None, None). Never any other
    field (never the base's first bar, never the read's as-of bar, never the wall clock)."""
    first = SG.clock_of(raw[0].get("at_et")) if raw and isinstance(raw[0], dict) else None
    if first is not None:
        return first, TRAIL_SRC[0]
    brk = _break_clock(read, session_iso)
    if brk is not None:
        return brk, TRAIL_SRC[1]
    return None, None


def _num_key(r: dict, rk: str, pos: dict) -> tuple:
    x = r.get(rk)
    ok = isinstance(x, (int, float)) and not isinstance(x, bool) and x == x
    return (not ok, x if ok else 0, pos.get(id(r), len(pos)))


def _trail_step(setup: str, *, row: Optional[dict], doc_in, entry_at, read: dict, session_iso, clock: bool) -> tuple:
    """One served step (SPEC §3.2 steps 4–5) → (step, stored head clock, raw steps, TRAIL_SRC word | None)."""
    doc, joined = _trail_doc(doc_in)
    raw = SG.steps(doc, entry_at=entry_at)
    at, src = _step_time(raw, read, session_iso)
    if not clock and src == TRAIL_SRC[1]:
        at, src = None, None                                        # a break bar is only ever a printed clock
    emoji, label = GT.SUB_META.get(setup, ("", setup))
    path = doc_in.get("state_path") if isinstance(doc_in, dict) else None
    last = path[-1] if isinstance(path, list) and path and isinstance(path[-1], dict) else {}
    if row is not None:
        state, kind = row.get("state"), row.get("kind")
    else:
        state = read.get("state") or last.get("state")
        kind = last.get("kind") if last.get("state") == state else None
    stage = SG.stage_of({"state": state, "kind": kind})
    mark = TRAIL_MARKS.get(stage) if stage else None
    i = next((k for k in range(len(raw) - 1, -1, -1) if raw[k]["stage"] == stage and raw[k]["at_et"]), None)
    rides = bool(mark and src == TRAIL_SRC[0] and i == 0)          # the head clock IS that state's clock
    mark_at = raw[i]["at_et"] if i is not None else None
    head = emoji
    if clock and src == TRAIL_SRC[0]:
        head += " " + at
    elif clock and src == TRAIL_SRC[1]:
        head += " " + TRAIL_BREAK_SHORT.format(at=at)
    head_clock = bool(clock and src is not None)
    own = mark_at if (clock and not rides) else None
    if not mark:
        text = head
    elif rides or not head_clock:
        text = head + " " + mark + (" " + own if own else "")
    else:
        text = head + " " + TRAIL_MARK_WRAP.format(m=mark + (" " + own if own else ""))
    tags = [t for t, on in ((TRAIL_TAGS[0], row is not None and row.get("entry_plan") is True),
                            (TRAIL_TAGS[1], row is not None and bool(row.get("vol_dried")))) if on]
    when = []
    if raw:
        tg = SG.tag(setup, raw, clock=clock) or {}
        when += [f"{s['word']} {s['at_et']}" if s["at_et"] else s["word"] for s in tg.get("steps") or []]
    if joined:
        when.append(TRAIL_JOINED)
    brk = _break_clock(read, session_iso)
    if clock and brk:
        when.append(TRAIL_BREAK_WORD.format(at=brk))
    if clock and src is None and mark_at is None:
        when.append(TRAIL_NO_TIME)
    if row is not None:
        dist = row.get("dist_text")
        parts = [row.get("category_text"), row.get("plan_text"),
                 TRAIL_DIST.format(label=dict(HEADS)["dist"], v=dist) if dist else None, *when, row.get("vol_dried")]
    else:
        parts = [f"{emoji} {label}", PT.state_word(state, kind) if state else None, *when, TRAIL_GONE]
    step = {"setup": setup, "emoji": emoji, "label": label, "at_et": at if clock else None, "at_src": src,
            "mark": mark, "mark_at": mark_at if clock else None, "state": state, "carded": row is not None, "sep": None,
            "text": text, "tags_text": " ".join(tags) or None,
            "title": SG.STEP_SEP.join(p for p in parts if isinstance(p, str) and p),
            "card_href": row.get("card_href") if row is not None else None}
    return step, at, raw, src


def names_block(final: list, all_rows: list, *, reads_by: dict, trackers: Optional[dict], entries: Optional[dict],
                session=None, clock: bool = False, cad_min: int, v=None) -> dict:
    """📋 2026-12-03 — ONE row per name over the served cards (SPEC allone REV 2 §3.2). PURE: reads nothing, never
    mutates a row or a doc. `final` = the served rows (ranked, cut); `all_rows` = the pre-cut concat (a name with any
    kept card lists its cut cards too). Per name: the lead per served order (its kept row with the smallest rank —
    its FIRST card in that order), the three name positions, `in_watch` (the GG lead's), the name's `rvol_text`, and
    the trail of every setup it was on today (cards ∪ tracker docs ∪ rang A+ entries) through the 🧭 stages engine."""
    if isinstance(session, datetime):
        session = session.date()
    session_iso = session.isoformat() if isinstance(session, date) else None
    trackers = trackers if isinstance(trackers, dict) else {}
    entries = entries if isinstance(entries, dict) else {}
    reads_by = reads_by or {}
    rks = [SORT_RANK_KEY[k] for k, _lb in SORTS]
    pos = {id(r): i for i, r in enumerate(final or [])}
    kept: dict = {}
    for r in final or []:
        kept.setdefault(_sym_of(r), []).append(r)
    cards: dict = {}
    for r in all_rows or []:
        cards.setdefault(_sym_of(r), []).append(r)
    tr_by: dict = {}
    for key, doc in trackers.items():
        if not (isinstance(key, tuple) and len(key) == 2 and isinstance(doc, dict)):
            continue
        if isinstance(doc.get("date"), str) and doc["date"] != session_iso:
            continue                                                # a doc of another session never lands here
        tr_by.setdefault(str(key[0] or "").upper(), {}).setdefault(key[1], doc)
    ent_by: dict = {}
    for key, at in entries.items():
        if isinstance(key, tuple) and len(key) == 3 and session_iso is not None and key[0] == session_iso:
            ent_by.setdefault(str(key[1] or "").upper(), {}).setdefault(key[2], at)
    out, leads = [], []
    for sym, krows in kept.items():
        crows = cards.get(sym) or krows
        lead = {rk: min(krows, key=lambda r, rk=rk: _num_key(r, rk, pos)) for rk in rks}
        by_setup: dict = {}
        for r in crows:
            by_setup.setdefault(r.get("setup"), r)
        have = set(by_setup) | set(tr_by.get(sym) or {}) | set(ent_by.get(sym) or {})
        read_setups = ((reads_by.get(sym) or {}).get("setups") or {})
        chain, loose = [], []
        for setup in [s for s in GC.SETUPS if s in have]:
            read = read_setups.get(setup) if isinstance(read_setups.get(setup), dict) else {}
            step, at, raw, src = _trail_step(setup, row=by_setup.get(setup), doc_in=(tr_by.get(sym) or {}).get(setup),
                                             entry_at=(ent_by.get(sym) or {}).get(setup), read=read,
                                             session_iso=session_iso, clock=clock)
            if src == TRAIL_SRC[0]:
                chain.append((SG.sort_key(raw, setup), step, at))
            else:
                loose.append((SG.sort_key([{"at_et": at}], setup), step, at))
        chain.sort(key=lambda p: p[0])
        loose.sort(key=lambda p: p[0])
        both = chain + loose
        trail = []
        for k, (_key, step, at) in enumerate(both):
            if k:                                                   # an arrow ONLY between two first-seen clocks, rising
                prev_at = both[k - 1][2]
                arrow = k < len(chain) and prev_at is not None and at is not None and prev_at < at
                step["sep"] = SG.TAG_SEP if arrow else SG.STEP_SEP
            trail.append(step)
        if len(trail) == 1 and trail[0]["at_et"] is None and trail[0]["mark_at"] is None:
            trail = []                                              # one setup, no stored time → no trail line
        prefix = f"{SG.day_label(session)}: " if (not clock and isinstance(session, date) and trail) else None
        text = ((prefix or "") + "".join((s["sep"] or "") + s["text"] for s in trail)) if trail else None
        out.append({"symbol": lead["rank"].get("symbol"), "cards_n": len(crows), "rank": None, "near_rank": None,
                    "vol_rank": None, "lead": {rk: lead[rk].get("setup") for rk in ("rank", "near_rank", "vol_rank")},
                    "in_watch": bool(lead["rank"].get("in_watch")),
                    "rvol_text": next((r["rvol_text"] for r in crows
                                       if isinstance(r.get("rvol_text"), str) and r["rvol_text"]), None),
                    "trail": trail, "trail_text": text, "trail_prefix": prefix})
        leads.append(lead)
    for rk in rks:
        order = sorted(range(len(out)), key=lambda j, rk=rk: _num_key(leads[j][rk], rk, pos))
        for p, j in enumerate(order):
            out[j][rk] = p + 1
    n = len(out)
    in_cards = sum(nm["cards_n"] for nm in out)
    gone = [s for s in cards if s not in kept]
    more_n, more_cards = len(gone), sum(len(cards[s]) for s in gone)
    return {"rows": out, "n": n, "cards_n": in_cards,
            "count_text": NAMES_COUNT_TEXT.format(names=_count(n, NAME_WORDS), cards=_count(in_cards, CARD_WORDS))
            if n else None,
            "more_n": more_n, "more_cards_n": more_cards,
            "more_text": NAMES_MORE_TEXT.format(names=_count(more_n, NAME_WORDS), cards=_count(more_cards, CARD_WORDS),
                                                cap=GC.TILE_LIMIT_MAX) if more_n else None,
            "watch_text": WATCH_NAMES_TEXT.format(n=GC.GG_WATCH_N),
            "trail_title": TRAIL_TITLE.format(n=cad_min, pot=TRAIL_MARKS["potential"], aplus=TRAIL_MARKS["aplus"],
                                              brk=TRAIL_BREAK_SHORT.format(at="HH:MM"), green=TRAIL_TAGS[0],
                                              dried=TRAIL_TAGS[1])}


def _shown_abs(x) -> Optional[float]:
    """|x| as the table PRINTS it (GT._pct, one decimal) — two rows the eye reads as equally near tie, so the 9 EMA
    breaks the tie (his "then nearest to the EMA"); None → None (sorts after every known value, never as 0)."""
    t = GT._pct(x)
    return abs(float(t.rstrip("%"))) if t else None


def near_order(rows: list, flags=None) -> list:
    """📋 2026-11-16 — the rows nearest the trigger first (|To trigger| as printed), then nearest the 9 EMA (|price vs
    the 9 EMA|), an unknown on either key after every known one, then GG's rank (stable). His 🚫 names last (the
    2026-11-09 invariant, tab.broker_bottom — a stable partition). Pure; a new list, the rows untouched."""
    inf = float("inf")

    def key(r):
        d, e = _shown_abs(r.get("dist_pct")), GT._f(r.get("ema9_gap_pct"))
        return (d is None, d if d is not None else inf, e is None, abs(e) if e is not None else inf,
                r.get("rank") or inf)
    return GT.broker_bottom(sorted(rows, key=key), flags)


def vol_order(rows: list, flags=None) -> list:
    """📊 2026-12-02 — most shares since the open first (rth_volume), a row with none after every known one, then GG's
    rank (stable — a name on two setups keeps GG's order between its rows). His 🚫 names last (tab.broker_bottom). Pure;
    a new list, the rows untouched."""
    inf = float("inf")

    def key(r):
        x = GT._f(r.get("rth_volume"))
        return (x is None, -x if x is not None else 0.0, r.get("rank") or inf)
    return GT.broker_bottom(sorted(rows, key=key), flags)


def attach_live(rows: list, live: dict) -> None:
    """The route's ONE fan-out: a row whose symbol has a usable print (chart_maps.board._snapshot_print — the board's
    own rule) gains live_price (4 dp) + live_price_text (tab._px). Never raises, never reorders."""
    from chart_maps import board as board_mod
    for r in rows if isinstance(rows, list) else ():
        try:
            snap = (live or {}).get(str(r.get("symbol") or "").upper())
            px = board_mod._snapshot_print(snap) if snap else None
            if px is not None:
                r["live_price"] = round(px, 4)
                r["live_price_text"] = GT._px(px)
        except Exception as exc:                                    # noqa: BLE001
            log.debug("gajjala all table: live print failed: %s", exc)


def si_cell(blk: Optional[dict]) -> dict:
    """The four served keys from the house block (short_interest.read.si_block). No block, or a block without a chip
    (a remembered miss / no record) → every key None: the cell prints nothing — never 0, never a dash. The float-
    suspect rule and the third 'N sh' basis are already inside the chip (read.chip_text); nothing is re-derived here."""
    if not isinstance(blk, dict) or not isinstance(blk.get("chip"), str) or not blk["chip"]:
        return {k: None for k in SI_KEYS}
    st = blk.get("stale")
    return {"si_text": blk["chip"], "si_title": blk.get("title") if isinstance(blk.get("title"), str) else None,
            "si_stale": bool(st) if isinstance(st, bool) else None, "si_asof": blk.get("settlement_date")}


def attach_si(rows: list, si_by: dict) -> None:
    """Fill SI_KEYS on each row from {SYM: block}. The lookup key is str(r.get("symbol") or "").upper() — the
    attach_live precedent (si_map keys are upper-cased; a tile's symbol is its raw string). Never raises, never
    reorders, never adds or drops a row."""
    by = si_by if isinstance(si_by, dict) else {}
    for r in rows if isinstance(rows, list) else ():
        try:
            r.update(si_cell(by.get(str(r.get("symbol") or "").upper())))
        except Exception as exc:                                    # noqa: BLE001
            log.debug("gajjala all table: short interest cell failed: %s", exc)


__all__ = ["TIERS", "TIER_WORDS", "HEADS", "TITLE", "ORDER_TEXT", "WATCH_TEXT", "EMPTY_TEXT_OPEN", "EMPTY_TEXT_CLOSED",
           "MORE_TEXT", "FAULT_TEXT", "HONESTY", "SPARK_SESSION", "SPARK_RTH", "SORT_GG", "SORT_NEAR", "SORT_VOL", "SORTS", "SORT_DEFAULT", "SORT_RANK_KEY", "VOL_ORDER_TEXT", "RTH_VOL_TEXT", "rth_volume_of", "vol_order",
           "NEAR_ORDER_TEXT", "EMA9_TITLE", "tier_of", "spark_bars", "spark_of", "ema9_of", "row_of", "near_order",
           "block", "attach_live", "SI_KEYS", "SI_HEAD_TITLE", "SI_FAULT_TEXT", "si_cell", "attach_si",
           "NAME_WORDS", "CARD_WORDS", "NAMES_COUNT_TEXT", "NAMES_MORE_TEXT", "NAMES_FAULT_TEXT", "WATCH_NAMES_TEXT",
           "TRAIL_SRC", "TRAIL_MARKS", "TRAIL_BREAK_WORD", "TRAIL_BREAK_SHORT", "TRAIL_MARK_WRAP", "TRAIL_TAGS",
           "TRAIL_NO_TIME", "TRAIL_JOINED", "TRAIL_GONE", "TRAIL_DIST", "TRAIL_TITLE", "names_block"]
