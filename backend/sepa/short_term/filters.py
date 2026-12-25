"""📐 SEPA Short Term — filters: eligibility (`cap`, no switch) and visibility (`apply`, the switches) (spec sepa_short_term
v2.1 §2, §2.1, §3, WP-4).

TWO SEPARATE THINGS (spec §2, C1)
  Eligibility — `cap(row, deal, regime, spread=None)`. May the row be Ready or Buy-ready? It takes NO switch. It can
                only move a row DOWN (to Watch), never up. In sections 4 and 5 the row stays `pool` and carries the
                reason as a tag.
  Visibility  — `apply(section, capped_rows, switches, regime)`. Does the row show? It hides or folds, and counts what
                it hid. It never changes a state, so switching a filter off never makes a blocked name Buy-ready.

ALWAYS CAPPED AT WATCH, whatever the switches say (spec §2): a pending target of a cash, stock or mixed deal, a
contested or suspect one, a completed one; a deal NOT CHECKED [his answer 4, 2026-12-24: "unknown deal status belongs in
Needs a Deal Check, never top card" — such a row, when nothing else holds it, is a Watch row flagged
`needs_deal_check`; the page draws those apart in a visible "Needs a deal check" fold]; a tripwire hit (a separate tag: it never replaces the check);
over 3% OR over `EXT_MAX_R` above the pivot; spread over `SPREAD_MAX_R`; stop over 10% away; no stop below the pivot;
price under a falling 200-day; a market in correction. A possible split keeps a row from Buy-ready (spec §5.3).

`state_uncapped` = the state with ONLY the market cap lifted (every other cap still applies), kept for the forward
watch (§6). The screen never prints that word; it prints "only the market blocks this" when that is true.

Every number is `rules.param(...)`; nothing is typed here. R = pivot − stop. Stop distance = (entry − stop) ÷ entry,
entry = the pivot before a break, the last close after one. Exactly 10% passes.

No bid/ask is read by this build: with no dated quote, spread is "not checked" (not a pass, no cap) and the row prints
the widest spread to accept in dollars.
"""
from __future__ import annotations

import copy
import math
from typing import Dict, Iterable, List, Optional

from sepa import deal_status as DS
from sepa.short_term import deals as D
from sepa.short_term import rules as R

BUY_READY, READY, WATCH, FORMING, POOL = "buy_ready", "ready", "watch", "forming", "pool"
LISTED = (BUY_READY, READY, WATCH, FORMING, POOL)
NEEDS_DEAL_CHECK = "needs_deal_check"           # a flag on a Watch row (the page's fold), not a state
ELIGIBLE = (BUY_READY, READY)

REGIME_CORRECTION, REGIME_OK, REGIME_UNKNOWN = "correction", "not_correction", "unknown"
REGIME_STATES = (REGIME_CORRECTION, REGIME_OK, REGIME_UNKNOWN)
BANNER = {
    REGIME_CORRECTION: "Market in correction. Watch only. The live setup scans sit out.",
    REGIME_UNKNOWN: "market state unknown",
    REGIME_OK: None,
}
MARKET_TEXT = "market in correction"
MARKET_ONLY_TEXT = "only the market blocks this"
FALLING_TAG = "200-day still falling"
DIR_UNKNOWN_TAG = "200-day direction unknown"
NO_STOP_TEXT = "no stop below the pivot"
SPLIT_TEXT = "possible split"
SPREAD_NOT_CHECKED = "not checked"

# Cap codes. F1* = the deal record and its tripwire; F2 = chasing; F4 = falling 200-day; F6* = risk; REGIME = market.
C_DEAL, C_CONTESTED, C_SUSPECT, C_TRIP = "F1", "F1_contested", "F1_suspect", "F1_tripwire"
C_STOCK, C_MIXED, C_COMPLETED, C_UNCHECKED = "F1_stock", "F1_mixed", "F1_completed", "F1_not_checked"
C_EXT, C_FALL, C_STOP, C_NOSTOP, C_SPREAD = "F2", "F4", "F6_stop", "F6_no_stop", "F6_spread"
C_SPLIT, C_REGIME = "split", "REGIME"
_DEAL_CODE = {D.CONFIRMED_CASH: C_DEAL, D.CONTESTED: C_CONTESTED, D.SUSPECT: C_SUSPECT, D.STOCK: C_STOCK,
              D.MIXED: C_MIXED, D.COMPLETED: C_COMPLETED}
