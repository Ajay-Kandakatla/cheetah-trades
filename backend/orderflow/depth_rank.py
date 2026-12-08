"""🧱 Order Flow tab — the rank core: one score per sampled book, the order, the payload (spec orderflow_tab §3.1, WP-A, 2026-12-07).

Ajay 2026-12-07, verbatim: "create a new tab for order flow for strategy to pick stock give me the top list of 5 based
on most monstrous order book"
His calls 2026-12-07: Q1 yes (ONE rank, 🧱 tab only), Q2 yes (build), Q3 = (a) untouched wall $, Q5 dwell 30 s
placeholder, Q6 = (a) never a slot his books hold, Q7 sample only while the tab is open, Q9 NOT answered (nothing is
stored: no ledger, no per-sample numbers on disk).
🔴 OUTSIDE Gajjala's playbook (he says "I don't use level2 at all"). UNMEASURED: no study shows a big book picks a
winner. DISPLAY ONLY: no alert, gate, push, size, lane or board column reads this module. READ-ONLY.

Pure: stdlib + `.depth` only. Every per-second number comes from the ONE engine, `depth.aggregate()`, run over the
service's own 1-second heat ring. There is no threshold anywhere: a name is unranked only when its state is not ok
or it has no window.
"""
from __future__ import annotations

import hashlib
import math
import statistics
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from orderflow import depth as D

# ---------------------------------------------------------------------------------------------------------------
# Constants (spec §3.1 — exact names)
# ---------------------------------------------------------------------------------------------------------------

RANK_TOP_N = 5                               # his number: "top list of 5"
RANK_TAB_LABEL = "\U0001F9F1 Order Flow"     # = TAB_META.order_flow.label (pinned by WP-D)
RANK_DWELL_S = 30                            # MINE - P0-b settle probe pending (RTH). HIS CALL Q5 (12-07): the 30 s placeholder
RANK_LEASE_TTL_S = 60                        # = live_hub.INTEREST_TTL_SEC (2 x CARD_LIVE_SEC); equality pinned by WP-D
RANK_BY = ("wall_untouched", "book_usd", "imbalance")      # keys only
RANK_BY_DEFAULT = "wall_untouched"           # HIS CALL Q3 = (a), Ajay 2026-12-07; the % from mid is always shown beside the $

RTH_OPEN_ET, RTH_CLOSE_ET = (9, 30), (16, 0)
EXT_OPEN_ET, EXT_CLOSE_ET = (4, 0), (20, 0)
SESSIONS = ("pre", "rth", "post", "closed")

ROLE_BOOK, ROLE_SAMPLER = "book", "sampler"
RANK_STATE_IDLE = "idle"                     # no lease: the tab is not open
RANK_STATE_NO_SLOT = "no_slot"               # every depth slot holds one of his 📖 books (Q6 = a)

SIDE_NAMES = {D.SIDE_BID: "bid", D.SIDE_ASK: "ask"}

# The selector labels (the spec's own names for the three keys: §2 "untouched $", Q3 (b) "total visible $",
# Q3 (c) "most one-sided").
BY_LABELS = {
    "wall_untouched": "untouched wall $",
    "book_usd": "total visible $",
    "imbalance": "most one-sided (imbalance)",
}

# ---------------------------------------------------------------------------------------------------------------
# Words (spec §3.1 — exact, served, shown only inside the ⓘ fold)
# ---------------------------------------------------------------------------------------------------------------

RANK_UNMEASURED = ("UNMEASURED — no study shows a big order book picks a winner. Research display only: nothing here "
                   "alerts, gates, pushes or sizes a trade.")
RANK_GG_NOTE = ("🔴 Outside Gajjala's playbook — he says \"I don't use level2 at all\". Your 👀 Watch picks the names; "
                "this only shows their books.")
