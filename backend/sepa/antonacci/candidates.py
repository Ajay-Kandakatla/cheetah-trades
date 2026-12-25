"""Antonacci tab: who gets a card, who waits in a fold, and why (spec antonacci 2026-12-24 §3.1-§3.4, §4). PURE: the
build hands in what it read; nothing here reads a price, a database, the network or the clock, and nothing writes.

THE SEVEN GATES (spec §3.3). All must hold; unknown never passes; each alone can empty the board.
  1 industry     its industry ETF is `active` through a usable map row (`channel.industry_qualifies`: holdings
                 verified, no stand-in ETF, no member basket)
  2 momentum     12-1 above the Treasury bill AND above SPY over the SAME two dates (`momentum.read`). The industry
                 difference is shown; it gates only when the optional industry filter is switched on (off by default,
                 his answer: "show industry comparison and test as a separate filter")
  3 eligibility  the shared `sepa.eligibility.judge` says `eligible`, or `needs_deal_check` (nothing blocks, only the
                 deal review is missing: gate 7 then decides). `blocked` and `unknown` fail
  4 structure    a SEPA Short Term row in sections 1-3 whose state with every SST cap but the market applied
                 (`state_uncapped`) is `ready` or `buy_ready`. Pivot, stop, setup and caps are SST's own; with only
                 the missing deal check holding it, SST's own `filters.cap` is re-run on the detector row with the
                 check answered, and nothing else is changed
  5 house market known and not a correction (`market.house_market_state`)
  6 SPY vs bill  `risk_on` (`market.spy_vs_bill` until Dual Momentum v2 lands)
  7 deal check   a reviewed deal-file record that does not block (`deal_status` clear_reviewed / terminated; a
                 no-deal review dated against the row's pivot day by `deal_status.for_pivot`, the reading SEPA Short
                 Term serves, so with no pivot date or an older review it reads not_checked [2026-12-25]), or a
                 dated "no deal found" record in `deal_checks.json`, counted only from its `checked_at` and only when
                 dated on or after the day the row's pivot was set (`facts.pivot_set_on`). A row with no pivot date
                 cannot be dated against a check, so the check does not count for it (unknown never passes)

THE BOARD (spec §3.1). Cards: at most MAX_CARDS unique symbols, never padded; buy_ready before ready, then 12-1 high
to low, then symbol; a second setup of the same symbol is a badge. "n of N are {sector}" when two or more cards share
a sector, and a warning when every card is in one sector; there is no sector cap (his answer). Folds: "Blocked only by
the market" (gates 1-4 and 7 hold, 5 or 6 fails, naming which), "Needs a deal check" (gates 1-4 hold, 7 fails; never a
card), "Research universe" (every name, first failing gate and every reason).

NO VOLUME GATE (his answer, HC-7): volume is recorded in the drawer, never read by a gate. Stockbee fields are shown
raw; any 0-100 score is labelled house data, not Bonde's (HC-9). Precision entry is SEPA Short Term's structure and
Common Watch's shadow timing words (spec §4): no entry rule, level or stop is defined here, and the card's stop IS the
SST structural stop, never a tighter one.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from sepa import deal_status as DS
from sepa.antonacci import channel as C
from sepa.antonacci import market as MK
from sepa.antonacci import momentum as M

# ── his ask (2026-12-24): "Top Swing Candidates: maximum five unique stocks", "up to five leading industries" ─────
MAX_CARDS = 5
MAX_INDUSTRIES = 5
SST_SECTIONS = ("1", "2", "3")          # spec §3.3 gate 4: sections 1-3 only
SUBTITLE = "Pounce stock-selection adaptation, not Antonacci's ETF strategy"
HEADER = "Research. Unmeasured. No proven edge."

G_INDUSTRY, G_MOMENTUM, G_ELIGIBILITY, G_STRUCTURE = "industry", "momentum", "eligibility", "structure"
G_MARKET, G_SPY_BILL, G_DEAL = "house_market", "spy_vs_bill", "deal_check"
GATES = (G_INDUSTRY, G_MOMENTUM, G_ELIGIBILITY, G_STRUCTURE, G_MARKET, G_SPY_BILL, G_DEAL)   # spec numbering 1-7
NAME_GATES = (G_INDUSTRY, G_MOMENTUM, G_ELIGIBILITY, G_STRUCTURE, G_DEAL)
MARKET_GATES = (G_MARKET, G_SPY_BILL)

OUT_CARD, OUT_MARKET, OUT_DEAL, OUT_BLOCKED = "card", "blocked_by_market", "needs_deal_check", "blocked"
OUTCOMES = (OUT_CARD, OUT_MARKET, OUT_DEAL, OUT_BLOCKED)

FRAME_OF = {"SST-5W": "weekly", "SST-MO": "monthly"}       # every other SST section 1-3 rule reads daily bars
NOT_READ = "not read: its industry does not qualify"
SESSION_NOT_READ_TEXT = "market state not known: the last market session could not be read"
NO_SST_ROW = "no SEPA Short Term setup in sections 1-3"
NO_PIVOT_DATE = "pivot date unknown: a deal check cannot be dated against it"
DEAL_NOT_CHECKED = DS.TEXT[DS.NOT_CHECKED]                 # "deal not checked"
CHANNEL_NOT_THE_STOP = "channel lines on the stock: display only; the trade stop is SEPA Short Term's structural stop"
# An ETF whose channel is in trend but whose map row is not holdings-verified: shown by name, never a qualifying
# industry (his answer: "closest fund only after holdings verification, no synthetic industry substitution").
UNVERIFIED_IN_TREND = "in trend, holdings not verified"
UNVERIFIED_ROW_NOTE = "holdings not verified: not a qualifying industry; its stocks are not read"

# ── deal_checks.json ─────────────────────────────────────────────────────────────────────────────────────────────
DEAL_CHECKS_PATH = Path(__file__).with_name("deal_checks.json")
DEAL_CHECKS_SCHEMA = "antonacci-deal-checks-1"
RESULT_NO_DEAL = DS.NO_DEAL_FOUND
_REC_KEYS = {"symbol", "result", "checked_at", "source", "reviewer"}
_REC_OPTIONAL = {"note"}


def _aware(s: Any) -> datetime:
    t = datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError(f"checked_at {s!r} has no zone")
    return t.astimezone(timezone.utc)


def validate_deal_checks(doc: Mapping[str, Any]) -> List[dict]:
    """The records, each with `checked_at_utc`. Refuses (ValueError) a wrong schema, a record with a missing or
    unknown key, a result other than "no_deal_found", a time with no zone, an empty source or reviewer, and a
    duplicate (symbol, checked_at)."""
    if not isinstance(doc, Mapping) or doc.get("schema") != DEAL_CHECKS_SCHEMA:
        raise ValueError(f"deal checks: schema must be {DEAL_CHECKS_SCHEMA!r}")
    recs = doc.get("records")
    if not isinstance(recs, list):
        raise ValueError("deal checks: records must be a list")
    out: List[dict] = []
    seen = set()
    for i, r in enumerate(recs):
        if not isinstance(r, Mapping):
            raise ValueError(f"deal checks: record {i} is not an object")
        keys = set(r)
        if not _REC_KEYS <= keys:
            raise ValueError(f"deal checks: record {i} lacks {sorted(_REC_KEYS - keys)}")
        if keys - _REC_KEYS - _REC_OPTIONAL:
            raise ValueError(f"deal checks: record {i} has unknown keys {sorted(keys - _REC_KEYS - _REC_OPTIONAL)}")
        sym = str(r["symbol"] or "").strip().upper()
        if not sym:
            raise ValueError(f"deal checks: record {i} has no symbol")
        if r["result"] != RESULT_NO_DEAL:
            raise ValueError(f"deal checks: record {i} result must be {RESULT_NO_DEAL!r}")
        for k in ("source", "reviewer"):
            if not isinstance(r[k], str) or not r[k].strip():
                raise ValueError(f"deal checks: record {i} needs a {k}")
        t = _aware(r["checked_at"])
        if (sym, t) in seen:
            raise ValueError(f"deal checks: duplicate record for {sym} at {r['checked_at']}")
        seen.add((sym, t))
        out.append({**{k: r[k] for k in keys}, "symbol": sym, "checked_at_utc": t})
    return out


def load_deal_checks(path=None) -> List[dict]:
    return validate_deal_checks(json.loads(Path(path or DEAL_CHECKS_PATH).read_text()))


def _day(x: Any) -> Optional[date]:
    if x is None:
        return None
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    try:
        return date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def _iso_day(x: Any) -> Optional[str]:
    """The SST row's own pivot day as 'YYYY-MM-DD' (MCP's stable id reads it); None when it has none."""
    d = _day(x)
    return d.isoformat() if d else None


def deal_check_for(symbol: str, at: datetime, pivot_set_on: Any, records: Sequence[dict]) -> dict:
    """{ok, text, reason, record}: the latest record for `symbol` accepted at or before `at` whose ET day is on or
    after `pivot_set_on`. No record, a later record only, an unknown pivot day, or only older records = not ok."""
    t = DS.as_moment(at)
    sym = str(symbol or "").upper()
    mine = sorted((r for r in records if r["symbol"] == sym and r["checked_at_utc"] <= t),
                  key=lambda r: r["checked_at_utc"])
    if not mine:
        return {"ok": False, "text": DEAL_NOT_CHECKED, "reason": DEAL_NOT_CHECKED, "record": None}
    pv = _day(pivot_set_on)
    if pv is None:
        return {"ok": False, "text": DEAL_NOT_CHECKED, "reason": NO_PIVOT_DATE, "record": None}
    good = [r for r in mine if r["checked_at_utc"].astimezone(DS.ET).date() >= pv]
    if not good:
        last = mine[-1]["checked_at_utc"].astimezone(DS.ET).date()
        return {"ok": False, "text": DEAL_NOT_CHECKED,
                "reason": f"deal check of {last.isoformat()} is older than the pivot set on {pv.isoformat()}",
                "record": None}
    rec = good[-1]
    d = rec["checked_at_utc"].astimezone(DS.ET).date()
    return {"ok": True, "text": f"no deal found as of {d.strftime('%m-%d')}", "reason": None,
            "record": {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in rec.items()}}


# ── small readers ────────────────────────────────────────────────────────────────────────────────────────────────
def _f(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (float("inf"), float("-inf")) else None


def _pct(x: Optional[float]) -> str:
    return "n/a" if x is None else f"{x * 100:+.1f}%"


def _mmdd(s: Any) -> Optional[str]:
    d = _day(s)
    return None if d is None else d.strftime("%m-%d")


def _sst():
    from sepa.short_term import filters as F
    from sepa.short_term import rules as R
    return F, R


# ── gate 2 words ─────────────────────────────────────────────────────────────────────────────────────────────────
_MOM_TEXT = {
    M.R_BILL_NOT_LOADED: MK.BILL_NOT_LOADED_TEXT,
    M.R_PRICE_NOT_ABOVE_BILL: "12-1 at or below the bill (price return, dividends not counted)",
    M.R_BELOW_BILL: "12-1 not above the bill",
    M.R_SPY_MISSING: "SPY 12-1 not known",
    M.R_BELOW_SPY: "12-1 not above SPY",
    M.R_NO_MOMENTUM: "no 12-1 value",
}


def _momentum_gate(read: Optional[M.StockRead], industry_filter: bool) -> Tuple[bool, str, List[str]]:
    if read is None:
        return False, NOT_READ, [NOT_READ]
    why: List[str] = []
    if read.mom_12_1 is None:
        why.append(f"no 12-1 value: {read.price.reason or M.R_NO_MOMENTUM}")
    if read.absolute.state != M.PASS:
        why.append(_MOM_TEXT.get(read.absolute.reason, read.absolute.reason or "12-1 not above the bill"))
    if read.relative.state != M.PASS:
        why.append(_MOM_TEXT.get(read.relative.reason, read.relative.reason or "12-1 not above SPY"))
    if industry_filter:
        if read.industry_diff is None:
            why.append("industry comparison not known (industry filter on)")
        elif not read.industry_diff > 0:
            why.append("12-1 not above its industry ETF (industry filter on)")
    why = list(dict.fromkeys(why))
    return (not why), (why[0] if why else "12-1 above the bill and SPY"), why


def _eligibility_gate(elig: Optional[Mapping]) -> Tuple[bool, str, List[str]]:
    from sepa import eligibility as E
    if not elig:
        return False, NOT_READ, [NOT_READ]
    st = elig.get("status")
    if st in (E.ELIGIBLE, E.NEEDS_DEAL_CHECK):
        return True, "eligible" if st == E.ELIGIBLE else "eligible but for the deal review", []
    plain = {E.SPLITS_NOT_READ: ((elig.get("checks") or {}).get(E.SPLITS_NOT_READ) or {}).get("text")}
    why = [f"{st}: {plain.get(r) or r}" for r in (elig.get("reasons") or [])] or [str(st)]
    return False, why[0], why


# ── gate 4 + 7: the SST rows of one symbol ───────────────────────────────────────────────────────────────────────
def sst_rows_by_symbol(served: Optional[Mapping]) -> Dict[str, List[dict]]:
    """{SYM: [served row, ...]} from sections 1-3 of a SEPA Short Term reply (every listed state)."""
    F, _ = _sst()
    out: Dict[str, List[dict]] = {}
    for sec in (served or {}).get("sections") or []:
        if str(sec.get("section")) not in SST_SECTIONS:
            continue
        for st in F.LISTED:
            for row in sec.get(st) or []:
                r = dict(row)
                r["_section"] = str(sec.get("section"))
                out.setdefault(str(row.get("symbol") or "").upper(), []).append(r)
    return out


def recap_checked(row: Mapping, regime: str, check_text: str, known_from: Optional[str]) -> dict:
    """SEPA Short Term's own `filters.cap` re-run on the detector row with the deal question answered ("no deal found"
    from `deal_checks.json`). Pivot, stop, facts and every other cap are SST's; only the missing-check cap goes."""
    F, _ = _sst()
    from sepa.short_term import deals as D
    cap_texts = {c.get("text") for c in row.get("caps") or []}
    r = {k: v for k, v in row.items() if not k.startswith("_")}
    r["state"] = row.get("state_detected")
    r["reasons"] = [x for x in (row.get("reasons") or []) if x not in cap_texts and x != F.MARKET_ONLY_TEXT]
    deal = {"status": D.NO_DEAL_FOUND,
            "check": {"status": DS.CLEAR_REVIEWED, "kind": None, "evidence": None, "text": check_text,
                      "known_from": known_from}}
    out = F.cap(r, deal, regime)
    out["_section"] = row.get("_section")
    return out


