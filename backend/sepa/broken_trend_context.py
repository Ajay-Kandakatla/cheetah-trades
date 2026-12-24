"""📐 Broken Trend Recovery — the reader half: universe, read-only context fields, the section build.

Spec: broken_trend/spec.md (BT v2) §2.6–2.7 and WP-2's reader half, as amended by sepa_short_term_spec.md v2.1 §1.7
and §7 (2026-12-24). The API, the memo and the background thread are WP-4's (`sepa/short_term/{build,api}.py`); the
section on screen is WP-5's. This module only reads.

RESEARCH ONLY. A RECLAIM IS NOT A SETUP. Every listed row is `pool`.

  universe(scan)       the scan's full input list: its rows plus its skipped names (BT §2.7, C10). ETFs are left out
                       and counted (`is_etf` on a row; the static ETF lists for a name with no row). A name with no
                       scan row is kept and tagged "type unknown". The scan dict is never mutated.
  gather(symbols)      read-only store reads for earnings (next date within 30 days, last report) and dilution
                       (`board_metrics.snapshot`). Each reader is injectable; a failed read gives a reason, never 0.
  fields(sym, g, as_of)  {sector_rs, earnings, catalyst, dilution}: `{value, reason, as_of}`; null = unknown, never
                       "none", never "no dilution". Sector RS reads `engine_not_landed` until EQ / RC land: never a
                       fallback to QQQ.
  section(metas, scan) one row per universe name through `broken_trend.read`; counts by section and by skip reason
                       ADD UP to scanned. An empty price read for a non-empty universe raises — never "0 names".

Never imported or called here: `load_prices`, `trade_plan`, `setups.cheat`, `stage_transitions` (tested). No write,
no fetch, no push.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Callable, Dict, Iterable, List, Optional

from sepa import broken_trend as BT
from sepa.short_term import rules

# reason words (RC's fixed words where they fit)
R_ENGINE_NOT_LANDED = "engine_not_landed"
R_SECTOR_UNMAPPED = "sector_unmapped"
R_NO_EARNINGS = "none_on_file_within_30_days"
R_NO_LAST_REPORT = "none_on_file"
R_NOT_COVERED = "not_covered"
R_STORE_UNAVAILABLE = "store_unavailable"

T_IN_BLACKOUT = "earnings inside the blackout window"


class BrokenTrendUnavailable(RuntimeError):
    """The section cannot be built (no scan, or an empty price read). The caller shows an error, never an empty
    list."""


# ── universe ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _static_etfs() -> set:
    from chart_maps import fallen_tab
    return set(fallen_tab._static_etfs())


def universe(scan: Optional[dict], *, etf_list: Optional[Iterable[str]] = None) -> dict:
    """{symbols, rows, skipped, etf} from the latest scan. `rows` = {SYM: scan row} (read, never copied into or
    mutated); `skipped` = {SYM: the scan's skip reason}; `etf` = the names left out as ETFs. `symbols` keeps the
    scan's order: rows first, then skipped names; ETFs are NOT in it."""
    if not isinstance(scan, dict):
        raise BrokenTrendUnavailable("no latest scan to read the universe from")
    rows: Dict[str, dict] = {}
    for r in scan.get("all_results") or []:
        s = str((r or {}).get("symbol") or "").strip().upper()
        if s and s not in rows:
            rows[s] = r
    skipped: Dict[str, str] = {}
    for f in scan.get("permanent_failures") or []:
        s = str((f or {}).get("symbol") or "").strip().upper()
        if s and s not in rows and s not in skipped:
            skipped[s] = str(f.get("error") or "skipped by the scan")
    static = {str(x).upper() for x in (etf_list if etf_list is not None else _static_etfs())}
    etf = [s for s, r in rows.items() if r.get("is_etf") is True] + [s for s in skipped if s in static]
    etf_set = set(etf)
    symbols = [s for s in list(rows) + list(skipped) if s not in etf_set]
    return {"symbols": symbols, "rows": rows, "skipped": skipped, "etf": etf}


def scan_as_of(scan: Optional[dict]) -> Optional[str]:
    """The scan's write time (UTC ISO), the time beside every copied RS rank."""
    try:
        ts = float((scan or {}).get("generated_at"))
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts > 0 else None


# ── read-only context ──────────────────────────────────────────────────────────────────────────────────────────────
def _default_next() -> Callable[[], dict]:
    def rd():
        from sepa import earnings_watch
        res = earnings_watch.bulk_map()
        if not res or not res.get("ok"):
            raise RuntimeError("earnings store unavailable")
        return res.get("map") or {}
    return rd


def _default_last() -> Callable[[List[str]], dict]:
    def rd(syms):
        from sepa import earnings_watch
        return earnings_watch.last_report_map(syms)
    return rd


def _default_dilution() -> Callable[[List[str]], dict]:
    def rd(syms):
        from sepa import board_metrics
        return board_metrics.snapshot(syms)
    return rd


def gather(symbols: Iterable[str], *, next_reader: Optional[Callable] = None,
           last_reader: Optional[Callable] = None, dilution_reader: Optional[Callable] = None) -> dict:
    """{next, last, dilution, errors} — one read each, cache-only. A reader that raises leaves its map None and
    records `store_unavailable`: the fields then say so, never 0, never "none"."""
    syms = [str(s).upper() for s in symbols or [] if s]
    out: dict = {"next": None, "last": None, "dilution": None, "errors": {}}
    for key, rd, arg in (("next", next_reader or _default_next(), False),
                         ("last", last_reader or _default_last(), True),
                         ("dilution", dilution_reader or _default_dilution(), True)):
        try:
            out[key] = dict((rd(syms) if arg else rd()) or {})
        except Exception as exc:                                    # noqa: BLE001 — a failed read is a reason
            out[key] = None
            out["errors"][key] = f"{R_STORE_UNAVAILABLE}: {type(exc).__name__}"
    return out


def _fld(value, reason=None, as_of=None) -> dict:
    return BT._fld(value, reason, as_of)


def fields(sym: str, g: Optional[dict], as_of: Optional[str]) -> dict:
    """The context groups of one row (BT §2.6): sector RS, earnings, catalyst, dilution."""
    g = g or {}
    s = str(sym or "").upper()
    nxt, last, dil = g.get("next"), g.get("last"), g.get("dilution")
    block = rules.param("SST-STATE", "earnings_block_days")

    if nxt is None:
        e_next = _fld(None, R_STORE_UNAVAILABLE, as_of)
        e_in = _fld(None, R_STORE_UNAVAILABLE, as_of)
    else:
        n = nxt.get(s)
        if n and n.get("date"):
            e_next = _fld({"date": n.get("date"), "days_to": n.get("days_to"), "when": n.get("when")}, None, as_of)
            dt = n.get("days_to")
            e_in = _fld(bool(dt is not None and dt <= block), None, as_of)
        else:
            e_next = _fld(None, R_NO_EARNINGS, as_of)
            e_in = _fld(None, R_NO_EARNINGS, as_of)
    if last is None:
        e_last = _fld(None, R_STORE_UNAVAILABLE, as_of)
    else:
        lr = last.get(s)
        e_last = _fld({"date": lr.get("date"), "when": lr.get("when")} if lr and lr.get("date") else None,
                      R_NO_LAST_REPORT, as_of)
    if dil is None:
        d = _fld(None, R_STORE_UNAVAILABLE, as_of)
    else:
        m = (dil.get(s) or {}).get("shares_yoy") if isinstance(dil.get(s), dict) else None
        pct = (m or {}).get("pct") if isinstance(m, dict) else None
        d = _fld(pct, ((m or {}).get("reason") if isinstance(m, dict) else None) or R_NOT_COVERED, as_of)
        if pct is not None:
            d["period"] = (m or {}).get("period")
    return {
        "sector_rs": {"5": _fld(None, R_ENGINE_NOT_LANDED, as_of), "20": _fld(None, R_ENGINE_NOT_LANDED, as_of)},
        "earnings": {"next": e_next, "last_report": e_last, "in_blackout": e_in, "blackout_days": block,
                     },
        "catalyst": _fld(None, R_NOT_COVERED, as_of),
        "dilution": {"shares_yoy_pct": d, "source": "board_metrics shares year on year"},
    }


# ── the section ────────────────────────────────────────────────────────────────────────────────────────────────────
def _sort_key(r: dict) -> tuple:
    """Most recent reclaim first, then symbol. No quality ranking: nothing here is measured."""
    d = ((r.get("anchor") or {}).get("date")) or ""
    return (BT.SECTION_ORDER.index(r["section"]), _neg_date(d), r["symbol"])


def _neg_date(d: str) -> int:
    try:
        return -date.fromisoformat(d).toordinal()
    except ValueError:
        return 0


def section(metas: Dict[str, dict], scan: Optional[dict], *, session: Optional[date] = None,
            W: Optional[int] = None, L: Optional[int] = None, gathered: Optional[dict] = None,
            closed_fn: Optional[Callable] = None, etf_list: Optional[Iterable[str]] = None) -> dict:
    """The Broken Trend section over the whole universe.

    `metas` = `sepa.short_term.bars.load(universe)` ({SYM: {frame, cached_at}}); a missing name counts as `no_bars`.
    `session` = the last completed session (a later-dated last bar is impossible; an older one is `stale`).
    `gathered` = `gather(...)` (injected so a test or WP-4 controls every store read).

    → {rule, rules_sha, as_of_session, scan_as_of, W, L, scanned, listed, counts, rows, header, not_a_setup}.
    Every name lands in exactly one count; `sum(counts.values()) == scanned` (and the ETFs are counted apart)."""
    from sepa.short_term import bars as SB
    U = universe(scan, etf_list=etf_list)
    syms = U["symbols"]
    if syms and not metas:
        raise BrokenTrendUnavailable("the price read came back empty for a non-empty universe")
    closed_fn = closed_fn or SB.closed
    P = BT.params()
    W = P["w_open"] if W is None else int(W)
    L = P["l_open"] if L is None else int(L)
    s_at = scan_as_of(scan)
    counts: Dict[str, int] = {k: 0 for k in BT.SECTION_ORDER + BT.SKIPS}
    rows: List[dict] = []
    for s in syms:
        meta = metas.get(s)
        cl = closed_fn(meta) if meta else None
        ctx = {"symbol": s, "scan_row": U["rows"].get(s), "scan_as_of": s_at, "session": session, "W": W, "L": L}
        r = BT.read(cl, ctx)
        if r["state"] == "pool":
            r["facts"].update(fields(s, gathered, r.get("as_of")))
            rows.append(r)
            counts[r["section"]] += 1
        else:
            counts[r["skip"]] += 1
    rows.sort(key=_sort_key)
    scanned = len(syms)
    listed = len(rows)
    assert sum(counts.values()) == scanned, "counts must add up to scanned"
    skipped = {k: v for k, v in counts.items() if k not in BT.SECTION_ORDER and v}
    header = {"as_of_session": session.isoformat() if session else None, "scanned": scanned, "listed": listed,
              "etf_left_out": len(U["etf"]), "skipped_by_reason": skipped}
    return {"rule": rules.ref(BT.RULE_ID), "rules_sha": rules.sha(), "as_of_session": header["as_of_session"],
            "scan_as_of": s_at, "W": W, "L": L, "scanned": scanned, "listed": listed, "counts": counts,
            "etf": len(U["etf"]), "rows": rows, "header": header, "not_a_setup": BT.NOT_A_SETUP,
            "ours_35": BT.OURS_35, "title": BT.SECTION_TITLE,
            "gather_errors": dict((gathered or {}).get("errors") or {})}


__all__ = ["universe", "scan_as_of", "gather", "fields", "section", "BrokenTrendUnavailable"]