RANK_DEPTH_NOTE = ("A deep book usually means smaller moves, not bigger ones (Cont-Kukanov-Stoikov 2014; "
                   "Ahn-Bae-Chan 2001).")
RANK_BAIT_NOTE = ("Orders can be pulled any second — about 1 in 3 limit orders is cancelled within 2 s (Hasbrouck-Saar "
                  "2009). Thin, pre-market and after-hours books carry the most fake size. \"Untouched\" counts only "
                  "size that stayed every second of the sample: a fill and a cancel look the same here, so a wall being "
                  "traded into scores LOW and a quiet wall far from price scores HIGH. A price that scrolled out of view "
                  "counts as gone.")
RANK_VENUE_NOTE = ("Depth comes from Nasdaq and IEX only. The other names in the venue list are market makers and "
                   "best-price quotes from other exchanges; those quotes vanish when they leave the best price, and "
                   "that counts as gone.")
RANK_PRICE_NOTE = ("Every order is biased by share price: dollars favour high-priced names, shares favour sub-dollar "
                   "names. Compare names at a similar price.")
RANK_NULLS_NOTE = ("Nothing on this tab is measured. Cousins we did measure: our bar-based absorption tag tested "
                   "INVERTED (−0.09% vs +1.68%, 11-30); all 8 POC rules tested NULL; resting-liquidity levels stopped "
                   "at the random-walk check with no verdict (11-24); the demand-zone reversal reads Deep Demand, Zone "
                   "pad and Enterable found no edge.")
RANK_IDLE = "paused — open this tab to sample books"
RANK_NO_SLOT = "paused — all {n} depth slots hold your 📖 books; this tab never takes one"
RANK_FIRST_PASS = "first pass ≈ {m} min"


def no_slot_words(n: int) -> str:
    return RANK_NO_SLOT.format(n=int(n))