def file_deal_for_row(file_check: Optional[Mapping], pivot_set_on: Any) -> Optional[dict]:
    """The reviewed deal file's answer for ONE setup row [2026-12-25]: `sepa.deal_status.for_pivot` on the judge's
    deal check, so a dated no-deal review counts only when dated on or after the day the row's pivot was set (no pivot
    date = it does not count, the row reads not_checked). The same reading SEPA Short Term serves (`deals.for_row`):
    one deal answer, one reading. None when the judge carried no deal check (an ETF, or no judge read)."""
    if not file_check or file_check.get("status") is None:
        return None
    return DS.for_pivot(dict(file_check), pivot_set_on)


def _row_read(row: dict, sym: str, file_check: Optional[Mapping], deal_checks: Sequence[dict], at: datetime,
              regime: str) -> dict:
    """{row (the one to show), struct (state with every cap but the market), deal {ok, text, source, reason, ...}}.
    `file_check` = the judge's deal check (`elig.checks.deal`), dated against this row's pivot (`file_deal_for_row`)
    before any branch reads it [2026-12-25]."""
    F, _ = _sst()
    pivot_day = ((row.get("facts") or {}).get("pivot_set_on"))
    fchk = file_deal_for_row(file_check, pivot_day)
    file_deal = fchk.get("status") if fchk is not None else None
    review = (fchk or {}).get("review") or {}
    dstat = file_deal if file_deal is not None else ((row.get("deal") or {}).get("check") or DS.NOT_CHECKED)
    if dstat in (DS.CLEAR_REVIEWED, DS.TERMINATED):
        deal = {"ok": True, "source": "reviewed deal file",
                "text": ((row.get("deal") or {}).get("check_text")) or DS.TEXT[DS.CLEAR_REVIEWED], "reason": None,
                "review": review or None}
    elif dstat in (DS.PENDING_TARGET, DS.COMPLETED):
        deal = {"ok": False, "source": "reviewed deal file",
                "text": ((row.get("deal") or {}).get("check_text")) or DS.TEXT[dstat], "reason": DS.TEXT[dstat]}
    else:
        dc = deal_check_for(sym, at, pivot_day, deal_checks)
        why = dc["reason"]
        if not dc["ok"] and review.get("counts") is False and dc["record"] is None and why == DEAL_NOT_CHECKED:
            why = review.get("text") or why          # the file's review, named with its day, did not count here
        deal = {"ok": dc["ok"], "source": "antonacci deal_checks.json" if dc["ok"] else None, "text": dc["text"],
                "reason": why, "record": dc["record"]}
    show = row
    struct = row.get("state_uncapped")
    if struct not in F.ELIGIBLE and row.get("needs_deal_check"):
        show = recap_checked(row, regime, deal["text"] if deal["ok"] else DEAL_NOT_CHECKED,
                             (deal.get("record") or {}).get("checked_at"))
        struct = show.get("state_uncapped")
    return {"row": show, "served_row": row, "struct": struct, "deal": deal,
            "ready": struct in F.ELIGIBLE, "pivot_set_on": pivot_day}