DEAL_CODES = tuple(_DEAL_CODE.values()) + (C_TRIP, C_UNCHECKED)
# The caps that a deal check would answer: a row held by these alone waits in "Needs a deal check".
_CHECK_CODES = (C_UNCHECKED, C_TRIP)

# Visibility switches. True = that filter's hide / fold is active. F1, F3, F5 hide by default; F2 and F4 rows are
# shown by default (moved to Watch either way) and their switch can only fold them away (spec §2 table).
SWITCHES = ("F1", "F2", "F3", "F4", "F5", "S5W_NEW_ONLY")
DEFAULT_SWITCHES: Dict[str, bool] = {"F1": True, "F2": False, "F3": True, "F4": False, "F5": True,
                                     "S5W_NEW_ONLY": True}


def _f(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _applies(rule_id: str, filter_id: str) -> bool:
    at = R.RULES[filter_id].get("applies_to")
    return at is None or rule_id in at


def regime_state(regime) -> str:
    """'correction' | 'not_correction' | 'unknown' from a string, a dict with `state`, or `is_bull_regime()`'s
    True / False / None."""
    if isinstance(regime, dict):
        regime = regime.get("state")
    if regime is True:
        return REGIME_OK
    if regime is False:
        return REGIME_CORRECTION
    return regime if regime in REGIME_STATES else REGIME_UNKNOWN


def _pct_text(x: float) -> str:
    return f"{x:.1f}%"


def _gt(x: float, lim: float) -> bool:
    """x over lim, with equality (to float noise) passing: exactly 10.0% passes."""
    return x > lim and not math.isclose(x, lim, rel_tol=1e-9, abs_tol=1e-12)


def risk_numbers(row: dict, spread: Optional[dict] = None) -> dict:
    """R, extension, stop distance, buy limits and the spread read for one row. Pure."""
    pivot, stop, last = _f(row.get("pivot")), _f(row.get("stop")), _f(row.get("last_close"))
    cross = (row.get("cross") or {}).get("state")
    r = (pivot - stop) if pivot is not None and stop is not None else None
    risk_ok = r is not None and r > 0 and pivot > 0
    after_break = row.get("state") == BUY_READY or cross == "crossed"
    entry = last if after_break and last is not None else pivot
    out = {"risk_r": r if risk_ok else None, "risk_ok": risk_ok, "entry": entry, "ext_pct": None, "ext_r": None,
           "stop_pct": None, "max_buy": None, "max_spread": None, "spread_r": None,
           "spread_status": SPREAD_NOT_CHECKED, "buy_above": pivot if row.get("state") == READY else None}
    if pivot is not None and pivot > 0 and last is not None:
        out["ext_pct"] = (last - pivot) / pivot * 100
    if risk_ok:
        if last is not None:
            out["ext_r"] = (last - pivot) / r
        if entry is not None and entry > 0:
            out["stop_pct"] = (entry - stop) / entry * 100
        out["max_buy"] = min(pivot * (1 + R.param("SST-F2", "buy_max_ext_pct") / 100),
                             pivot + R.param("SST-F2", "ext_max_r") * r)
        out["max_spread"] = R.param("SST-F6", "spread_max_r") * r
        if isinstance(spread, dict) and spread.get("as_of"):
            bid, ask = _f(spread.get("bid")), _f(spread.get("ask"))
            if bid is not None and ask is not None and ask >= bid:
                out["spread_r"] = (ask - bid) / r
                out["spread_status"] = "checked"
    return out


# ── eligibility ────────────────────────────────────────────────────────────────────────────────────────────────
def cap(row: dict, deal: Optional[dict], regime, spread: Optional[dict] = None) -> dict:
    """The row with every eligibility cap applied. No switch argument. Adds: state_detected, state_uncapped, caps
    [{code, text}], ext_pct, ext_r, stop_pct, spread_r, spread_status, max_buy, max_spread, buy_above, risk_r,
    market_only_block, deal_status, deal_check, needs_deal_check, regime. Never raises a state. Raises ValueError on a
    state the rule may not return (spec §1.2 legal states).

    `deal_check` = `deal["check"]` (`sepa.deal_status.deal_status`, as-of and price-free) when served, else the same
    classification of the file status. `needs_deal_check` = the detector said Ready or Buy-ready, the deal is NOT
    CHECKED, and nothing but the missing check (and the tripwire, its tag) holds the row: it waits in the fold."""
    r = copy.deepcopy(row)
    rid, st = r.get("rule"), r.get("state")
    if rid not in R.RULES or rid not in R.LEGAL_STATES:
        raise ValueError(f"unknown section rule {rid!r}")
    if st not in LISTED or not R.is_legal(rid, st):
        raise ValueError(f"{rid} may not list state {st!r}")
    reg = regime_state(regime)
    nums = risk_numbers(r, spread)
    r.update(nums)
    reasons: List[str] = list(r.get("reasons") or [])
    tags: List[str] = list(r.get("tags") or [])
    caps: List[dict] = []

    def add(code: str, text: str) -> None:
        caps.append({"code": code, "text": text})

    # F1 — the deal record [his answer 4, 2026-12-24]: a pending target (cash, stock or mixed), a suspect or a completed
    # deal caps the row; so does NO check at all ("Needs a deal check"). The tripwire is its own tag on top.
    dst = (deal or {}).get("status") or D.NOT_CHECKED
    chk = deal_check(deal, dst)
    if dst in _DEAL_CODE:
        txt = D.ROW_TEXT[dst]
        if dst == D.CONTESTED and (deal or {}).get("last_vs_terms_pct") is not None:
            txt += f" ({deal['last_vs_terms_pct']:+.1f}% vs terms)"
        add(_DEAL_CODE[dst], txt)
    elif dst == D.NOT_CHECKED:
        # A no-deal review that does not count for this row's pivot day names its day [2026-12-25, `deals.for_row`].
        rt = (deal or {}).get("row_text")
        add(C_UNCHECKED, rt if isinstance(rt, str) and rt.startswith(D.ROW_TEXT[D.NOT_CHECKED])
            else D.ROW_TEXT[D.NOT_CHECKED])
        if ((deal or {}).get("tripwire") or {}).get("fired"):
            add(C_TRIP, D.TRIPWIRE_TEXT)

    # F6 — risk at the entry (no switch).
    if _applies(rid, "SST-F6"):
        if not nums["risk_ok"]:
            if st != FORMING:
                add(C_NOSTOP, NO_STOP_TEXT)
        else:
            lim = R.param("SST-F6", "stop_max_pct")
            if nums["stop_pct"] is not None and _gt(nums["stop_pct"], lim):
                add(C_STOP, f"stop {_pct_text(nums['stop_pct'])} away, over {lim:g}%")
            if nums["spread_r"] is not None and _gt(nums["spread_r"], R.param("SST-F6", "spread_max_r")):
                add(C_SPREAD, f"spread {nums['spread_r']:.2f}R, over {R.param('SST-F6', 'spread_max_r'):g}R")

    # F2 — no chasing: over 3% or over EXT_MAX_R above the pivot.
    if _applies(rid, "SST-F2") and nums["ext_pct"] is not None and nums["ext_pct"] > 0:
        over_pct = _gt(nums["ext_pct"], R.param("SST-F2", "buy_max_ext_pct"))
        over_r = nums["ext_r"] is not None and _gt(nums["ext_r"], R.param("SST-F2", "ext_max_r"))
        if over_pct or over_r:
            rr = f", {nums['ext_r']:.1f}R" if nums["ext_r"] is not None else ""
            add(C_EXT, f"extended {_pct_text(nums['ext_pct'])}{rr}")

    # F4 — the 200-day. Under a falling one → Watch; above a falling one → a tag on every row.
    t200 = r.get("trend200") or {}
    falling, under = t200.get("falling"), t200.get("price_under")
    if falling is True and under is True and _applies(rid, "SST-F4"):
        add(C_FALL, "under a falling 200-day")
    elif falling is True and FALLING_TAG not in tags:
        tags.append(FALLING_TAG)
    elif falling is None and t200 and DIR_UNKNOWN_TAG not in tags:
        tags.append(DIR_UNKNOWN_TAG)

    # A possible split keeps a row from Buy-ready (spec §5.3).
    flags = set(r.get("flags") or []) | set(tags)
    if "possible_split" in flags or SPLIT_TEXT in flags:
        add(C_SPLIT, SPLIT_TEXT)

    # The state.
    blocking = [c for c in caps if c["code"] != C_SPLIT]
    needs_check = (dst == D.NOT_CHECKED and st in ELIGIBLE
                   and not [c for c in blocking if c["code"] not in _CHECK_CODES])
    if st in ELIGIBLE:
        uncapped = WATCH if blocking else st
        if uncapped == BUY_READY and any(c["code"] == C_SPLIT for c in caps):
            uncapped = WATCH
    else:
        uncapped = st
    market = reg == REGIME_CORRECTION and _applies(rid, "SST-REGIME")
    final = WATCH if (market and uncapped in ELIGIBLE) else uncapped
    market_only = market and uncapped in ELIGIBLE
    if market and st in (BUY_READY, READY, WATCH, FORMING):
        add(C_REGIME, MARKET_TEXT)

    texts = [c["text"] for c in caps]
    if final == POOL:
        for t in texts:
            if t not in tags:
                tags.append(t)
    else:
        for t in texts:
            if t not in reasons:
                reasons.append(t)
        if D.ROW_TEXT[D.NOT_CHECKED] in reasons and D.ROW_TEXT[D.NOT_CHECKED] in tags:
            tags.remove(D.ROW_TEXT[D.NOT_CHECKED])
        if market_only and MARKET_ONLY_TEXT not in reasons:
            reasons.append(MARKET_ONLY_TEXT)
    r.update(state=final, state_detected=st, state_uncapped=uncapped, caps=caps, reasons=reasons, tags=tags,
             market_only_block=market_only, deal_status=dst, deal_check=chk, needs_deal_check=needs_check, regime=reg)
    return r


def deal_check(deal: Optional[dict], dst: str) -> dict:
    """{status, kind, evidence, text} — `deal["check"]` when the caller served it (`deals.status` does), else the one
    classification (`deal_status.classify`) of the file status, with no evidence."""
    got = (deal or {}).get("check")
    if isinstance(got, dict) and got.get("status") in DS.STATUSES:
        return {k: got.get(k) for k in ("status", "kind", "evidence", "text", "known_from")}
    rec = (deal or {}).get("record") or {}
    st, kind = DS.classify(None if dst == D.NOT_CHECKED else dst, rec.get("role"), rec.get("type"))
    return {"status": st, "kind": kind, "evidence": None,
            "text": DS.KIND_TEXT[kind] if st == DS.PENDING_TARGET else DS.TEXT[st], "known_from": None}


# ── visibility ─────────────────────────────────────────────────────────────────────────────────────────────────
def _switches(switches: Optional[dict]) -> Dict[str, bool]:
    out = dict(DEFAULT_SWITCHES)
    for k, v in (switches or {}).items():
        if k in out and v is not None:
            out[k] = bool(v)
    return out


def _codes(row: dict) -> set:
    return {c["code"] for c in row.get("caps") or []}


def _usd_m(x: float) -> str:
    return f"${x / 1e6:,.0f}M"


def rank_key(section: str, row: dict) -> tuple:
    """RS high to low (unknown last), then — section 1 only — total range in weekly ATR, then distance to the pivot,
    then symbol. No combined score."""
    rs = _f(row.get("rs"))
    dist = _f(row.get("ext_pct"))
    k: list = [(rs is None, -(rs or 0))]
    if section == "1":
        atr = _f((row.get("facts") or {}).get("total_range_atr"))
        k.append((atr is None, atr or 0))
    k.append((dist is None, abs(dist) if dist is not None else 0))
    k.append(str(row.get("symbol") or ""))
    return tuple(k)


def apply(section: str, capped_rows: Iterable[dict], switches: Optional[dict], regime) -> dict:
    """{buy_ready, ready, watch, forming, pool, hidden_by, hidden_n, unknown, market_only_n, needs_deal_check_n,
    moved_to_watch, total, shown_n, switches, count_line}. Shown + distinct hidden = total. Never changes a row's
    state: a `needs_deal_check` row is a Watch row (listed under `watch`, flagged); `needs_deal_check_n` counts the
    shown ones."""
    sw = _switches(switches)
    reg = regime_state(regime)
    rs_min = R.param("SST-F3", "rs_min")
    floor = R.param("SST-F5", "min_dollar_vol")
    out: Dict[str, object] = {s: [] for s in LISTED}
    needs_n = 0
    hidden_by = {k: 0 for k in ("F1", "F1_contested", "F2", "F3", "F4", "F5", "in_8_8")}
    unknown = {"rs": 0, "liquidity": 0}
    moved = {k: 0 for k in ("F1", "F2", "F4", "F6", "REGIME")}
    total = hidden_n = market_only_n = 0
    for row in capped_rows:
        if row.get("state") not in LISTED:
            continue
        total += 1
        r = dict(row)
        r["tags"] = list(row.get("tags") or [])
        codes = _codes(r)
        why: List[str] = []
        dst = r.get("deal_status")
        if dst == D.CONFIRMED_CASH and sw["F1"]:
            why.append("F1")
        if dst == D.CONTESTED and sw["F1"]:
            why.append("F1_contested")
        if C_EXT in codes and sw["F2"]:
            why.append("F2")
        if C_FALL in codes and sw["F4"]:
            why.append("F4")
        rid = r.get("rule")
        if rid in R.RULES and _applies(rid, "SST-F3"):
            rs = _f(r.get("rs"))
            if rs is None:
                unknown["rs"] += 1
                if "RS unknown" not in r["tags"]:
                    r["tags"].append("RS unknown")
            elif rs < rs_min:
                if sw["F3"]:
                    why.append("F3")
                elif f"RS {rs:g}" not in r["tags"]:
                    r["tags"].append(f"RS {rs:g}")
        liq = r.get("liquidity") or {}
        if liq.get("known") is False or liq.get("liquid") is None:
            unknown["liquidity"] += 1
            if "liquidity unknown" not in r["tags"]:
                r["tags"].append("liquidity unknown")
        elif liq.get("liquid") is False:
            if sw["F5"]:
                why.append("F5")
            elif f"under {_usd_m(floor)} a day" not in r["tags"]:
                r["tags"].append(f"under {_usd_m(floor)} a day")
        if rid == "SST-S5W" and r.get("in_8_8") and sw["S5W_NEW_ONLY"]:
            why.append("in_8_8")
        if r.get("state_detected") in ELIGIBLE:
            for code, key in ((C_DEAL, "F1"), (C_CONTESTED, "F1"), (C_SUSPECT, "F1"), (C_STOCK, "F1"), (C_MIXED, "F1"),
                              (C_COMPLETED, "F1"), (C_TRIP, "F1"), (C_UNCHECKED, "F1"),
                              (C_EXT, "F2"), (C_FALL, "F4"), (C_STOP, "F6"), (C_NOSTOP, "F6"), (C_SPREAD, "F6")):
                if code in codes:
                    moved[key] += 1
                    break
            if r.get("market_only_block"):
                moved["REGIME"] += 1
        if why:
            hidden_n += 1
            for k in set(why):
                hidden_by[k] += 1
            continue
        if r.get("market_only_block"):
            market_only_n += 1
        if r.get(NEEDS_DEAL_CHECK):
            needs_n += 1
        out[r["state"]].append(r)
    for s in LISTED:
        out[s].sort(key=lambda x: rank_key(section, x))
    shown = sum(len(out[s]) for s in LISTED)
    out.update(hidden_by=hidden_by, hidden_n=hidden_n, unknown=unknown, market_only_n=market_only_n,
               needs_deal_check_n=needs_n,
               moved_to_watch=moved, total=total, shown_n=shown, switches=sw, regime=reg,
               count_line=count_line(shown, total, hidden_by, hidden_n, unknown))
    return out


def count_line(shown: int, total: int, hidden_by: dict, hidden_n: int, unknown: dict) -> str:
    """'Showing 41 of 268 · hidden: 3 cash deal · 96 RS under 70 · 130 under $20M · 9 unknown shown'. A name can
    fail two filters, so the distinct hidden total is printed too."""
    words = {"F1": "cash deal", "F1_contested": "cash deal above terms", "F2": "extended", "F3":
             f"RS under {R.param('SST-F3', 'rs_min'):g}", "F4": "under a falling 200-day",
             "F5": f"under {_usd_m(R.param('SST-F5', 'min_dollar_vol'))}", "in_8_8": "already 8/8"}
    parts = [f"Showing {shown} of {total}"]
    hid = [f"{n} {words[k]}" for k, n in hidden_by.items() if n]
    if hid:
        parts.append("hidden: " + " · ".join(hid) + (f" ({hidden_n} names)" if hidden_n != sum(hidden_by.values())
                                                     else ""))
    unk = sum(unknown.values())
    if unk:
        parts.append(f"{unk} unknown shown")
    return " · ".join(parts)


__all__ = ["cap", "apply", "deal_check", "NEEDS_DEAL_CHECK", "DEAL_CODES", "risk_numbers", "rank_key", "regime_state", "count_line", "DEFAULT_SWITCHES", "SWITCHES",
           "BANNER", "MARKET_ONLY_TEXT", "MARKET_TEXT", "FALLING_TAG", "REGIME_CORRECTION", "REGIME_OK",
           "REGIME_UNKNOWN", "LISTED", "ELIGIBLE"]