def first_pass_words(names: int, slots: int, dwell_s: int) -> str:
    """⌈names / slots⌉ x dwell, in minutes (one decimal). Swap overhead and settle are UNMEASURED (P0-b) and not added,
    so this is the low end of the §3.2 table."""
    s = max(1, int(slots))
    n = max(0, int(names))
    secs = -(-n // s) * max(0, int(dwell_s))
    return RANK_FIRST_PASS.format(m=f"{secs / 60.0:.1f}")


def _rule_rev() -> str:
    """sha1[:12] of THIS file's own bytes (the depth.CORE_REV pattern); "unknown" when the file cannot be read."""
    try:
        with open(__file__, "rb") as fh:
            return hashlib.sha1(fh.read()).hexdigest()[:12]
    except Exception:
        return "unknown"


RANK_RULE_REV = _rule_rev()


# ---------------------------------------------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------------------------------------------


def session_of(epoch: float) -> str:
    """"pre" | "rth" | "post" | "closed" by the ET wall clock. Saturday / Sunday are closed; holidays are not known
    here (no calendar import) and read as their weekday session."""
    if not _finite(epoch):
        return "closed"
    dt = datetime.fromtimestamp(float(epoch), D.ET)
    if dt.weekday() >= 5:
        return "closed"
    hm = (dt.hour, dt.minute)
    if EXT_OPEN_ET <= hm < RTH_OPEN_ET:
        return "pre"
    if RTH_OPEN_ET <= hm < RTH_CLOSE_ET:
        return "rth"
    if RTH_CLOSE_ET <= hm < EXT_CLOSE_ET:
        return "post"
    return "closed"


# ---------------------------------------------------------------------------------------------------------------
# The score (spec §3.1)
# ---------------------------------------------------------------------------------------------------------------


def _full(col: D.HeatCol) -> bool:
    return len(col.bp) > 0 and len(col.ap) > 0


def _levels(col: D.HeatCol) -> Tuple[List[dict], List[dict]]:
    """The column back as `Book.levels()`-shaped lists, best first (the heat arrays hold bids ascending)."""
    bids = [{"price": p, "size": s} for p, s in zip(reversed(col.bp), reversed(col.bs))]
    asks = [{"price": p, "size": s} for p, s in zip(col.ap, col.as_)]
    return bids, asks


def window(cols: Sequence[D.HeatCol], dwell_s: int) -> List[D.HeatCol]:
    """From the first column where both sides are non-empty, every column inside the next `dwell_s` seconds."""
    start = next((c for c in cols if _full(c)), None)
    if start is None:
        return []
    end = start.t + max(1, int(dwell_s))
    return [c for c in cols if start.t <= c.t < end]


def tail(cols: Sequence[D.HeatCol], dwell_s: int) -> List[D.HeatCol]:
    """The last `dwell_s` seconds of a ring (a held book is summarised from its own ring, no subscribe)."""
    if not cols:
        return []
    last = cols[-1].t
    return [c for c in cols if c.t > last - max(1, int(dwell_s))]


def untouched_sizes(cols: Sequence[D.HeatCol]) -> Dict[Tuple[str, float], Tuple[float, float]]:
    """(side, price) -> (min size, peak size) over the columns. A price absent from any column counts 0 there: a
    fill, a cancel, a scroll-out and a venue leaving the inside all lower it the same way (`PULLED_NOTE`)."""
    seen: Dict[Tuple[str, float], List[float]] = {}
    n = len(cols)
    for i, c in enumerate(cols):
        for side, ps, ss in (("bid", c.bp, c.bs), ("ask", c.ap, c.as_)):
            for p, s in zip(ps, ss):
                key = (side, float(p))
                acc = seen.get(key)
                if acc is None:
                    acc = [0.0] * n
                    seen[key] = acc
                acc[i] += float(s)
    return {k: (min(v), max(v)) for k, v in seen.items()}


def _mid_spread(col: D.HeatCol) -> Tuple[Optional[float], Optional[float]]:
    if not _full(col):
        return None, None
    bb, ba = col.bp[-1], col.ap[0]
    mid = round((bb + ba) / 2.0, 6)
    spread_pct = round(100.0 * (ba - bb) / mid, 3) if mid > 0 else None
    return mid, spread_pct


def _usd(x: float) -> float:
    return round(float(x), 2)


def _median(xs: List[float]) -> Optional[float]:
    return float(statistics.median(xs)) if xs else None


def _held_s(win: Sequence[D.HeatCol], side: str, price: float) -> int:
    held = 0
    prev_t: Optional[int] = None
    for c in reversed(win):
        if prev_t is not None and prev_t - c.t != D.HEAT_STEP_S:
            break
        ps = c.bp if side == "bid" else c.ap
        if float(price) not in [float(p) for p in ps]:
            break
        held += D.HEAT_STEP_S
        prev_t = c.t
    return held


def summarise(cols: Sequence[D.HeatCol], *, dwell_s: int) -> Optional[dict]:
    """One sample -> the row numbers (spec §3.1). None when there is no window (no column with both sides)."""
    win = window(cols, dwell_s)
    if not win:
        return None
    bid_usd, ask_usd, bid_sh, ask_sh, book_usd, imbs = [], [], [], [], [], []
    added = {"added_bid": None, "pulled_bid": None, "added_ask": None, "pulled_ask": None}
    prev: Optional[D.HeatCol] = None
    for c in win:
        bids, asks = _levels(c)
        p = prev if prev is not None and c.t - prev.t == D.HEAT_STEP_S else None
        pb, pa = _levels(p) if p is not None else (None, None)
        agg = D.aggregate(bids, asks, pb, pa)
        b_usd = sum(lv["price"] * lv["size"] for lv in bids)
        a_usd = sum(lv["price"] * lv["size"] for lv in asks)
        bid_usd.append(b_usd)
        ask_usd.append(a_usd)
        bid_sh.append(sum(lv["size"] for lv in bids))
        ask_sh.append(sum(lv["size"] for lv in asks))
        book_usd.append(b_usd + a_usd)
        if agg["imbalance_pct"] is not None:
            imbs.append(agg["imbalance_pct"])
        for k in added:
            v = agg[k]
            if v is not None:
                added[k] = (added[k] or 0.0) + v
        prev = c

    last = win[-1]
    # mid / spread from the last FULL column of the window: a one-sided last column never blanks the % from mid
    mid, spread_pct = _mid_spread(next(c for c in reversed(win) if _full(c)))

    wall = None
    best: Optional[Tuple[tuple, str, float, float, float, float]] = None
    for (side, price), (low, peak) in untouched_sizes(win).items():
        usd = price * low
        if usd <= 0:
            continue
        # largest $ first; ties (deterministic): the bid side, then the price nearer the touch
        key = (usd, side == "bid", price if side == "bid" else -price)
        if best is None or key > best[0]:
            best = (key, side, price, low, peak, usd)
    if best is not None:
        _, side, price, low, peak, usd = best
        wall = {
            "side": side, "price": price, "untouched_sh": low, "untouched_usd": _usd(usd), "peak_sh": peak,
            "dist_pct": round(100.0 * (price - mid) / mid, 3) if mid else None,
        }

    wall_now = None
    lb, la = _levels(last)
    big: Optional[Tuple[float, str, float, float]] = None
    for side, lvls in (("bid", lb), ("ask", la)):
        for lv in lvls:
            usd = lv["price"] * lv["size"]
            if usd > 0 and (big is None or usd > big[0]):
                big = (usd, side, lv["price"], lv["size"])
    if big is not None:
        usd, side, price, sh = big
        wall_now = {"side": side, "price": price, "sh": sh, "usd": _usd(usd), "held_s": _held_s(win, side, price)}

    return {
        "dwell_s": int(dwell_s),
        "n_s": len(win),
        "book_usd": _usd(_median(book_usd)),
        "bid_usd": _usd(_median(bid_usd)),
        "ask_usd": _usd(_median(ask_usd)),
        "bid_sh": _median(bid_sh),
        "ask_sh": _median(ask_sh),
        "imbalance_pct": _median(imbs),
        "wall": wall,
        "wall_now": wall_now,
        "added_bid": added["added_bid"],
        "pulled_bid": added["pulled_bid"],
        "added_ask": added["added_ask"],
        "pulled_ask": added["pulled_ask"],
        "spread_pct": spread_pct,
        "mid": mid,
    }


# ---------------------------------------------------------------------------------------------------------------
# One result per symbol (the service stamps it)
# ---------------------------------------------------------------------------------------------------------------


def make_result(symbol: str, summary: Optional[dict], *, pass_id: int, sampled_at: float, yours: bool,
                state: str, text: Optional[str] = None, venues_seen: Optional[List[str]] = None,
                sane: Optional[bool] = None) -> dict:
    """A ranked result needs state ok AND a summary; anything else is a not-ranked result with words."""
    out: Dict[str, Any] = {"symbol": symbol, "pass_id": int(pass_id), "sampled_at": float(sampled_at),
                           "yours": bool(yours)}
    if state == D.STATE_OK and summary is not None:
        out.update({"state": D.STATE_OK, "text": None, "summary": dict(summary),
                    "venues_seen": list(venues_seen or []), "sane": bool(sane) if sane is not None else None})
    else:
        st = state if state != D.STATE_OK else D.STATE_WAITING
        out.update({"state": st, "text": text if text is not None else D.state_words(st), "summary": None})
    return out


def _ranked(r: Optional[dict]) -> bool:
    return isinstance(r, dict) and r.get("state") == D.STATE_OK and isinstance(r.get("summary"), dict)


# ---------------------------------------------------------------------------------------------------------------
# The order (spec §3.1)
# ---------------------------------------------------------------------------------------------------------------


def pick_by(by: Any) -> str:
    """A bad `by` falls back to RANK_BY_DEFAULT; the payload echoes the key actually used."""
    return by if isinstance(by, str) and by in RANK_BY else RANK_BY_DEFAULT


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _num(x: Any) -> Optional[float]:
    return float(x) if _finite(x) else None


def order_key(row: dict, by: str) -> tuple:
    """wall_untouched: (-wall.untouched_usd, -book_usd, symbol) · book_usd: (-book_usd, -wall.untouched_usd, symbol)
    · imbalance: (-abs(imbalance_pct), -book_usd, symbol). A missing number sorts last on its key (a leading flag)."""
    by = pick_by(by)
    sym = str(row.get("symbol") or "")
    wall = row.get("wall") if isinstance(row.get("wall"), dict) else None
    wu = _num(wall.get("untouched_usd")) if wall else None
    bu = _num(row.get("book_usd"))
    imb = _num(row.get("imbalance_pct"))

    def k(v: Optional[float]) -> Tuple[int, float]:
        return (1, 0.0) if v is None else (0, -v)

    if by == "book_usd":
        return (k(bu), k(wu), sym)
    if by == "imbalance":
        return (k(None if imb is None else abs(imb)), k(bu), sym)
    return (k(wu), k(bu), sym)


# ---------------------------------------------------------------------------------------------------------------
# The payload (spec §3.3)
# ---------------------------------------------------------------------------------------------------------------


def poll_ms(dwell_s: int) -> int:
    return int(min(int(dwell_s), RANK_LEASE_TTL_S // 2) * 1000)


def _row(r: dict, rank: Optional[int], now: float) -> dict:
    s = r["summary"]
    at = r["sampled_at"]
    return {
        "symbol": r["symbol"], "rank": rank, "pass_id": r["pass_id"], "session": session_of(at),
        "sampled_et": D.et_stamp(at), "age_s": int(round(max(0.0, now - at))), "dwell_s": s.get("dwell_s"),
        "n_s": s.get("n_s"), "yours": bool(r.get("yours")), "book_usd": s.get("book_usd"),
        "bid_usd": s.get("bid_usd"), "ask_usd": s.get("ask_usd"), "bid_sh": s.get("bid_sh"),
        "ask_sh": s.get("ask_sh"), "imbalance_pct": s.get("imbalance_pct"), "wall": s.get("wall"),
        "wall_now": s.get("wall_now"), "added_bid": s.get("added_bid"), "pulled_bid": s.get("pulled_bid"),
        "added_ask": s.get("added_ask"), "pulled_ask": s.get("pulled_ask"), "spread_pct": s.get("spread_pct"),
        "mid": s.get("mid"), "venues_seen": list(r.get("venues_seen") or []), "sane": r.get("sane"),
    }


def _sorted(results: List[dict], by: str) -> List[dict]:
    return sorted(results, key=lambda r: order_key(dict(r["summary"], symbol=r["symbol"]), by))


def rank_payload(results: Dict[str, dict], *, by: str, now: float, fake: bool, state: str, text: Optional[str],
                 universe: List[str], books_open: List[str], sampler_slots: int, max_symbols: int,
                 pass_id: int, pass_done_at: Optional[float], last_pass_s: Optional[float],
                 completed: Optional[Dict[str, dict]] = None) -> dict:
    """`results` = the latest result per symbol. `completed` = the frozen results of the latest COMPLETED pass (the
    service keeps it, because a new pass overwrites `results` name by name); when absent it is read off `results`
    as the entries stamped `pass_id - 1`.

    rows = the first RANK_TOP_N of the latest completed pass by `order_key(by)`. rest = the remainder of that pass,
    then each other universe name's latest result (current or older pass), each with its age. A symbol is listed
    once. not_ranked = universe names whose result is not ok."""
    by = pick_by(by)
    uni = [s for s in universe]
    uset = set(uni)
    results = {k: v for k, v in (results or {}).items() if k in uset and isinstance(v, dict)}
    if completed is None:
        done = {k: v for k, v in results.items() if pass_done_at is not None and v.get("pass_id") == pass_id - 1}
    else:
        done = {k: v for k, v in completed.items() if k in uset and isinstance(v, dict)}
    if pass_done_at is None:
        done = {}

    ranked_done = _sorted([v for v in done.values() if _ranked(v)], by)
    rows = [_row(r, i + 1, now) for i, r in enumerate(ranked_done[:RANK_TOP_N])]
    rest = [_row(r, RANK_TOP_N + i + 1, now) for i, r in enumerate(ranked_done[RANK_TOP_N:])]
    listed = {r["symbol"] for r in ranked_done}
    others = [v for k, v in results.items() if k not in listed and _ranked(v)]
    others.sort(key=lambda r: (-int(r.get("pass_id", 0)),) + order_key(dict(r["summary"], symbol=r["symbol"]), by))
    rest += [_row(r, None, now) for r in others]
    listed |= {r["symbol"] for r in others}

    not_ranked = []
    for sym in uni:
        if sym in listed:
            continue
        r = results.get(sym) or done.get(sym)
        if r is not None and not _ranked(r):
            not_ranked.append({"symbol": sym, "state": r.get("state"), "text": r.get("text")})

    payload = {
        "rev": D.CORE_REV,
        "rank_rev": RANK_RULE_REV,
        "fake": bool(fake),
        "banner": D.FAKE_BANNER if fake else None,
        "state": state,
        "text": text,
        "as_of_et": D.et_stamp(now),
        "by": by,
        "by_options": [{"key": k, "label": BY_LABELS[k]} for k in RANK_BY],
        "top_n": RANK_TOP_N,
        "dwell_s": RANK_DWELL_S,
        "poll_ms": poll_ms(RANK_DWELL_S),
        "pass_id": int(pass_id),
        "pass_done_et": D.et_stamp(pass_done_at),
        "last_pass_s": last_pass_s,
        "slots": {"max": int(max_symbols), "sampler": int(sampler_slots), "books_open": list(books_open)},
        "universe_n": len(uni),
        "sampled_n": sum(1 for s in uni if s in results),
        "rows": rows,
        "rest": rest,
        "not_ranked": not_ranked,
        "notes": {
            "unmeasured": RANK_UNMEASURED, "gg": RANK_GG_NOTE, "depth": RANK_DEPTH_NOTE, "bait": RANK_BAIT_NOTE,
            "venue": RANK_VENUE_NOTE, "price": RANK_PRICE_NOTE, "nulls": RANK_NULLS_NOTE, "honesty": D.HONESTY,
            "coverage": D.COVERAGE, "pulled": D.PULLED_NOTE,
        },
    }
    return D.clean(payload)


__all__ = [
    "RANK_TOP_N", "RANK_TAB_LABEL", "RANK_DWELL_S", "RANK_LEASE_TTL_S", "RANK_BY", "RANK_BY_DEFAULT", "RANK_RULE_REV",
    "RTH_OPEN_ET", "RTH_CLOSE_ET", "EXT_OPEN_ET", "EXT_CLOSE_ET", "ROLE_BOOK", "ROLE_SAMPLER", "RANK_STATE_IDLE",
    "RANK_STATE_NO_SLOT", "RANK_UNMEASURED", "RANK_GG_NOTE", "RANK_DEPTH_NOTE", "RANK_BAIT_NOTE", "RANK_VENUE_NOTE",
    "RANK_PRICE_NOTE", "RANK_NULLS_NOTE", "RANK_IDLE", "RANK_NO_SLOT", "window", "tail", "summarise", "order_key",
    "rank_payload", "session_of", "make_result", "pick_by", "untouched_sizes", "no_slot_words", "first_pass_words",
    "poll_ms",
]