def _best(reads: List[dict]) -> Optional[dict]:
    F, _ = _sst()
    if not reads:
        return None
    return sorted(reads, key=lambda x: (not x["ready"], not x["deal"]["ok"], x["struct"] != F.BUY_READY,
                                        str(x["row"].get("_section")), str(x["row"].get("rule"))))[0]


def _hidden_on_sst(row: Mapping, regime: str) -> Optional[str]:
    """'hidden on SEPA Short Term: RS 64' when the default SST page (its default switches) would hide the row."""
    F, R = _sst()
    sec = str(row.get("_section") or "")
    if not sec:
        return None
    clean = {k: v for k, v in row.items() if not k.startswith("_")}
    res = F.apply(sec, [clean], None, regime)
    if not res["hidden_n"]:
        return None
    rs = _f(row.get("rs"))
    floor = R.param("SST-F5", "min_dollar_vol")
    words = {"F1": "cash deal", "F1_contested": "cash deal above terms", "F2": "extended",
             "F3": f"RS {rs:g}" if rs is not None else "RS under the floor", "F4": "under a falling 200-day",
             "F5": f"under ${floor / 1e6:,.0f}M a day", "in_8_8": "already 8/8"}
    hit = [words[k] for k, n in res["hidden_by"].items() if n and k in words]
    return "hidden on SEPA Short Term: " + ", ".join(hit) if hit else None


