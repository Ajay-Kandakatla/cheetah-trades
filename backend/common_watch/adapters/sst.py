"""Common Watch, Minervini = SEPA Short Term sections 1-3 (review build, 2026-12-26).

The tab's own memo (`sepa.short_term.build.cached_or_warm`) served by the tab's own `serve`, then cut to the few fields a
card shows. Read-only: cached daily bars, no fetch, no write. Rows are sorted into homes by cap CODES and cross fields,
never by reason words, and nothing is re-judged here.

THREE RULES
  `regime=` is ALWAYS passed. Left out, `serve` calls `is_bull_regime()`, which can fetch SPY / QQQ / VIX.
    `sepa.antonacci.market.house_market_state` answers only from a fresh memory, else "unknown" = no top pick.
  Every row is as of the last closed daily bar. Ready is "armed". A Buy-ready row broke out at that close; nothing here
    checks the live tape, so it is "observed", never confirmed.
  Market-blocked rows and rows that need a deal check have their own folds (his 12-24 answers). The first five blocked ones
    are also drawn, labelled blocked (his 12-26 ask; `folds.blocked`). None of them is ever armed or a pick.

The stamp also carries the last session and, ONLY while the held list is behind it, whether the tab's own memo time has
passed: the list then repairs itself once the new bars land. A current list is never rebuilt because this page is open:
`read` serves the held list itself while it is current, and asks the tab's memo (which may start a build) only when the
list is cold or behind.

A list that is behind the last session keeps no open row: nobody has checked its setups against the missing bars, so they
go to the Stale fold, as the BNF and Chart Patterns rows do. An open row says which close it is armed at."""
from datetime import datetime
import time
from types import SimpleNamespace
from typing import List, Optional
from urllib.parse import quote

from common_watch import constants as CC
from common_watch import frames as FR
from common_watch import schema as SC

SECTIONS = ("1", "2", "3")
FRAME_WORDS = {"D": (FR.FRAME_DAILY, FR.FRAME_DAILY_LABEL), "W": ("weekly", "Weekly"), "M": ("monthly", "Monthly")}
LABEL_ARMED = "armed at the {day} close"
LABEL_OBSERVED = "broke out at the {day} close, no live check here"
LABEL_WATCH, LABEL_DEAL = "Watch only", "Needs a deal check"
U_MARKET, U_RS, U_LIQ, U_SPLIT = "market state unknown", "RS unknown", "liquidity unknown", "split history not read"


def held_entry(now: datetime) -> Optional[dict]:
    """The list the SEPA Short Term tab holds for today's key, or None. Starts nothing."""
    from sepa.short_term import build as SB
    with SB._lock:
        return SB._memo.get(SB._key(now))


def last_session_iso(now: datetime) -> Optional[str]:
    from sepa.short_term import build as SB
    return FR.iso(SB.last_session(now))


def default_readers() -> SimpleNamespace:
    from sepa.antonacci import market as MK
    from sepa.short_term import build as SB
    return SimpleNamespace(cached=lambda now: SB.cached_or_warm(now=now), held=held_entry, key=SB._key, serve=SB.serve,
                           market=MK.house_market_state, deals_mtime=FR.deals_mtime, ttl=lambda: SB._ttls()[0],
                           clock=time.time)


def _behind(entry: dict, now: datetime) -> bool:
    want = last_session_iso(now)
    return entry.get("session") != want or entry.get("as_of") != want


def stamp(now: datetime, rd=None) -> tuple:
    rd = rd or default_readers()
    held = rd.held(now)
    built = (held or {}).get("built_ts")
    due = bool(held) and _behind(held, now) and rd.clock() - float(built or 0) >= rd.ttl()
    return (rd.key(now), built, rd.market()["state"], rd.deals_mtime(), last_session_iso(now), due)


# ── read: the served rows, cut small ─────────────────────────────────────────────────────────────────────────────
def read(now: datetime, rd=None) -> dict:
    from sepa.short_term import build as SB
    from sepa.short_term import filters as F
    rd = rd or default_readers()
    regime = rd.market()["state"]
    entry = rd.held(now)
    if entry is None or _behind(entry, now):                 # a current list is served as it is: asking may rebuild it
        got = rd.cached(now)
        if got.get("state") == SB.STATE_WARMING:
            raise SC.StillBuilding("still building")
        if got.get("state") != SB.STATE_READY or not got.get("entry"):
            raise SC.SourceUnreadable(str(got.get("reason") or "unknown"))
        entry = rd.held(now)
        if entry is None:                                    # only an older day's or scan's list is held
            raise SC.StillBuilding("still building")
    served = rd.serve(entry, regime=regime, now=now)
    regime = served["regime"]["state"]
    split_read = (served.get("splits_on_file") or {}).get("checked") is True
    rows = [_row(r, regime, split_read) for s in served["sections"] if s["section"] in SECTIONS
            for st in F.LISTED for r in s.get(st) or []]
    counts = entry.get("counts") or {}
    unread = counts.get("unreadable") or {}
    n_read = int(counts.get("read") or 0)
    return {"session": entry.get("session"), "as_of": entry.get("as_of"), "built_at": entry.get("built_at"),
            "regime": regime, "banner": served["regime"].get("banner"), "rows": rows, "n_read": n_read,
            "n_names": n_read + int(counts.get("no_bars") or 0) + sum(unread.values()),
            "n_stale": int(counts.get("stale") or 0), "n_errors": len(served.get("errors") or [])}


