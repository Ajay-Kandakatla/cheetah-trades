"""🔌 `get_ticker_context(symbol, section="summary", cursor="")` — what is stored about one name, on a board or not
(spec mcp-ctx 2026-12-24 §2.4).

`summary`: sepa, daily, weekly, indicators, zones, earnings, dilution, short_interest, news, filings, also_on.
`daily_bars` / `weekly_bars`: the stored series, newest page first, ascending inside a page; the cursor pages by
value (the oldest served date + the doc's `cached_at`); a re-stamped doc → `cursor_expired`. A partial bar is
flagged on its own row (`bars_ro` rule 6); weekly bars are built from the CLOSED daily frame only.

Sources, all read as stored: `scan_runs` + `candidate_snapshots` (never `scanner.load_latest`, a volume file),
`price_cache` through `prices.cached_frame_meta` (`bars_ro`), `zone_store`, `earnings_calendar` (+ the pure
`growth.earnings_fresh.read_one`), `board_metrics`, `si_share_basis`, `short_interest_latest` (never the
`short_interest.client` short-volume readers: their cache handle is refused), `insider_cache` read as
`rdb["insider_cache"]`, `med_catalyst_events` + `news_overnight_labels`. There is NO store of all headlines per
ticker: the news section always says so. A missing record is "not covered by this store", never "none". A pure
reader: no envelope, no lock, no log.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
TOOL = "get_ticker_context"
SECTIONS = ("summary", "daily_bars", "weekly_bars")
ALSO_ON_SESSIONS = 5                    # spec §2.4: "the events' strategies in the last 5 sessions"
EVENTS_LIMIT = 100                      # = the list_signal_events limit ceiling (spec §2.2)
SEPA_KEYS = ("score", "rating", "rs_rank", "stage", "stage_label", "trend", "vcp", "entry_setup", "volume", "adr_pct",
             "last_close", "day_change_pct", "fundamentals")
INSIDER_KEYS = ("form", "filed", "owner", "relationship", "title", "is_insider", "is_entity_holder", "is_buy",
                "is_sell", "txn", "shares", "value")

NOT_COVERED = "not covered by this store"
NOT_ANALYZED = "not analyzed in the latest scan ({n:,} of {u:,} names were not)"
NO_SCAN = "no SEPA scan run stored"
NEWS_NOTE = "covers medical catalysts and the overnight watch only; absence is not no news"
NO_ZONES = "no zone record stored for this name"
CURSOR_ON_SUMMARY = "cursor is only for section daily_bars or weekly_bars"
EXPIRED_TEXT = "the price history was re-stamped since the first page; start again without a cursor"
EVENTS_UNAVAILABLE = "the event reader is unavailable"
ALSO_ON_MORE = "more events than one page in the window; the strategies come from the first page"
TRIM_NOTE = "cut to fit the reply cap: {what}"
DILUTION_NOTE = "a missing dilution record means not covered, never no dilution"


def _result(status: str, *, data=None, coverage=None, freshness=None, source=None, notes=None, null_reasons=None,
            error=None) -> dict:
    return {"status": status, "data": data, "coverage": coverage, "freshness": freshness, "source": source,
            "notes": list(notes or []), "null_reasons": dict(null_reasons or {}), "error": error}


def _bad(code: str, message: str):
    from mcp_rs import tools as T
    return T.BadArgument(code, message)


def _utc(v) -> Optional[datetime]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(float(v), tz=timezone.utc) if v > 0 else None
    if isinstance(v, datetime):
        return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)
    if isinstance(v, str) and v.strip():
        try:
            d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    return None


def _iso(v) -> Optional[str]:
    d = _utc(v)
    return d.isoformat() if d else None


def _now(now) -> datetime:
    d = _utc(now) if not isinstance(now, (int, float)) else None
    return d if d is not None else datetime.now(timezone.utc)


def _drop_series(o):
    """A copy without any `*_series` key (the stored quarter series; the summary serves the reads, not the inputs)."""
    if isinstance(o, dict):
        return {k: _drop_series(v) for k, v in o.items() if not (isinstance(k, str) and k.endswith("_series"))}
    if isinstance(o, list):
        return [_drop_series(v) for v in o]
    return o


# ── summary sections ──────────────────────────────────────────────────────────────────────────────────────────────
def _sepa(rdb, sym: str, nr: dict) -> dict:
    runs = rdb["scan_runs"].find({}, {"generated_at": 1, "generated_at_iso": 1, "date_et": 1, "universe_size": 1,
                                      "analyzed": 1}, sort=[("generated_at", -1)], limit=1)
    run = runs[0] if runs else None
    if run is None:
        nr["sepa.row"] = NO_SCAN
        return {"status": "no_data", "reason": NO_SCAN, "row": None}
    scan = {"scan_run_id": str(run.get("_id")), "generated_at": _iso(run.get("generated_at")),
            "date_et": run.get("date_et"), "universe_size": run.get("universe_size"), "analyzed": run.get("analyzed")}
    row = rdb["candidate_snapshots"].find_one({"symbol": sym, "scan_run_id": run.get("_id")})
    if isinstance(row, dict):
        return {"status": "ok", "scan": scan, "row": _drop_series({k: row.get(k) for k in SEPA_KEYS})}
    u, a = run.get("universe_size"), run.get("analyzed")
    reason = (NOT_ANALYZED.format(n=int(u) - int(a), u=int(u)) if isinstance(u, int) and isinstance(a, int)
              and not isinstance(u, bool) and not isinstance(a, bool) else "not analyzed in the latest scan")
    older = rdb["candidate_snapshots"].find({"symbol": sym}, sort=[("generated_at", -1)], limit=1)
    older = older[0] if older else None
    old = None
    if isinstance(older, dict):
        old = {"generated_at": _iso(older.get("generated_at")), "date_et": older.get("date_et"),
               "note": "an OLDER scan's row, dated — not the latest scan",
               "row": _drop_series({k: older.get(k) for k in SEPA_KEYS})}
    else:
        nr["sepa.older_snapshot"] = "no older scan row stored for this name"
    nr["sepa.row"] = reason
    return {"status": "no_data", "reason": reason, "scan": scan, "row": None, "older_snapshot": old}


def _daily(sp: dict, nr: dict) -> dict:
    from mcp_rs import bars_ro as BR
    if not sp.get("ok"):
        return {"status": "no_data", "reason": sp.get("status_reason")}
    last = BR.last_closed_bar(sp)
    if last is None:
        nr["daily.last_closed_bar"] = sp.get("reason") or BR.NO_HISTORY_REASON
    if sp.get("partial") is None:
        nr["daily.partial_bar"] = "the last stored bar passed the closed-bar rule"
    return {"status": "ok", "last_closed_bar": last, "partial_bar": sp.get("partial"),
            "bars_n": int(len(sp["closed"])), "cached_at": BR.iso_epoch(sp.get("cached_at"))}


def _indicators(sp: dict, nr: dict) -> dict:
    from mcp_rs import bars_ro as BR
    from sepa.adr import adr_pct
    if not sp.get("ok"):
        return {"status": "no_data", "reason": sp.get("status_reason")}
    out = {"status": "ok"}
    out.update(BR.ema_block(sp["closed"], nr, "indicators"))
    out["liquidity"] = BR.liquidity(sp["closed"], nr, "indicators.liquidity")
    out["adr20_pct"] = adr_pct(sp["closed"]) if len(sp["closed"]) else None
    if out["adr20_pct"] is None:
        nr["indicators.adr20_pct"] = "fewer closed bars than the ADR window, or a zero low"
    return out


def _zones(rdb, sym: str, now: datetime, nr: dict) -> dict:
    from supply_demand import zone_store as ZS
    zday, zdocs = ZS.load_latest([sym], coll=rdb[ZS.COLL], today=now.astimezone(ET).date())
    z = zdocs.get(sym) if isinstance(zdocs, dict) else None
    if not isinstance(z, dict):
        return {"status": "no_data", "reason": NO_ZONES}
    return {"status": "ok", "date": zday.isoformat() if zday else z.get("date"), "bands": list(z.get("bands") or []),
            "atr14": z.get("atr14"), "prev_close": z.get("prev_close"), "high_252": z.get("high_252"),
            "computed_at": z.get("computed_at")}


def _earnings(rdb, sym: str, now: datetime, nr: dict) -> dict:
    from growth.earnings_fresh import read_one
    cal = rdb["earnings_calendar"].find_one({"_id": sym})
    if not isinstance(cal, dict):
        return {"status": "no_data", "reason": NOT_COVERED}
    return {"status": "ok", "next_date": cal.get("next_date"), "when": cal.get("when"),
            "eps_estimate": cal.get("eps_estimate"), "last_report": cal.get("last_report"),
            "fetched_at": _iso(cal.get("fetched_at")),
            "fresh": read_one(cal, now.astimezone(ET).date().isoformat())}


def _dilution(bm: Optional[dict], basis: Optional[dict], nr: dict) -> dict:
    if not isinstance(bm, dict) and not isinstance(basis, dict):
        return {"status": "no_data", "reason": NOT_COVERED, "note": DILUTION_NOTE}
    out = {"status": "ok", "note": DILUTION_NOTE}
    if isinstance(bm, dict):
        out["shares_yoy"] = bm.get("shares_yoy")
        out["shares_yoy_fetched_at"] = _iso(bm.get("fetched_at"))
        out["shares_outstanding"] = bm.get("shares_outstanding")
        out["float_shares"] = bm.get("float_shares")
    else:
        out["shares_yoy"] = None
        nr["dilution.shares_yoy"] = NOT_COVERED + " (board_metrics)"
    if isinstance(basis, dict):
        sp = basis.get("splits") if isinstance(basis.get("splits"), dict) else {}
        sec = basis.get("sec") if isinstance(basis.get("sec"), dict) else {}
        out["splits"] = {"since": sp.get("since"), "rows": list(sp.get("rows") or []), "status": sp.get("status"),
                         "read_at": sp.get("read_at")} if sp else None
        if not sp:
            nr["dilution.splits"] = NOT_COVERED + " (si_share_basis.splits)"
        out["share_counts"] = {"filed": list(sec.get("covers") or []), "seen": basis.get("seen"),
                               "checked_at": basis.get("checked_at")}
        out["filings_on_file_n"] = len(sec.get("filings") or [])
        out["filings_note"] = "the filings on file are listed under filings (si_share_basis.sec.filings)"
    else:
        out.update(splits=None, share_counts=None, filings_on_file_n=None)
        for f in ("splits", "share_counts", "filings_on_file_n"):
            nr[f"dilution.{f}"] = NOT_COVERED + " (si_share_basis)"
    return out


def _short_interest(rdb, sym: str) -> dict:
    d = rdb["short_interest_latest"].find_one({"_id": sym})
    if not isinstance(d, dict):
        return {"status": "no_data", "reason": NOT_COVERED}
    out = {k: v for k, v in d.items() if k not in ("_id", "v")}
    if "fetched_at" in out:
        out["fetched_at"] = _iso(out["fetched_at"])
    return dict(status="ok", **out)


def _news(rdb, sym: str) -> dict:
    rows = []
    for d in rdb["med_catalyst_events"].find({"ticker": sym}, {"headline": 1, "published_at": 1, "event_type": 1,
                                                                "label": 1, "session_date": 1, "impact": 1}):
        rows.append({"source": "med_catalyst_events", "published_at": _iso(d.get("published_at")),
                     "kind": d.get("event_type"), "label": d.get("label"), "title": d.get("headline"),
                     "session": d.get("session_date"), "impact": d.get("impact")})
    for d in rdb["news_overnight_labels"].find({"ticker": sym}, {"title": 1, "published_iso": 1, "publisher": 1,
                                                                  "label": 1, "session": 1}):
        rows.append({"source": "news_overnight_labels", "published_at": _iso(d.get("published_iso")),
                     "kind": "overnight_watch", "label": d.get("label"), "title": d.get("title"),
                     "session": d.get("session"), "publisher": d.get("publisher")})
    rows.sort(key=lambda r: r.get("published_at") or "", reverse=True)
    return {"status": "ok" if rows else "no_data", "rows": rows, "note": NEWS_NOTE,
            **({} if rows else {"reason": "no stored row in the two covered stores — absence is not no news"})}


def _filings(rdb, sym: str, basis: Optional[dict], nr: dict) -> dict:
    ins = rdb["insider_cache"].find_one({"_id": sym})
    out = {"status": "ok"}
    if isinstance(ins, dict):
        rf = ins.get("recent_filings") if isinstance(ins.get("recent_filings"), dict) else {}
        out["insider"] = {k: [{f: r.get(f) for f in INSIDER_KEYS} for r in (rf.get(k) or []) if isinstance(r, dict)]
                          for k in ("form4", "13d", "13g")}
        out["insider_computed_at"] = _iso(ins.get("computed_at"))
    else:
        out["insider"] = None
        nr["filings.insider"] = NOT_COVERED + " (insider_cache)"
    sec = (basis or {}).get("sec") if isinstance((basis or {}).get("sec"), dict) else None
    if sec is not None:
        fts = sec.get("fts") if isinstance(sec.get("fts"), dict) else {}
        out["sec"] = {"filings": list(sec.get("filings") or []), "since": sec.get("since"),
                      "issuance": list(fts.get("issuance") or []), "read_at": sec.get("read_at")}
    else:
        out["sec"] = None
        nr["filings.sec"] = NOT_COVERED + " (si_share_basis.sec)"
    if out["insider"] is None and out["sec"] is None:
        return {"status": "no_data", "reason": NOT_COVERED, "insider": None, "sec": None}
    return out


def _since_sessions(now: datetime, n: int) -> str:
    from catalysts.medical.reaction import is_market_day, prev_market_day
    d = now.astimezone(ET).date()
    if not is_market_day(d):
        d = prev_market_day(d)
    for _ in range(max(0, n - 1)):
        d = prev_market_day(d)
    return d.isoformat()


def _also_on(rdb, sym: str, now: datetime, notes: list, nr: dict) -> dict:
    since = _since_sessions(now, ALSO_ON_SESSIONS)
    try:
        from mcp_rs import events as EV
        res = EV.read(rdb, now, {"since": since, "strategy": "all", "symbol": sym, "limit": EVENTS_LIMIT})
    except Exception:                                               # noqa: BLE001 — a section, never the whole call
        nr["also_on.strategies"] = EVENTS_UNAVAILABLE
        return {"status": "no_data", "reason": EVENTS_UNAVAILABLE, "since": since, "strategies": None}
    data = res.get("data") if isinstance(res, dict) and isinstance(res.get("data"), dict) else {}
    evs = data.get("events") if isinstance(data.get("events"), list) else []
    strategies = []
    for e in evs:
        s = e.get("strategy") if isinstance(e, dict) else None
        if isinstance(s, str) and s not in strategies:
            strategies.append(s)
    if (data.get("page") or {}).get("has_more"):
        notes.append(ALSO_ON_MORE)
    return {"status": "ok" if strategies else "no_data", "since": since, "sessions": ALSO_ON_SESSIONS,
            "strategies": strategies, "events_n": len(evs)}


def _fit_summary(data: dict, notes: list) -> dict:
    """envelope.DATA_CAP_BYTES: cut the longest stored lists (oldest rows first), saying how many."""
    from mcp_rs import envelope as E

    def size():
        return E.size_of(E.scrub(data))

    targets = []
    news = data.get("news") or {}
    if isinstance(news.get("rows"), list):
        targets.append(("news rows", news, "rows"))
    fil = data.get("filings") or {}
    if isinstance(fil.get("insider"), dict):
        for k in ("form4", "13d", "13g"):
            targets.append((f"insider {k} rows", fil["insider"], k))
    if isinstance(fil.get("sec"), dict):
        targets.append(("sec filings", fil["sec"], "filings"))
    zones = data.get("zones") or {}
    if isinstance(zones.get("bands"), list):
        targets.append(("zone bands", zones, "bands"))
    cut: dict = {}
    while size() > E.DATA_CAP_BYTES:
        live = [(w, o, k) for w, o, k in targets if o.get(k)]
        if not live:
            break
        w, o, k = max(live, key=lambda t: len(t[1][t[2]]))
        o[k] = o[k][:-1]
        cut[w] = cut.get(w, 0) + 1
    for w, n in cut.items():
        notes.append(TRIM_NOTE.format(what=f"{n} {w} (oldest)"))
    return data


def _summary(rdb, sym: str, now: datetime) -> dict:
    from mcp_rs import bars_ro as BR
    from mcp_rs import envelope as E
    nr: dict = {}
    notes = [NEWS_NOTE]
    sp = BR.load_split(sym)
    bm = rdb["board_metrics"].find_one({"_id": sym})
    basis = rdb["si_share_basis"].find_one({"_id": sym})
    basis = basis if isinstance(basis, dict) else None
    weekly = {"status": "no_data", "reason": sp.get("status_reason")} if not sp.get("ok") else \
        dict(status="ok", **BR.weekly_block(sp["closed"], now.astimezone(ET).date(), nr, "weekly"))
    data = {"symbol": sym, "sepa": _sepa(rdb, sym, nr), "daily": _daily(sp, nr), "weekly": weekly,
            "indicators": _indicators(sp, nr), "zones": _zones(rdb, sym, now, nr),
            "earnings": _earnings(rdb, sym, now, nr), "dilution": _dilution(bm, basis, nr),
            "short_interest": _short_interest(rdb, sym), "news": _news(rdb, sym),
            "filings": _filings(rdb, sym, basis, nr), "also_on": _also_on(rdb, sym, now, notes, nr)}
    data = _fit_summary(data, notes)
    any_ok = any(isinstance(v, dict) and v.get("status") == "ok" for v in data.values())
    if not any_ok:
        notes.insert(0, E.NO_DATA_NOTE)
    freshness = {"price_cached_at": BR.iso_epoch(sp.get("cached_at")) if sp.get("cached_at") else None,
                 "closed_basis": sp.get("closed_basis"), "response_at": now.isoformat()}
    if freshness["price_cached_at"] is None:
        nr["freshness.price_cached_at"] = sp.get("status_reason") or BR.NO_HISTORY_REASON
    if freshness["closed_basis"] is None:
        nr["freshness.closed_basis"] = sp.get("status_reason") or sp.get("reason") or BR.NO_HISTORY_REASON
    return _result("ok" if any_ok else "no_data", data=data, freshness=freshness, notes=notes, null_reasons=nr,
                   source={"collections": ["scan_runs", "candidate_snapshots", "price_cache", "zone_store",
                                           "earnings_calendar", "board_metrics", "si_share_basis",
                                           "short_interest_latest", "med_catalyst_events", "news_overnight_labels",
                                           "insider_cache"], "section": "summary"})


# ── bar sections (paged by value) ─────────────────────────────────────────────────────────────────────────────────
def _bars(sym: str, section: str, now: datetime, cursor: str) -> dict:
    from mcp_rs import bars_ro as BR
    from mcp_rs import envelope as E
    from mcp_rs import paging as PG
    filters = {"symbol": sym, "section": section}
    body = PG.decode(TOOL, filters, cursor) if cursor else None
    source = {"collection": "price_cache", "symbol": sym, "section": section}
    sp = BR.load_split(sym)
    if not sp.get("ok"):
        return _result("no_data", data=None, source=source, notes=[E.NO_DATA_NOTE],
                       null_reasons={"data": sp.get("status_reason")})
    cached_at = sp.get("cached_at")
    if body is not None and body.get("cached_at") != cached_at:
        raise PG.CursorError("cursor_expired", EXPIRED_TEXT)
    closed = sp["closed"]
    if section == "daily_bars":
        rows = [BR.bar_row(ts, r) for ts, r in closed.iterrows()]
        if sp.get("partial"):
            rows.append(dict(sp["partial"]))
        key = "date"
    else:
        rows = BR.weekly_rows(closed, now.astimezone(ET).date())
        key = "week_end"
    total = len(rows)
    desc = list(reversed(rows))
    if body is not None:
        before = body.get("before")
        desc = [r for r in desc if isinstance(r.get(key), str) and isinstance(before, str) and r[key] < before]
    head = {"symbol": sym, "section": section, "cached_at": BR.iso_epoch(cached_at),
            "closed_basis": sp.get("closed_basis"), "last_bar_partial": sp.get("partial") is not None}

    def make(rs: list) -> dict:
        return E.scrub(dict(head, bars=list(reversed(rs)),
                            page=PG.page_block(len(rs), len(rs), total, True, "x" * 400)))

    n = PG.fit(desc, make, len(desc)) if desc else 0
    page_rows = desc[:n]
    has_more = n < len(desc)
    nxt = PG.encode(TOOL, filters, {"before": page_rows[-1][key], "cached_at": cached_at}) if has_more else None
    data = dict(head, bars=list(reversed(page_rows)), page=PG.page_block(n, n, total, has_more, nxt))
    nr = {}
    notes = []
    if sp.get("partial"):
        notes.append("the last daily bar was stored before that day's close; it is flagged partial"
                     + ("" if section == "daily_bars" else " and left out of the weekly bars"))
    if nxt is None:
        nr["page.next_cursor"] = "no older bars"
    return _result("ok" if total else "empty", data=data, source=source, notes=notes, null_reasons=nr,
                   freshness={"cached_at": head["cached_at"], "closed_basis": head["closed_basis"]})


def read(rdb, now: datetime, args: dict) -> dict:
    """The `get_ticker_context` reader (frozen interface §6)."""
    from mcp_rs import tools as T
    args = args if isinstance(args, dict) else {}
    sym = T._check_symbol(args.get("symbol", T._MISSING))
    section = args.get("section") or "summary"
    if not isinstance(section, str) or section not in SECTIONS:
        raise _bad("unknown_section", "section must be one of " + ", ".join(SECTIONS))
    cursor = args.get("cursor") or ""
    if not isinstance(cursor, str):
        raise _bad("bad_type", "cursor must be a string")
    now = _now(now)
    if section == "summary":
        if cursor:
            raise _bad("bad_argument", CURSOR_ON_SUMMARY)
        return _summary(rdb, sym, now)
    return _bars(sym, section, now, cursor)


__all__ = ["TOOL", "SECTIONS", "read", "NEWS_NOTE", "NOT_COVERED"]