# ── the card ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _stockbee(scan: Mapping) -> dict:
    """The "Pradeep Bonde · Stockbee" panel fields, raw (HC-9). Scores are labelled house data."""
    fund = (scan or {}).get("fundamentals")
    if not isinstance(fund, Mapping) or not fund:
        return {"loaded": False, "reason": "fundamentals not in the latest scan row", "sales": None,
                "acceleration": None, "earnings_quality": None, "history": None, "house_scores": None}
    s = fund.get("sales") if isinstance(fund.get("sales"), Mapping) else {}
    eq = fund.get("earnings_quality") if isinstance(fund.get("earnings_quality"), Mapping) else {}
    comp = eq.get("components") if isinstance(eq.get("components"), Mapping) else {}
    return {
        "loaded": True, "reason": None, "source": "scan fundamentals (sepa.sales, sepa.earnings_quality)",
        "sales": {"tier": s.get("tier"), "growth_yoy_pct": s.get("growth_yoy_pct"),
                  "consecutive_growth_q": s.get("consecutive_growth_q"), "sales_led": s.get("sales_led")},
        "acceleration": {"accelerating": s.get("accelerating"), "growth_yoy_pct": s.get("growth_yoy_pct"),
                         "prior_yoy_pct": s.get("prior_yoy_pct"),
                         "eps_accelerating": comp.get("eps_accelerating")},
        "earnings_quality": {"tier": eq.get("tier"), "code_33": eq.get("code_33"),
                             "eps_growth_yoy_pct": comp.get("eps_growth_yoy_pct"),
                             "eps_prior_yoy_pct": comp.get("eps_prior_yoy_pct"),
                             "npm_expanding": comp.get("npm_expanding"), "red_flags": eq.get("red_flags"),
                             "q_eps_growth_pct": fund.get("q_eps_growth_pct")},
        "history": {"rev_q_series": fund.get("rev_q_series"), "eps_q_series": fund.get("eps_q_series"),
                    "q_end_series": fund.get("q_end_series")},
        "house_scores": {"label": "house data, not Bonde's", "sales_score": s.get("score"),
                         "earnings_quality_score": eq.get("score")},
    }