def _home(r: dict, codes: set) -> tuple:
    """(state, fold, label): the first line that fits (contract 3.5 = spec 1.10). Codes and fields only."""
    from sepa.short_term import cross as X
    from sepa.short_term import filters as F
    from sepa.short_term import rules as R
    cx = r.get("cross") or {}
    ago, day = FR.num(cx.get("sessions_ago")), FR.mmdd(r.get("close_date"))
    if r["state"] == F.READY:
        return "armed", None, LABEL_ARMED.format(day=day)
    if r["state"] == F.BUY_READY:
        return "observed", None, LABEL_OBSERVED.format(day=day)
    if r.get("market_only_block"):
        return "watching", "market_blocked", LABEL_WATCH
    if r.get(F.NEEDS_DEAL_CHECK):
        return "watching", "needs_deal_check", LABEL_DEAL
    if codes & (set(F.DEAL_CODES) - {F.C_UNCHECKED}):
        return "watching", "deal", "deal"
    if (cx.get("state") in (X.STOP_BROKEN, X.CROSSED_AND_LOST, X.TOUCHED) or cx.get("lost_since_on")
            or cx.get("holds_failed_breakout")):
        return "invalidated", "failed", "failed"
    if F.C_EXT in codes:
        return "missed", "extended", "extended"
    if codes & {F.C_STOP, F.C_NOSTOP, F.C_SPREAD}:
        return "watching", "wide_risk", "wide risk"
    if ago is not None and ago > R.param("SST-STATE", "recent_breakout_max_sessions"):
        return "missed", "stale", f"broke out {ago:g} sessions ago"
    return "watching", "forming", "watching"


def _deal(r: dict) -> dict:
    from catalysts.medical import reaction as RX
    from sepa import deal_status as DS
    from sepa.short_term import deals as D
    d, chk = r.get("deal") or {}, r.get("deal_check") or {}
    st = d.get("check") if d.get("check") in DS.STATUSES else DS.NOT_CHECKED
    seen = RX.as_et(chk.get("known_from")) if d.get("status") == D.NO_DEAL_FOUND and st == DS.CLEAR_REVIEWED else None
    return {"status": st, "text": d.get("row_text") or d.get("check_text") or DS.TEXT[st],
            "checked_on": FR.iso(seen.date()) if seen else None}


def _evidence(r: dict) -> List[dict]:
    """The list's own filters (SST-F3 to F6), read off the row. A value nobody could read is `ok: None`."""
    from sepa.short_term import rules as R
    rs, stop = FR.num(r.get("rs")), FR.num(r.get("stop_pct"))
    liq, falling = r.get("liquidity") or {}, (r.get("trend200") or {}).get("falling")
    vol = FR.num(liq.get("avg_dollar_vol"))
    rs_min, floor, wide = (R.param("SST-F3", "rs_min"), R.param("SST-F5", "min_dollar_vol"),
                           R.param("SST-F6", "stop_max_pct"))
    return [
        {"key": "rs", "label": f"RS {rs_min:g} or more", "ok": None if rs is None else rs >= rs_min,
         "value": None if rs is None else f"RS {rs:g}"},
        {"key": "liquidity", "label": f"${floor / 1e6:,.0f}M or more a day",
         "ok": liq["liquid"] if isinstance(liq.get("liquid"), bool) else None,
         "value": None if vol is None else f"${vol / 1e6:,.0f}M a day"},
        {"key": "ma200", "label": "200-day not falling", "ok": None if falling is None else not falling,
         "value": None if falling is None else ("falling" if falling else "not falling")},
        {"key": "stop", "label": f"stop within {wide:g}%", "ok": None if stop is None else stop <= wide,
         "value": None if stop is None else f"{stop:.1f}%"}]