def _earnings(row: Mapping) -> dict:
    nxt = (((row.get("context") or {}).get("earnings") or {}).get("next")) or {}
    v = nxt.get("value") if isinstance(nxt, Mapping) else None
    if isinstance(v, Mapping) and v.get("date"):
        return {"date": v.get("date"), "text": f"earnings {_mmdd(v.get('date'))}", "reason": None}
    return {"date": None, "text": "earnings date unknown", "reason": (nxt or {}).get("reason")}


def _entry(row: Mapping) -> dict:
    """Spec §4: no entry rule here. Structure, pivot and stop are SST's; timing words are Common Watch E1's."""
    _, R = _sst()
    rid = row.get("rule")
    return {"structure": f"SEPA Short Term {R.RULES[rid]['title'] if rid in R.RULES else rid}",
            "pivot": row.get("pivot"), "stop": row.get("stop"),
            "stop_source": "SEPA Short Term structural stop; never tightened",
            "max_buy": row.get("max_buy"),
            "timing": "Common Watch E1, shadow only: the first closed 5-minute body over the pivot in regular hours",
            "timing_status": "not wired: Common Watch stage 1 has not landed",
            "volume_at_trigger": "recorded, not a gate",
            "size": "no budget set", "result": "no forward record: no result claimed"}


def _card(nm: Mapping, rr: dict, view: Mapping) -> dict:
    _, R = _sst()
    row = rr["row"]
    rd: M.StockRead = nm["read"]
    rid = row.get("rule")
    pivot, stop, last = _f(row.get("pivot")), _f(row.get("stop")), _f(row.get("last_close"))
    risk_pct = (pivot - stop) / pivot * 100 if pivot and stop is not None and pivot > 0 else None
    dist_pct = (last - pivot) / pivot * 100 if pivot and last is not None and pivot > 0 else None
    iq = nm["industry_q"]
    ind = (view.get("industry_by_etf") or {}).get(iq.get("etf")) or {}
    since = (ind.get("state") or {}).get("entry_date")
    oob = (ind.get("state") or {}).get("entry_on_or_before")
    spy12 = (view.get("spy") or {}).get("mom_12_1")
    etf12 = nm.get("etf_mom_12_1")
    tags = list(dict.fromkeys(list((nm.get("elig") or {}).get("tags") or []) + list(row.get("tags") or [])))
    splits_text = "splits not read" if "splits not read" in tags else None
    title = R.RULES[rid]["title"] if rid in R.RULES else rid
    st_word = "Buy-ready" if rr["struct"] == "buy_ready" else "Ready"
    since_txt = (("on or before " if oob else "") + _mmdd(since)) if since else "date unknown"
    face = [
        f"{nm['symbol']} · {nm.get('industry') or 'industry unknown'} · {st_word}",
        f"{title} ({FRAME_OF.get(rid, 'daily')})",
        f"pivot {pivot} · stop {stop} · risk {risk_pct:.1f}% at pivot · {dist_pct:+.1f}% to pivot"
        if risk_pct is not None and dist_pct is not None else f"pivot {pivot} · stop {stop}",
        f"12-1 {_pct(rd.mom_12_1)} vs SPY {_pct(spy12)} · {iq.get('etf')} in trend since {since_txt}",
        " · ".join(x for x in (_earnings(row)["text"], rr["deal"]["text"], splits_text) if x),
        f"Why: {iq.get('etf')} in trend, 12-1 above the bill and SPY, SST {title} {st_word}",
    ]
    return {
        "symbol": nm["symbol"], "industry": nm.get("industry"), "sector": nm.get("sector"), "etf": iq.get("etf"),
        "state": rr["struct"], "state_label": st_word, "section": row.get("_section"), "rule": rid,
        "rule_title": title, "sub": row.get("sub"), "frame": FRAME_OF.get(rid, "daily"),
        "pivot": row.get("pivot"), "stop": row.get("stop"), "pivot_set_on": _iso_day(rr.get("pivot_set_on")),
        "last_close": row.get("last_close"), "risk_pct_at_pivot": risk_pct, "dist_to_pivot_pct": dist_pct, "sst_stop_pct": row.get("stop_pct"),
        "mom_12_1": rd.mom_12_1, "spy_12_1": spy12, "industry_12_1": etf12, "industry_diff": rd.industry_diff,
        "industry_basis": rd.industry_basis, "etf_in_trend_since": since, "etf_in_trend_on_or_before": oob,
        "earnings": _earnings(row), "deal": rr["deal"], "splits_text": splits_text,
        "also": [x for x in (row.get("also_in") or []) if x != rid],
        "hidden_on_sst": nm.get("_hidden_on_sst"),
        "face": face, "why": face[-1],
        "drawer": {
            "vs_bill": {"state": rd.absolute.state, "basis": rd.absolute.basis, "stock": rd.absolute.stock,
                        "bill": rd.absolute.other},
            "vs_spy": {"state": rd.relative.state, "basis": rd.relative.basis, "stock": rd.relative.stock,
                       "spy": rd.relative.other},
            "vs_industry": {"diff": rd.industry_diff, "basis": rd.industry_basis, "etf_12_1": etf12,
                            "gate": "shown only unless the industry filter is on"},
            "context_returns": dict(rd.context), "rs": row.get("rs"),
            "stockbee": _stockbee(nm.get("scan") or {}),
            "volume": {"scan": (nm.get("scan") or {}).get("volume"), "gate": "recorded, not a gate"},
            "liquidity": row.get("liquidity"), "sst_caps": row.get("caps"), "sst_reasons": row.get("reasons"),
            "tags": tags, "eligibility": {"status": (nm.get("elig") or {}).get("status"),
                                          "reasons": (nm.get("elig") or {}).get("reasons")},
        },
        "entry": _entry(row),
    }


# ── the board ────────────────────────────────────────────────────────────────────────────────────────────────────
def _ind_order(r: Mapping):
    return (r.get("vs_spy") is None, -(r.get("vs_spy") or 0.0), str(r.get("etf")))


def _industry_rows(view: Mapping) -> Tuple[List[dict], int]:
    rows = [r for r in view.get("industries") or [] if r.get("qualified")]
    rows.sort(key=_ind_order)
    return rows[:MAX_INDUSTRIES], len(rows)


def is_unverified_in_trend(r: Mapping) -> bool:
    """Its channel state qualifies, yet the industry does not. `channel.industry_qualifies` leaves exactly one way for
    that: no label of the ETF is holdings-verified (a verified label on an active ETF qualifies; a label with no ETF
    has no row here)."""
    st = (r.get("state") or {}).get("state")
    return not r.get("qualified") and st in C.QUALIFYING_STATES


def _unverified_rows(view: Mapping) -> Tuple[List[dict], int]:
    """ETFs in trend whose holdings are not verified: named (same order and cap as the leading rows), never
    qualifying. Display only; nothing here passes a gate."""
    rows = [dict(r, note=UNVERIFIED_ROW_NOTE) for r in view.get("industries") or [] if is_unverified_in_trend(r)]
    rows.sort(key=_ind_order)
    return rows[:MAX_INDUSTRIES], len(rows)


def _concentration(cards: List[dict]) -> dict:
    by: Dict[str, int] = {}
    for c in cards:
        by[c.get("sector") or "sector unknown"] = by.get(c.get("sector") or "sector unknown", 0) + 1
    lines = [f"{n} of {len(cards)} are {s}" for s, n in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])) if n >= 2]
    one = len(cards) >= 2 and len(by) == 1
    return {"by_sector": by, "lines": lines, "all_one_sector": one,
            "warning": (f"all {len(cards)} are {next(iter(by))}: five cards could be one bet" if one else None),
            "cap": "none (his answer: no sector cap)"}