def _row(r: dict, regime: str, split_read: bool) -> dict:
    from sepa.short_term import charts as SCH
    from sepa.short_term import filters as F
    from sepa.short_term import rules as R
    sym, rid = r["symbol"], r["rule"]
    codes = {c.get("code") for c in r.get("caps") or []}
    state, fold, label = _home(r, codes)
    pivot, stop, max_buy = FR.num(r.get("pivot")), FR.num(r.get("stop")), FR.num(r.get("max_buy"))
    set_on, deal = (r.get("facts") or {}).get("pivot_set_on"), _deal(r)
    if fold == "deal":
        label = deal["text"]
    split = F.C_SPLIT in codes
    if fold == "market_blocked":
        why = [F.MARKET_TEXT]
    elif fold == "needs_deal_check":
        why = [deal["text"]]
    else:
        why = [str(x) for x in r.get("reasons") or []]
    if split and F.SPLIT_TEXT not in why:
        why.append(F.SPLIT_TEXT)
    unknown = [w for w, bad in ((U_MARKET, regime == F.REGIME_UNKNOWN), (U_RS, FR.num(r.get("rs")) is None),
                                (U_LIQ, not isinstance((r.get("liquidity") or {}).get("liquid"), bool)),
                                (U_SPLIT, not split_read)) if bad]
    missing = [] if set_on else [FR.NO_STABLE_ID]
    if state == "armed" and pivot is not None:
        missing.insert(0, f"a break over {FR.px(pivot)}")
    ev = _evidence(r) if fold in (None, "market_blocked") else []       # the rows that can be drawn as a card
    known = [e for e in ev if e["ok"] is not None]
    fr, fr_label = FRAME_WORDS[SCH.frame_of(rid)]
    zone = None
    if pivot is not None and max_buy is not None:
        zone = {"lo": pivot, "hi": round(max_buy, 4), "rule": f"pivot to {R.param('SST-F2', 'buy_max_ext_pct'):g}% over, "
                                                    f"at most {R.param('SST-F2', 'ext_max_r'):g}R"}
    return SC.row(
        setup_key=f"{sym}|{rid}|{set_on or 'no pivot date'}", strategy=CC.MINERVINI, setup=rid,
        setup_words=R.RULES[rid]["title"], symbol=sym, playbook=CC.PLAYBOOK[CC.MINERVINI], hold="swing", state=state,
        state_label=label, native_state=r["state"], fold=fold, trigger=pivot, trigger_word="pivot", stop=stop,
        risk_pct=None if FR.num(r.get("stop_pct")) is None else round(FR.num(r["stop_pct"]), 1), zone=zone,
        exit_text=None if stop is None else f"Stop {FR.px(stop)}. No target rule on file.", evidence=ev,
        met=sum(e["ok"] for e in known) if known else None, checks=len(known) or None, missing=missing, why_not=why,
        unknown=unknown, block="market" if r.get("market_only_block") else "split" if split else None, deal=deal,
        as_of=FR.close_iso(r.get("close_date")),
        chart=SC.chart("sst", f"/sepa/short-term/chart/{quote(rid, safe='')}/{quote(sym, safe='')}", fr, fr_label,
                       rule=rid))


# ── judge ────────────────────────────────────────────────────────────────────────────────────────────────────────
def judge(raw: dict, now: datetime) -> dict:
    from sepa.short_term import filters as F
    want, as_of = last_session_iso(now), raw.get("as_of")
    fresh = want is not None and raw.get("session") == want and as_of == want
    rows = FR.fresh_rows(raw["rows"])
    text = f"bars through {FR.mmdd(as_of)}"
    if not fresh:
        text = f"stale: {text}, {FR.mmdd(want)} is missing" if as_of != want else f"stale: {text}, its session is not known"
        for r in rows:
            if r["fold"] is None:
                r["why_not"].insert(0, text)
                r.update(fold="stale", state="watching" if r["state"] == "armed" else "missed")
    n_read, of = raw["n_read"], raw["n_names"]
    names = f"{n_read:,} names read" if n_read == of else f"{n_read:,} of {of:,} names read"
    notes = [raw["banner"]] if raw.get("banner") else []
    if raw["n_stale"]:
        notes.append(f"{raw['n_stale']:,} names have no bar for the last session: not read for setups")
    if raw["n_errors"]:
        notes.append(f"{raw['n_errors']:,} rows could not be judged")
    empty = None
    if fresh and raw["regime"] == F.REGIME_CORRECTION and not any(r["fold"] is None for r in rows):
        empty = f"No qualified setup: {F.MARKET_TEXT}"
    return SC.judged(status="last_session" if fresh else "stale", status_text=text, trade_date=as_of,
                     read_at=raw.get("built_at"), coverage={"n": n_read, "of": of, "text": f"{names}, {len(rows):,} rows"},
                     rows=rows, slot_block="market_unknown" if raw["regime"] == F.REGIME_UNKNOWN else None,
                     empty_text=empty, notes=notes)