def assemble(view: Mapping, served: Optional[Mapping], *, sst_state: str, sst_reason: Optional[str],
             market: Mapping, spy_bill: Mapping, deal_checks: Sequence[dict], at: datetime,
             industry_filter: bool = False) -> dict:
    """The board. `view` = the build's reads (industries, names with their momentum and eligibility reads, the bill,
    SPY); `served` = SEPA Short Term's reply (all switches off, regime = the house market state)."""
    F, _ = _sst()
    reg = F.regime_state(market.get("state"))
    m_ok, sb_ok = MK.market_ok(market), MK.spy_bill_ok(spy_bill)
    sst_by = sst_rows_by_symbol(served) if sst_state == "ready" else {}
    rows_out: List[dict] = []
    for sym in sorted(view.get("names") or {}):
        nm = dict(view["names"][sym])
        g: Dict[str, dict] = {}
        iq = nm.get("industry_q") or {}
        g[G_INDUSTRY] = {"pass": bool(iq.get("qualified")),
                         "reason": None if iq.get("qualified") else (iq.get("reason") or "industry does not qualify")}
        ok, txt, why = _momentum_gate(nm.get("read"), industry_filter)
        g[G_MOMENTUM] = {"pass": ok, "reason": None if ok else txt, "all": why}
        ok, txt, why = _eligibility_gate(nm.get("elig"))
        g[G_ELIGIBILITY] = {"pass": ok, "reason": None if ok else txt, "all": why}
        file_check = ((nm.get("elig") or {}).get("checks") or {}).get("deal") or None
        reads = [_row_read(r, sym, file_check, deal_checks, at, reg) for r in sst_by.get(sym, [])]
        best = _best(reads)
        if best is None:
            g[G_STRUCTURE] = {"pass": False, "reason": NO_SST_ROW if sst_state == "ready" else
                              f"SEPA Short Term list {sst_state}"}
            # No SST row = no setup to date a review against; gate 4 already fails, so this name is never a card or
            # a fold row. The file's per-symbol answer is shown as it is (each gate alone empties the board).
            file_deal = (file_check or {}).get("status")
            if file_deal in (DS.CLEAR_REVIEWED, DS.TERMINATED):
                g[G_DEAL] = {"pass": True, "reason": None}
            elif file_deal in (DS.PENDING_TARGET, DS.COMPLETED):
                g[G_DEAL] = {"pass": False, "reason": DS.TEXT[file_deal]}
            else:
                g[G_DEAL] = {"pass": False, "reason": DEAL_NOT_CHECKED if file_deal == DS.NOT_CHECKED else NOT_READ}
        else:
            br = best["row"]
            g[G_STRUCTURE] = {"pass": best["ready"], "reason": None if best["ready"] else
                              f"SST {br.get('rule')} {best['struct']}: " + "; ".join(
                                  (br.get("reasons") or [])[:3])}
            g[G_DEAL] = {"pass": bool(best["deal"]["ok"]), "reason": None if best["deal"]["ok"] else
                         (best["deal"].get("reason") or best["deal"]["text"])}
            nm["_hidden_on_sst"] = _hidden_on_sst(best["served_row"], reg)
        g[G_MARKET] = {"pass": m_ok, "reason": None if m_ok else (market.get("reason") or MK.NOT_READ)}
        g[G_SPY_BILL] = {"pass": sb_ok, "reason": None if sb_ok else (spy_bill.get("reason") or spy_bill.get("text"))}
        names_ok = all(g[k]["pass"] for k in NAME_GATES)
        pre_deal = all(g[k]["pass"] for k in (G_INDUSTRY, G_MOMENTUM, G_ELIGIBILITY, G_STRUCTURE))
        if names_ok and m_ok and sb_ok:
            out = OUT_CARD
        elif names_ok:
            out = OUT_MARKET
        elif pre_deal and not g[G_DEAL]["pass"]:
            out = OUT_DEAL
        else:
            out = OUT_BLOCKED
        first = next((k for k in GATES if not g[k]["pass"]), None)
        rows_out.append({"nm": nm, "best": best, "gates": g, "outcome": out, "first_fail": first})

    # cards: unique (one entry per symbol already), ordered, never padded
    def okey(x):
        st = x["best"]["struct"] if x["best"] else None
        mom = x["nm"]["read"].mom_12_1 if x["nm"].get("read") is not None else None
        return (st != F.BUY_READY, -(mom if mom is not None else float("-inf")), x["nm"]["symbol"])

    qual = sorted([x for x in rows_out if x["outcome"] == OUT_CARD], key=okey)
    cards = [_card(x["nm"], x["best"], view) for x in qual[:MAX_CARDS]]
    if len({c["symbol"] for c in cards}) != len(cards):
        raise AssertionError("a ticker may hold one card only")
    market_fold = [_fold_row(x, view) for x in sorted([x for x in rows_out if x["outcome"] == OUT_MARKET], key=okey)]
    deal_fold = [_fold_row(x, view) for x in sorted([x for x in rows_out if x["outcome"] == OUT_DEAL], key=okey)]
    funnel = _funnel(rows_out, view)
    shown_ind, ind_n = _industry_rows(view)
    unv_ind, unv_n = _unverified_rows(view)
    reason = None if cards else empty_reason(view, sst_state=sst_state, sst_reason=sst_reason, market=market,
                                             spy_bill=spy_bill, funnel=funnel, industry_filter=industry_filter,
                                             industries_qualifying=ind_n, unverified_in_trend=unv_n)
    order = {o: i for i, o in enumerate(OUTCOMES)}
    universe = [_universe_row(x) for x in sorted(rows_out, key=lambda x: (order[x["outcome"]],) + okey(x))]
    return {"cards": cards, "qualified_n": len(qual), "not_shown_over_max": max(0, len(qual) - MAX_CARDS),
            "concentration": _concentration(cards),
            "industries": shown_ind, "industries_qualifying_n": ind_n,
            "industries_unverified_in_trend": unv_ind, "industries_unverified_in_trend_n": unv_n,
            "folds": {"blocked_by_market": market_fold, "needs_deal_check": deal_fold},
            "universe": {"rows": universe, "n": len(universe), "no_etf_industries": view.get("no_etf") or [],
                         "no_label_n": view.get("no_label_n", 0),
                         "industries_all": [_industry_public(r) for r in view.get("industries") or []]},
            "funnel": funnel, "empty_reason": reason, "industry_filter": bool(industry_filter),
            "gates": list(GATES)}


def _fold_row(x: dict, view: Mapping) -> dict:
    nm, best = x["nm"], x["best"]
    row = best["row"] if best else {}
    blocked_by = [x["gates"][k]["reason"] for k in MARKET_GATES if not x["gates"][k]["pass"]]
    rd = nm.get("read")
    return {"symbol": nm["symbol"], "industry": nm.get("industry"), "sector": nm.get("sector"),
            "etf": (nm.get("industry_q") or {}).get("etf"), "state_if_clear": best["struct"] if best else None,
            "rule": row.get("rule"), "pivot": row.get("pivot"), "stop": row.get("stop"),
            "pivot_set_on": _iso_day(best.get("pivot_set_on")) if best else None,
            "mom_12_1": rd.mom_12_1 if rd is not None else None,
            "deal": best["deal"] if best else None, "blocked_by": blocked_by,
            "line": " · ".join(str(v) for v in (nm["symbol"], row.get("rule"), f"pivot {row.get('pivot')}",
                                                 f"stop {row.get('stop')}",
                                                 (best["deal"]["text"] if best else None)) if v)}


def _universe_row(x: dict) -> dict:
    nm, best = x["nm"], x["best"]
    rd = nm.get("read")
    el = nm.get("elig") or {}
    return {"symbol": nm["symbol"], "industry": nm.get("industry"), "sector": nm.get("sector"),
            "etf": (nm.get("industry_q") or {}).get("etf"), "outcome": x["outcome"], "first_fail": x["first_fail"],
            "reason": x["gates"][x["first_fail"]]["reason"] if x["first_fail"] else None,
            "gates": {k: {"pass": v["pass"], "reason": v["reason"]} for k, v in x["gates"].items()},
            "mom_12_1": rd.mom_12_1 if rd is not None else None,
            "vs_bill": rd.absolute.state if rd is not None else None,
            "vs_spy": rd.relative.state if rd is not None else None,
            "industry_diff": rd.industry_diff if rd is not None else None,
            "eligibility": {"status": el.get("status"), "reasons": el.get("reasons"), "tags": el.get("tags")},
            "sst": None if best is None else {"rule": best["row"].get("rule"), "state": best["struct"],
                                              "served_state": best["served_row"].get("state")}}


def _industry_public(r: Mapping) -> dict:
    st = r.get("state") or {}
    return {**{k: r.get(k) for k in ("labels", "etf", "qualified", "reason", "holdings", "vs_spy", "ret_12m",
                                     "dollar_vol", "members_n")},
            "state": st.get("state"), "state_reason": st.get("reason"), "entry_date": st.get("entry_date")}


def _funnel(rows: List[dict], view: Mapping) -> dict:
    seq = (G_INDUSTRY, G_MOMENTUM, G_ELIGIBILITY, G_STRUCTURE, G_DEAL)
    out = {"names": len(rows)}
    alive = rows
    for k in seq:
        alive = [x for x in alive if x["gates"][k]["pass"]]
        out[k] = len(alive)
    out["cards_before_cap"] = len([x for x in rows if x["outcome"] == OUT_CARD])
    out["needs_deal_check"] = len([x for x in rows if x["outcome"] == OUT_DEAL])
    out["blocked_by_market"] = len([x for x in rows if x["outcome"] == OUT_MARKET])
    out["names_not_read"] = len([x for x in rows if x["nm"].get("read") is None])
    return out


def empty_reason(view: Mapping, *, sst_state: str, sst_reason: Optional[str], market: Mapping, spy_bill: Mapping,
                 funnel: Mapping, industry_filter: bool, industries_qualifying: int,
                 unverified_in_trend: int = 0) -> dict:
    """"No qualified setup." and ONE reason with counts (spec §3.3 "Never forced"). Market-wide reasons first."""
    F, _ = _sst()

    def r(code, text):
        return {"headline": "No qualified setup.", "code": code, "text": text, "counts": dict(funnel)}

    if sst_state == "warming":
        return r("still_building", "still building")
    if sst_state != "ready":
        return r("sst_failed", "SST list failed" + (f": {sst_reason}" if sst_reason else ""))
    if "session" in view and view["session"] is None:
        return r("session_not_read", SESSION_NOT_READ_TEXT)
    bill = view.get("bill") or {}
    if not bill.get("loaded"):
        return r("bill_not_loaded", MK.BILL_NOT_LOADED_TEXT)
    if spy_bill.get("state") == MK.DEFENSIVE:
        return r("spy_below_bill", "SPY below the bill")
    if spy_bill.get("state") != MK.RISK_ON:
        return r("spy_bill_unknown", "SPY vs bill not known")
    if market.get("state") == F.REGIME_CORRECTION:
        n = funnel.get(G_DEAL, 0)
        return r("market_correction", f"house market in correction: {n} would be Ready without it")
    if market.get("state") != F.REGIME_OK:
        return r("market_unknown", market.get("reason") or MK.NOT_READ)
    if not industries_qualifying:
        if unverified_in_trend:
            return r("in_trend_holdings_unverified", f"{unverified_in_trend} {UNVERIFIED_IN_TREND}")
        return r("no_industry", "no industry in trend")
    if not funnel.get(G_MOMENTUM):
        return r("no_momentum", "industry in trend, no stock above the bill and SPY"
                 + (" and its industry ETF (industry filter on)" if industry_filter else ""))
    if not funnel.get(G_ELIGIBILITY):
        return r("none_eligible", "momentum yes, none eligible")
    if not funnel.get(G_STRUCTURE):
        return r("no_structure", "momentum yes, no structure")
    n = funnel.get("needs_deal_check", 0)
    return r("needs_deal_check", f"{n} need a deal check")


__all__ = ["assemble", "empty_reason", "deal_check_for", "load_deal_checks", "validate_deal_checks",
           "sst_rows_by_symbol", "recap_checked", "MAX_CARDS", "MAX_INDUSTRIES", "GATES", "SST_SECTIONS",
           "OUTCOMES", "OUT_CARD", "OUT_MARKET", "OUT_DEAL", "OUT_BLOCKED", "DEAL_CHECKS_PATH", "SUBTITLE", "HEADER",
           "CHANNEL_NOT_THE_STOP", "FRAME_OF", "UNVERIFIED_IN_TREND", "UNVERIFIED_ROW_NOTE", "is_unverified_in_trend"]
