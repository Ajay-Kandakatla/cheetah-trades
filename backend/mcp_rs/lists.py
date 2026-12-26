"""🔌 `list_board` — three stored lists served read-only (SPEC v2 mcp ctx 2026-12-24 §2.6, WP-5).

    read(rdb, now, args) -> {"status", "data", "coverage", "freshness", "source", "notes", "null_reasons", "error"}

Boards (BOARDS):
  * `stockfessor`      — 🎓 Stock Fessor: `chart_maps.stockfessor.board.block` itself, its two readers injected so they
                         read through `rdb` (store.days_for / store.last_pass with db=rdb). Read state → status:
                         ok → ok / empty · unread / no_list / off → no_data · fault → fault. Rows = the cards (series
                         arrays dropped) then the quiet names with their reason. Unread → `last_runner_list`.
  * `dual_momentum`    — `sepa.dual_momentum.compute(top_n=chart_maps.board.LIMIT_MAX, scan=, frame_fn=)` on the
                         latest `scan_runs` doc + its `candidate_snapshots`, one projected `price_cache.find_one` per
                         symbol, then `prices._cut_foreign_head` + `_drop_phantom_tail` (the page's own read-time
                         cuts). The stored int `stage` is wrapped `{"stage": n}` and every row carries a name (the
                         symbol) before the engine sees it, so `company_names.name_for` and `prices.load_prices` are
                         never reached. Served names come from `company_names_cache` (else the symbol). The partial
                         bar is KEPT (the page keeps it); `mcp_rs.bars_ro.closed_split` only COUNTS such names.
                         ONE memo entry per `scan_runs._id`; a new scan id drops it. A result built while any
                         price read FAILED (a name or SPY) is served once, with the failure named in the notes, and
                         never memoised — the next read rebuilds it (missing data is not "no signal").
                         Every answer names its `served_version` and every row carries a stable
                         `id` = `dm:{version}:{scan_run_id}:{SYMBOL}` (spec 2026-12-24 §7); nothing else in the v1
                         answer changed (golden-pinned). v2 (only while DM_V2_ON is on, read per call; spec §5.1-5.2):
                         the engine's `version="v2"` over full OHLCV frames handed over as `{frame, cached_at}` (closed
                         by the store stamp), the bill from `antonacci_inputs` (`sepa.bills.read_stored`, read-only),
                         `at` = the call's `now`, the splits on file through the engine's one shared reader
                         (`sepa.dual_momentum.read_splits(db=rdb)`, one find on `si_share_basis` and one on the
                         by-day docs of `ssr_rule_201`; a failed read is never memoised). The v2 memo is ALSO keyed (`_dm_v2_key`, re-keyed
                         2026-12-25) by the house calendar's last session at `now`, a CLOSED-bar stamp (each price-cache
                         doc's newest closed bar day by `bars_ro.closed_split`'s own rule — store stamp past that day's
                         close + the house settle, else the bar before — or "bad"; one projected find, last two bars),
                         the splits stamp (record count, newest `splits.read_at`, total split-row count and a digest of
                         all split evidence: `sepa.dual_momentum.splits_stamp`) and the bill stamp (the stored series as read), all
                         read before the build. An intraday rewrite of an unfinished bar leaves the key as it was; a
                         bar that becomes closed, a new session, a split row or a new bill changes it. Any stamp that
                         cannot be read = nothing served from, or kept in, the memo. v1's memo is unchanged.
                         Missing coverage never promotes a name: the shared judge fails closed (no session, or splits
                         not read for every judged day = blocked; docs/mcp_read_only.md §12). Rows = the engine's picks, then its research names, then the names
                         that need a deal check, each with its `section`, `status`, `reasons`, `tags`,
                         `tbill_hurdle`, `spy_benchmark` and `rank_12_1` copied from the engine, never recomputed.
  * `explosive_growth` — the stored `growth_board` `latest` doc + `sepa.board_metrics.attach(rows, db=rdb)` +
                         `growth.earnings_fresh.attach(rows, db=…, today=<ET date of now>)`; `built_at` is served
                         whatever its age.
  * `antonacci` / `antonacci_industries` (spec antonacci 2026-12-24 §7, WP-M; research, UNMEASURED) — the newest
                         stored `antonacci_snapshot` doc (one `find_one`, charts projected out), served as it is:
                         nothing is rebuilt, ranked or re-gated here, and no market state is read (CW §8). The doc is
                         the page's own reply (`sepa.antonacci.api.antonacci_reply`, state `ready`) plus its `_id`;
                         its writer is WP-L (not built). `ANTONACCI_ON` False (read per call) → `no_data` with
                         `data.state` = "off" and NOTHING is read. No doc → `no_data`; a stored `error` board →
                         `fault`; no card → `empty` with the page's `empty_reason`. Candidate rows = the page's cards,
                         then its two folds (`group`); industry rows = every mapped ETF of the page's table, the
                         shown ones first (`shown`, `detail`). Ids (spec §7, C25):
                         `ant:{rules_version}:{SYMBOL}:{SST rule}:{pivot date}` and
                         `ant-ind:{rules_version}:{basis}:{ETF}:{first confirmed date}`; a row without its date gets
                         a null id with a reason ("no stable id"), never a guessed one.

Paging (rule 7): by VALUE — the cursor holds the list's stamp (Stock Fessor pass `at`, the scan id + memo time, the
growth `built_at`) and the last row key served; a changed stamp, or a key no longer in the list → `cursor_expired`.
Pages are cut by `paging.fit` (limit AND the data cap).

Pure reader: never builds an envelope, takes the lock or logs; never writes, never fetches, never starts a scan.
"""
from __future__ import annotations

import copy
import math
import types
from datetime import date, datetime, timezone
from typing import Callable, Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

TOOL = "list_board"
BOARDS = ("stockfessor", "dual_momentum", "explosive_growth", "antonacci", "antonacci_industries")
DEFAULT_LIMIT = 20                                           # spec §2.6 signature `limit=20`

# ── served words (spec §2.6; MINE where the spec says so) ────────────────────────────────────────────────────────
SF_MEASURED = "study 2026-12-14: no edge"                    # spec §2.6 (MINE), §1.6 "Study verdict 12-14: no edge"
DM_MEASURED = "not measured here"                            # spec §2.6
GROWTH_REBUILT = "rebuilt weekly (Sunday)"                   # spec §2.6
DM_RETURNS_NOTE = "returns run through the last stored bar; {n} names end on a partial bar"   # spec §2.6 [C1]
DM_PARTIAL_UNKNOWN_NOTE = "{n} names could not be checked for a partial last bar"
DM_SKIPPED_NOTE = "{n} names skipped: fewer than 30 stored bars, no stored history, or a history marked bad"
DM_NAME_NOTE = "{n} names have no stored company name; the symbol is shown"
DM_CAND_REASON = "the stored scan rows carry no is_candidate flag"                          # spec §1.6
DM_SPY_REASON = "SPY has no usable stored daily history, so the regime is not known"
DM_SPY_READ_FAILED_REASON = "the SPY history could not be read from the database, so the regime is not known"
DM_READ_FAILED_NOTE = ("{n} names could not be read from the database: they are missing from this list, not screened "
                       "out; the list is rebuilt on the next read")
DM_SPY_READ_FAILED_NOTE = ("the SPY history could not be read from the database: the regime is not known; the list is "
                           "rebuilt on the next read")
DM_NO_RUN = "no SEPA scan run is stored"
DM_NO_ROWS = "the latest SEPA scan run has no stored rows"
SF_NO_RUNNER_LIST = "no runner list is stored"
GROWTH_NO_DOC = "no Explosive Growth board is stored"
GROWTH_NO_UNIVERSE = "the stored board does not record how many names the screen read"
COVERAGE_UNKNOWN = "the stored scan run does not give a consistent universe and analyzed count"
GENERIC_NULL = "stored as null on the source row"

# The served growth disclaimer = growth/api.py `_payload` "disclaimer", built from the same served clause. It is NOT a
# module constant there, so the two fixed fragments are pinned equal by tests/test_mcp_ctx_lists_2026_12_24.py.
GROWTH_DISCLAIMER_HEAD = "Discovery list, NOT a signal. "
GROWTH_DISCLAIMER_TAIL = (" No market-cap floor here (your call) — rows the trading engine will refuse to buy say so "
                          "in their own warnings.")

# Stock Fessor card keys that carry the chart series / chart drawing: dropped from a served row (the bars live in
# get_setup; a list row is the card's words).
SF_SERIES_KEYS = ("bars", "vol_avg", "curves", "axis", "ema_blink", "bands", "markers", "stats")
SF_HEADER_KEYS = ("read_state", "title", "day_text", "counts_text", "honesty_text", "rule_label", "rule_text",
                  "sources_text", "empty_text", "quiet_summary", "session", "day1", "n", "n_held", "n_cards",
                  "unread_text", "no_list_text", "off_text", "fault_text")
SF_READ_TO_STATUS = {"unread": "no_data", "no_list": "no_data", "off": "no_data", "fault": "fault"}

# price_cache projection for one Dual Momentum frame (spec §2.6 + `bars.open`: `_cut_foreign_head` compares the new
# security's first OPEN with the head's last close; without it a renamed ticker's head is never cut, unlike the page).
DM_PRICE_PROJ = {"_id": 0, "cached_at": 1, "bars.date": 1, "bars.open": 1, "bars.close": 1, "bars.volume": 1}
OHLCV = ("open", "high", "low", "close", "volume")
DM_SNAP_PROJ = {"_id": 0, "symbol": 1, "rs_rank": 1, "stage": 1, "entry_setup": 1}
DM_ROW_KEYS = ("rank", "symbol", "name", "return_1m", "return_3m", "return_6m", "return_12m", "return_gate",
               "abs_mom_pass", "beats_spy", "rs_rank", "stage", "score", "is_sepa_candidate", "entry_setup")
DM_NULL_REASONS = {
    "return_1m": "fewer stored bars than the lookback", "return_3m": "fewer stored bars than the lookback",
    "return_6m": "fewer stored bars than the lookback", "return_12m": "fewer stored bars than the lookback",
    "return_gate": "fewer stored bars than the lookback", "score": "a return is missing, so no composite score",
    "rs_rank": "not stored on the scan row", "stage": "not stored on the scan row",
    "entry_setup": "not stored on the scan row", "is_sepa_candidate": DM_CAND_REASON,
}
# v2 (spec 2026-12-24 §5.2 "Same answer on MCP"): the tripwire reads high and low, so v2 projects them; v1 keeps its own
# projection and frame columns, so its answer cannot move.
DM_PRICE_PROJ_V2 = dict(DM_PRICE_PROJ, **{"bars.high": 1, "bars.low": 1})
DM_V1_COLS = ("open", "close", "volume")
DM_ID_FMT = "dm:{version}:{run_id}:{symbol}"                 # spec 2026-12-24 §7 (C25: the version is in the id)
DM_V2_ROW_KEYS = DM_ROW_KEYS + ("section", "status", "reasons", "tags", "tbill_hurdle", "spy_benchmark", "return_12_1",
                                "rank_12_1", "bars_basis")
DM_SECTIONS = ("pick", "research", "needs_deal_check")
DM_V2_NULL_REASONS = dict(DM_NULL_REASONS, **{
    "rank": "only a pick is ranked: research names and names that need a deal check are not",
    "abs_mom_pass": "not known: the Treasury bill is not loaded, or the price return is at or below it",
    "beats_spy": "SPY's return over the same dates is not known",
    "rank_12_1": "ranked only over the names that pass every check",
    "return_12_1": "fewer stored bars than the 12-minus-1 window",
    "bars_basis": "no closed stored bar",
})
DM_BILL_NOTE = ("the Treasury-bill series is not stored, so no name can pass the hurdle and the market state is not "
                "known; names are shown as research only")
DM_BILL_READ_FAILED_NOTE = ("the Treasury-bill series could not be read from the database: the market state is not "
                            "known; the list is rebuilt on the next read")
DM_NOT_STORED_NOTE = "{n} scanned names not stored"
DM_SPLITS_READ_FAILED_NOTE = ("the splits on file (si_share_basis) could not be read: every name is blocked "
                              "\"splits not read\" (never a pick); the list is rebuilt on the next read")
DM_SPLITS_NOT_COVERED_NOTE = "{n} names are blocked: their splits were not read for every day judged ({why})"
DM_SESSION_NOT_READ_NOTE = ("the last market session could not be read from the house calendar: the market state is not "
                            "known and every name is blocked")
DM_SPY_STALE_NOTE = "SPY's last closed bar {spy} is older than the last session {session}: the market state is not known"

EXPIRED_TEXT = "the board moved on; start again without a cursor"                         # spec §2.7
_DM_MEMO: dict = {}             # ONE entry: {"run_id": str, "result": dict} (spec §2.6 "memo per scan_runs._id");
#                                 v2 adds "key" = `_dm_v2_key` (the house session + the store stamps, 2026-12-25)


# ── small helpers ────────────────────────────────────────────────────────────────────────────────────────────────
def _bad(code: str, message: str):
    from mcp_rs import tools as T
    return T.BadArgument(code, message)


def _paging():
    from mcp_rs import paging as PG
    return PG


def _utc(d) -> Optional[datetime]:
    """An aware UTC datetime from a datetime (naive = UTC, the Mongo client's stamps), an ISO string or an epoch."""
    if isinstance(d, bool) or d is None:
        return None
    if isinstance(d, datetime):
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    if isinstance(d, (int, float)):
        if not math.isfinite(float(d)) or d <= 0:
            return None
        return datetime.fromtimestamp(float(d), tz=timezone.utc)
    if isinstance(d, str) and d.strip():
        try:
            return _utc(datetime.fromisoformat(d.strip().replace("Z", "+00:00")))
        except ValueError:
            return None
    return None


def _iso(d) -> Optional[str]:
    u = _utc(d)
    return u.isoformat() if u is not None else None


def _age_sec(d, now: datetime) -> Optional[int]:
    u = _utc(d)
    return None if u is None else int((now - u).total_seconds())


def _now(now) -> datetime:
    u = _utc(now)
    return u if u is not None else datetime.now(timezone.utc)


def _limit(v) -> int:
    if v is None:
        return DEFAULT_LIMIT
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise _bad("bad_type", "limit must be a whole number of at least 1")
    return v


def _null_reasons(rows: list, reasons: dict, prefix: str = "rows[]") -> dict:
    """ONE entry per field (rule 3), never per row: `rows[].field` → its reason (GENERIC_NULL when none is known)."""
    out: dict = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        for k, v in r.items():
            if v is None:
                out.setdefault(f"{prefix}.{k}", reasons.get(k, GENERIC_NULL))
    return out


def _result(status: str, *, data: dict, coverage=None, freshness=None, source=None, notes=None, null_reasons=None,
            error=None) -> dict:
    return {"status": status, "data": data, "coverage": coverage, "freshness": freshness, "source": source,
            "notes": list(notes or []), "null_reasons": dict(null_reasons or {}), "error": error}


def _page(board: str, rows: list, key: Callable, stamp, limit: int, body: Optional[dict],
          make_data: Callable[[list, dict], dict]) -> tuple:
    """(served rows, page, data). By value: the cursor body's `after` key must still be in the list under the SAME
    stamp, else cursor_expired. `paging.fit` cuts at the limit and the data cap (≥ 1 row when any is left)."""
    PG = _paging()
    filters = {"board": board}
    start = 0
    if body is not None:
        if body.get("stamp") != stamp:
            raise PG.CursorError("cursor_expired", EXPIRED_TEXT)
        keys = [key(r) for r in rows]
        after = body.get("after")
        if after not in keys:
            raise PG.CursorError("cursor_expired", EXPIRED_TEXT)
        start = keys.index(after) + 1
    rest = rows[start:]

    def page_of(n: int) -> dict:
        more = start + n < len(rows)
        nxt = PG.encode(TOOL, filters, {"stamp": stamp, "after": key(rest[n - 1])}) if (more and n) else None
        return PG.page_block(limit, n, len(rows), more, nxt)

    n = PG.fit(rest, lambda sl: make_data(sl, page_of(len(sl))), limit) if rest else 0
    n = max(0, min(int(n), len(rest)))
    served = rest[:n]
    page = page_of(n)
    return served, page, make_data(served, page)


# ── 🎓 Stock Fessor ──────────────────────────────────────────────────────────────────────────────────────────────
def _sf_card_row(t: dict) -> dict:
    row = {"kind": "card"}
    row.update({k: v for k, v in t.items() if k not in SF_SERIES_KEYS})
    return row


def _sf_quiet_row(q: dict) -> dict:
    return {"kind": "quiet", "symbol": q.get("symbol"), "why": q.get("why"), "text": q.get("text"),
            "href": q.get("href")}


def _sf_last_runner_list(rdb, now: datetime) -> tuple:
    """({day1, n, age_days} | None, reason | None) — the newest stored nightly runner list."""
    from chart_maps.stockfessor import nightly as SN
    doc = rdb[SN.COLL].find_one({}, {"day1": 1, "counts": 1, "rows.symbol": 1}, sort=[("_id", -1)])
    if not isinstance(doc, dict):
        return None, SF_NO_RUNNER_LIST
    day1 = str(doc.get("day1") or doc.get("_id") or "")[:10]
    counts = doc.get("counts") if isinstance(doc.get("counts"), dict) else {}
    ran = counts.get("ran")
    n = ran if isinstance(ran, int) and not isinstance(ran, bool) else (
        len(doc["rows"]) if isinstance(doc.get("rows"), list) else None)
    try:
        age = (now.astimezone(ET).date() - date.fromisoformat(day1)).days
    except ValueError:
        age = None
    return {"day1": day1 or None, "n": n, "age_days": age}, None


def _read_stockfessor(rdb, now: datetime, limit: int, body: Optional[dict]) -> dict:
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala import variant as V
    from chart_maps.stockfessor import board as SB
    from chart_maps.stockfessor import rules as SFR
    from chart_maps.stockfessor import store as SS
    session, is_today, in_window = GT.session_for(now)
    seen: dict = {"pass": None}

    def last(s):
        ok, p = SS.last_pass(s, db=rdb)
        seen["pass"] = p if ok else None
        return ok, p

    def days(s, names=None):
        return SS.days_for(s, names, db=rdb)

    source = {"board": "stockfessor", "sub": None, "side": None,
              "collections": [SS.COLL_PASS, SS.COLL_DAYS], "engine": "chart_maps.stockfessor.board.block"}
    blk = SB.block(None, session=session, now=now, is_today=is_today, in_window=in_window, tf=SFR.SF_FRAME,
                   v=V.GG5, owner=False, days=days, last=last)
    rs = blk.get("read_state")
    p = seen["pass"] if isinstance(seen["pass"], dict) else {}
    pass_at = p.get("at")
    stamp = _iso(pass_at) or (str(pass_at) if pass_at is not None else None)
    header = {k: blk.get(k) for k in SF_HEADER_KEYS if k in blk}
    header["track"] = blk.get("track")
    freshness = {"session": session.isoformat(), "is_today": bool(is_today), "pass_at": _iso(pass_at),
                 "pass_state": p.get("state"), "pass_age_sec": _age_sec(pass_at, now)}
    null_reasons: dict = {}
    if freshness["pass_at"] is None:
        null_reasons["freshness.pass_at"] = "no Stock Fessor pass is stored for this session"
        null_reasons["freshness.pass_age_sec"] = null_reasons["freshness.pass_at"]
        null_reasons["freshness.pass_state"] = null_reasons["freshness.pass_at"]

    if rs == "ok":
        tiles = [t for t in (blk.get("_tiles") or []) if isinstance(t, dict)]
        rows = [_sf_card_row(t) for t in tiles] + [_sf_quiet_row(q) for q in (blk.get("quiet") or [])
                                                    if isinstance(q, dict)]
        status = "ok" if rows else "empty"
    else:
        rows, status = [], SF_READ_TO_STATUS.get(rs, "fault")
        if rs == "unread":
            lrl, why = _sf_last_runner_list(rdb, now)
            header["last_runner_list"] = lrl
            if why:
                null_reasons["data.last_runner_list"] = why
    coverage = {"runners_n": blk.get("n"), "held_n": blk.get("n_held"), "cards_n": blk.get("n_cards"),
                "quiet_n": len(blk.get("quiet") or [])} if rs == "ok" else None
    if coverage is None:
        null_reasons["coverage"] = f"the Stock Fessor read state is {rs}"

    def make_data(sl: list, page: dict) -> dict:
        return {"board": "stockfessor", **header, "measured": SF_MEASURED, "rows": sl, "page": page}

    served, page, data = _page("stockfessor", rows, lambda r: f"{r.get('kind')}:{r.get('symbol')}", stamp, limit,
                               body, make_data)
    card_rows = [r for r in served if r.get("kind") == "card"]
    for r in card_rows:
        if r.get("name") is None:
            null_reasons.setdefault("rows[].name", "no company name is stored on the day doc")
    error = None
    if status == "fault":
        from mcp_rs import envelope as E
        error = E.err("source_fault", blk.get("fault_text") or "the Stock Fessor read failed")
    return _result(status, data=data, coverage=coverage, freshness=freshness, source=source,
                   notes=[SF_MEASURED], null_reasons=null_reasons, error=error)


# ── 🏎️ Dual Momentum ─────────────────────────────────────────────────────────────────────────────────────────────
def _is_partial(df, cached_at: float) -> Optional[bool]:
    """True when `bars_ro.closed_split` puts the last bar apart as partial; None when it cannot say. Only the LAST bar
    decides it (rule 6), so the split runs on that one bar, its columns completed (the projected frame has no
    high / low; the served partial row is not used here)."""
    try:
        from mcp_rs import bars_ro
        out = bars_ro.closed_split(df.iloc[-1:].reindex(columns=list(OHLCV)), cached_at)
    except Exception:                                               # noqa: BLE001 — a count, never a fault
        return None
    if not isinstance(out, dict):
        return None
    return out.get("partial") is not None


def _bad_cached_at(cached_at) -> bool:
    """Rule 6: a store stamp that is not a positive number (0 / missing / a bool / NaN) marks the history bad."""
    return isinstance(cached_at, bool) or not isinstance(cached_at, (int, float)) or not cached_at > 0


def _frame_from_doc(doc: Optional[dict], sym: str, cols_wanted=DM_V1_COLS):
    """The page's frame of one projected price_cache doc: DatetimeIndex, then `_cut_foreign_head` and
    `_drop_phantom_tail` (prices.cached_frame_meta's read-time cuts). → (df | None, cached_at | None, bad: bool).
    `cols_wanted`: v1's three columns by default; v2 asks for OHLCV."""
    import pandas as pd
    from sepa import prices as P
    if not isinstance(doc, dict):
        return None, None, False
    cached_at = doc.get("cached_at")
    if _bad_cached_at(cached_at):
        return None, None, True                         # rule 6: 0 / missing = marked bad, waiting for a refetch
    bars = doc.get("bars") or []
    if not isinstance(bars, list) or not bars:
        return None, float(cached_at), False
    df = pd.DataFrame(bars)
    if "date" not in df.columns or "close" not in df.columns:
        return None, float(cached_at), False
    df["date"] = pd.to_datetime(df["date"])
    cols = [c for c in cols_wanted if c in df.columns]
    df = df.set_index("date")[cols]
    df = P._drop_phantom_tail(P._cut_foreign_head(df, sym))
    if df is None or len(df) == 0:
        return None, float(cached_at), False
    return df, float(cached_at), False


def _dm_version() -> str:
    from sepa import dual_momentum as DM
    return DM.served_version()


def _dm_compute(rdb, run: dict, snaps: list, now: datetime, version: str = "v1") -> dict:
    if version == "v2":
        return _dm_compute_v2(rdb, run, snaps, now)
    from chart_maps import board as CB
    from sepa import dual_momentum as DM
    scan_rows = []
    for s in snaps:
        sym = str((s or {}).get("symbol") or "").strip().upper()
        if not sym:
            continue
        st = s.get("stage")
        stage = st if isinstance(st, dict) else ({"stage": st} if st is not None else {})
        scan_rows.append({"symbol": sym, "name": sym, "rs_rank": s.get("rs_rank"), "stage": stage,
                          "entry_setup": s.get("entry_setup")})
    partial: dict = {}
    bad: set = set()
    failed: set = set()

    def frame_fn(sym: str):
        try:
            doc = rdb["price_cache"].find_one({"symbol": str(sym).upper()}, DM_PRICE_PROJ)
        except Exception:                                           # noqa: BLE001 — recorded in the ReadLog
            failed.add(sym)
            return None
        df, cached_at, is_bad = _frame_from_doc(doc, str(sym).upper())
        if is_bad:
            bad.add(sym)
        if df is not None and cached_at is not None:
            partial[sym] = _is_partial(df, cached_at)
        return df

    res = DM.compute(top_n=CB.LIMIT_MAX, scan={"all_results": scan_rows, "generated_at": run.get("generated_at")},
                     frame_fn=frame_fn)
    ranked = {r["symbol"] for r in (res.get("rows") or []) if isinstance(r, dict)}
    picks = [dict(p) for p in (res.get("picks") or []) if isinstance(p, dict)]
    syms = [p["symbol"] for p in picks]
    names: dict = {}
    if syms:
        for d in rdb["company_names_cache"].find({"symbol": {"$in": syms}}, {"_id": 0, "symbol": 1, "name": 1}):
            if isinstance(d, dict) and isinstance(d.get("name"), str) and d["name"].strip():
                names[str(d.get("symbol") or "").upper()] = d["name"].strip()
    from_symbol = 0
    for p in picks:
        p["name"] = names.get(p["symbol"]) or p["symbol"]
        from_symbol += p["symbol"] not in names
        p["is_sepa_candidate"] = None
    universe = {r["symbol"] for r in scan_rows}
    flags = [partial.get(s) for s in ranked]
    regime = dict(res.get("regime") or {})
    return {"picks": [{k: p.get(k) for k in DM_ROW_KEYS} for p in picks], "regime": regime,
            "read_n": len(scan_rows), "ranked_n": len(ranked), "skipped_n": len(scan_rows) - len(ranked),
            "bad_history_n": len(bad & universe), "read_failed_n": len(failed & universe),
            "spy_read_failed": "SPY" in failed,
            "partial_n": sum(1 for f in flags if f is True),
            "partial_unknown_n": sum(1 for f in flags if f is None), "names_from_symbol_n": from_symbol,
            "computed_at": now.isoformat()}


def _dm_scan_rows(snaps) -> list:
    out = []
    for s in snaps:
        sym = str((s or {}).get("symbol") or "").strip().upper()
        if not sym:
            continue
        st = s.get("stage")
        stage = st if isinstance(st, dict) else ({"stage": st} if st is not None else {})
        out.append({"symbol": sym, "name": sym, "rs_rank": s.get("rs_rank"), "stage": stage,
                    "entry_setup": s.get("entry_setup")})
    return out


def _dm_compute_v2(rdb, run: dict, snaps: list, now: datetime) -> dict:
    """v2: the engine over OHLCV `{frame, cached_at}` frames, the stored bill, `at` = now. See the module text."""
    from chart_maps import board as CB
    from sepa import dual_momentum as DM
    from sepa import eligibility as EL
    scan_rows = _dm_scan_rows(snaps)
    partial: dict = {}
    bad: set = set()
    failed: set = set()

    def frame_fn(sym: str):
        try:
            doc = rdb["price_cache"].find_one({"symbol": str(sym).upper()}, DM_PRICE_PROJ_V2)
        except Exception:                                           # noqa: BLE001 — recorded in the ReadLog
            failed.add(sym)
            return None
        df, cached_at, is_bad = _frame_from_doc(doc, str(sym).upper(), OHLCV)
        if is_bad:
            bad.add(sym)
        if df is None or cached_at is None:
            return None
        partial[sym] = _is_partial(df, cached_at)
        return {"frame": df, "cached_at": cached_at}

    bill, bill_failed = _dm_read_bill(rdb)
    splits_failed: list = []

    def splits_fn(syms):
        try:
            return DM.read_splits(syms, db=rdb)
        except Exception:                                           # noqa: BLE001 — the engine tags every row
            splits_failed.append(True)
            raise
    res = DM.compute(top_n=CB.LIMIT_MAX, scan={"all_results": scan_rows, "generated_at": run.get("generated_at")},
                     frame_fn=frame_fn, version="v2", bill=bill, at=now, splits_fn=splits_fn)
    rows = [r for r in (res.get("rows") or []) if isinstance(r, dict)]
    ranked = {r["symbol"] for r in rows if EL.NO_FRAME not in (r.get("reasons") or [])}
    served = []
    for section, key in zip(DM_SECTIONS, ("picks", "research", "needs_deal_check")):
        for p in res.get(key) or []:
            if isinstance(p, dict):
                served.append(dict(p, section=section))
    syms = [p["symbol"] for p in served]
    names: dict = {}
    if syms:
        for d in rdb["company_names_cache"].find({"symbol": {"$in": syms}}, {"_id": 0, "symbol": 1, "name": 1}):
            if isinstance(d, dict) and isinstance(d.get("name"), str) and d["name"].strip():
                names[str(d.get("symbol") or "").upper()] = d["name"].strip()
    from_symbol = 0
    for p in served:
        p["name"] = names.get(p["symbol"]) or p["symbol"]
        from_symbol += p["symbol"] not in names
        p["is_sepa_candidate"] = None
    universe = {r["symbol"] for r in scan_rows}
    flags = [partial.get(s) for s in ranked]
    head = {k: copy.deepcopy(res.get(k)) for k in ("as_of", "gate_lookback_days", "gate_label", "order_note",
                                                   "rank_12_1_note", "bill", "research_header",
                                                   "needs_deal_check_count", "counts", "splits")}
    return {"picks": [{k: copy.deepcopy(p.get(k)) for k in DM_V2_ROW_KEYS} for p in served],
            "regime": dict(res.get("regime") or {}), "v2": head,
            "read_n": len(scan_rows), "ranked_n": len(ranked), "skipped_n": len(scan_rows) - len(ranked),
            "bad_history_n": len(bad & universe), "read_failed_n": len(failed & universe),
            "spy_read_failed": "SPY" in failed, "bill_read_failed": bill_failed,
            "splits_read_failed": bool(splits_failed),
            "bill_loaded": bool((res.get("bill") or {}).get("loaded")),
            "partial_n": sum(1 for f in flags if f is True),
            "partial_unknown_n": sum(1 for f in flags if f is None), "names_from_symbol_n": from_symbol,
            "computed_at": now.isoformat()}


DM_CLOSED_PROJ = {"_id": 0, "symbol": 1, "cached_at": 1, "bars": {"$slice": -2}}   # the last two bars decide it
DM_STAMP_BAD = "bad"                    # a history marked bad (rule 6): the engine skips the name
DM_STAMP_NONE = "none"                  # no bar, or no closed bar, on file


def _digest(obj) -> str:
    """A short, order-stable digest of a JSON-able value (dates / datetimes by `str`)."""
    import hashlib
    import json
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _closed_day(doc, close_at=None) -> str:
    """One price-cache doc's newest CLOSED bar day, by `bars_ro.closed_split`'s own rule on its last bar: closed when the
    store stamp is at or past that day's close (`bars_ro.close_epoch`, 13:00 on a half day) + the house settle
    (`bars_ro.settle_sec`); else the bar before it is the newest closed one. `DM_STAMP_BAD` when the stamp marks the
    history bad (rule 6), `DM_STAMP_NONE` when no closed bar is on file. A rewrite of an unfinished bar keeps the day; a
    bar that becomes closed (or a newer bar on file) moves it. `close_at`: an optional {day: epoch} cache."""
    from mcp_rs import bars_ro
    c = (doc or {}).get("cached_at") if isinstance(doc, dict) else None
    if _bad_cached_at(c):
        return DM_STAMP_BAD
    bars = doc.get("bars")
    if not isinstance(bars, list) or not bars:
        return DM_STAMP_NONE
    last = bars[-1] if isinstance(bars[-1], dict) else {}
    d = bars_ro.stored_day(last.get("date"))
    if d is not None:
        cut = close_at.get(d) if close_at is not None else None
        if cut is None:
            cut = bars_ro.close_epoch(d) + bars_ro.settle_sec()
            if close_at is not None:
                close_at[d] = cut
        if float(c) >= cut:
            return d.isoformat()
    if len(bars) < 2 or not isinstance(bars[-2], dict):
        return DM_STAMP_NONE
    prev = bars_ro.stored_day(bars[-2].get("date"))
    return prev.isoformat() if prev is not None else DM_STAMP_NONE


def _dm_closed_stamp(rdb) -> tuple:
    """(doc count, digest of every (SYMBOL, newest closed bar day | bad | none)) — ONE projected find on `price_cache`
    (the last two bars of each doc). Raises when the store cannot be read."""
    close_at: dict = {}
    pairs = []
    for d in rdb["price_cache"].find({}, DM_CLOSED_PROJ):
        if isinstance(d, dict):
            pairs.append([str(d.get("symbol") or "").strip().upper(), _closed_day(d, close_at)])
    pairs.sort()
    return len(pairs), _digest(pairs)


def _dm_splits_stamp(rdb) -> tuple:
    """(record count, newest `splits.read_at`, split-row count, digest) of ALL split evidence (2026-12-25): every
    `si_share_basis` splits record (status, dates, rows, last error) and every stored by-day corporate-action doc —
    the engine's own `sepa.dual_momentum.splits_stamp`, one find each. Raises when a store cannot be read."""
    from sepa import dual_momentum as DM
    return DM.splits_stamp(rdb)


def _dm_read_bill(rdb) -> tuple:
    """(bill | None, failed: bool) — `sepa.bills.read_stored(rdb)`, the reader of the memo key AND the build (the key
    reads first, so a bill stored in between leaves the memo keyed by the older stamp: the next read rebuilds)."""
    from sepa import bills as BL
    try:
        return BL.read_stored(rdb), False
    except Exception:                                               # noqa: BLE001 — recorded in the ReadLog
        return None, True


def _dm_bill_stamp(bill) -> Optional[str]:
    """The stored bill as read (series, observations, the days FRED printed as ".", covered-to day, read stamp, source);
    None = not loaded. 2026-12-26: the "." days are in it, because the accrual carries a rate over a closed day only when
    its "." is in the read."""
    if bill is None:
        return None
    return _digest([bill.series, [[d, v] for d, v in bill.observations], list(bill.no_rate_days), bill.covered_to,
                    bill.read_at, bill.source])


def _dm_v2_key(rdb, now: datetime) -> Optional[tuple]:
    """The v2 memo key beside the scan id (re-keyed 2026-12-25): the house calendar's last session at `now` (the engine's
    own `sepa.dual_momentum.last_session`), the closed-bar stamp (`_dm_closed_stamp`), the splits stamp
    (`_dm_splits_stamp`) and the bill stamp (`_dm_bill_stamp` of `_dm_read_bill`). Every stamp is read BEFORE the
    build, so a store write in between leaves the memo under the older key and the next read rebuilds. The judge
    counts only CLOSED bars, so an intraday rewrite of an unfinished bar keeps the key; a bar that becomes closed, a new
    session, a split row or a new bill changes it. No time limit: none exists for this memo. None = a stamp could not
    be read (or no session is on the calendar): nothing is served from, or kept in, the memo."""
    from sepa import dual_momentum as DM
    bill, bill_failed = _dm_read_bill(rdb)
    if bill_failed:
        return None
    try:
        session = DM.last_session(now)
        if session is None:
            return None
        closed = _dm_closed_stamp(rdb)
        splits = _dm_splits_stamp(rdb)
        bill_st = _dm_bill_stamp(bill)
    except Exception:                                               # noqa: BLE001 — recorded in the ReadLog
        return None
    return session.isoformat(), closed, splits, bill_st


def _read_dual_momentum(rdb, now: datetime, limit: int, body: Optional[dict]) -> dict:
    source = {"board": "dual_momentum", "sub": None, "side": None,
              "collections": ["scan_runs", "candidate_snapshots", "price_cache", "company_names_cache"],
              "engine": "sepa.dual_momentum.compute"}
    run = rdb["scan_runs"].find_one({}, {"_id": 1, "generated_at": 1, "date_et": 1, "universe_size": 1,
                                         "analyzed": 1}, sort=[("generated_at", -1)])

    def empty_data() -> dict:
        return {"board": "dual_momentum", "measured": DM_MEASURED, "rows": [],
                "page": _paging().page_block(limit, 0, 0, False, None)}

    if not isinstance(run, dict) or run.get("_id") is None:
        if body is not None:
            raise _paging().CursorError("cursor_expired", EXPIRED_TEXT)
        return _result("no_data", data=empty_data(), source=source, notes=[DM_NO_RUN, DM_MEASURED],
                       null_reasons={"data.rows": DM_NO_RUN})
    run_id = str(run["_id"])
    version = _dm_version()                                         # DM_V2_ON, read on every call
    memo = _DM_MEMO.get("entry")
    v2_key = _dm_v2_key(rdb, now) if version == "v2" else None    # v1: keyed by scan id + version only, unchanged
    hit = isinstance(memo, dict) and memo.get("run_id") == run_id and memo.get("version", "v1") == version
    if hit and version == "v2":
        hit = v2_key is not None and memo.get("key") == v2_key
    if not hit:
        _DM_MEMO.clear()                                            # a new scan id, flag flip, session or stamp drops it
        snaps = rdb["candidate_snapshots"].find({"scan_run_id": run["_id"]}, DM_SNAP_PROJ)
        if not snaps:
            if body is not None:
                raise _paging().CursorError("cursor_expired", EXPIRED_TEXT)
            return _result("no_data", data=empty_data(), source=source, notes=[DM_NO_ROWS, DM_MEASURED],
                           null_reasons={"data.rows": DM_NO_ROWS})
        memo = {"run_id": run_id, "version": version, "result": _dm_compute(rdb, run, snaps, now, version)}
        if version == "v2":
            memo["key"] = v2_key
        if not (memo["result"]["read_failed_n"] or memo["result"]["spy_read_failed"]
                or memo["result"].get("bill_read_failed") or memo["result"].get("splits_read_failed")
                or (version == "v2" and v2_key is None)):
            _DM_MEMO["entry"] = memo                                # a failed read is never kept as a clean answer
    r = memo["result"]
    stamp = f"{run_id}|{r['computed_at']}"
    if version == "v2":
        return _serve_dm_v2(r, run, run_id, stamp, source, now, limit, body)

    null_reasons: dict = {}
    regime = dict(r["regime"])
    if regime.get("spy_return_12m") is None:
        regime = {"spy_return_12m": None, "risk_on": None, "label": None}
        for k in ("spy_return_12m", "risk_on", "label"):
            null_reasons[f"data.regime.{k}"] = (DM_SPY_READ_FAILED_REASON if r["spy_read_failed"]
                                                 else DM_SPY_REASON)

    uni, ana = run.get("universe_size"), run.get("analyzed")
    ints = all(isinstance(x, int) and not isinstance(x, bool) for x in (uni, ana))
    known = bool(ints and uni >= ana >= 0)
    coverage = {"universe_n": uni if ints else None, "screened_n": ana if ints else None,
                "unscreened_n": (uni - ana) if known else None, "read_n": r["read_n"], "ranked_n": r["ranked_n"],
                "skipped_n": r["skipped_n"], "bad_history_n": r["bad_history_n"], "read_failed_n": r["read_failed_n"],
                "capped_n": None, "coverage_known": known}
    null_reasons["coverage.capped_n"] = "the engine ranks every stored row; the served list is its top picks"
    if not known:
        null_reasons["coverage.unscreened_n"] = COVERAGE_UNKNOWN
        if not ints:
            null_reasons["coverage.universe_n"] = COVERAGE_UNKNOWN
            null_reasons["coverage.screened_n"] = COVERAGE_UNKNOWN
    notes = [DM_RETURNS_NOTE.format(n=r["partial_n"]), DM_MEASURED]
    if r["partial_unknown_n"]:
        notes.append(DM_PARTIAL_UNKNOWN_NOTE.format(n=r["partial_unknown_n"]))
    if r["read_failed_n"]:
        notes.append(DM_READ_FAILED_NOTE.format(n=r["read_failed_n"]))
    if r["spy_read_failed"]:
        notes.append(DM_SPY_READ_FAILED_NOTE)
    if r["skipped_n"] - r["read_failed_n"] > 0:                    # the short / bad histories only, never a failed read
        notes.append(DM_SKIPPED_NOTE.format(n=r["skipped_n"] - r["read_failed_n"]))
    if r["names_from_symbol_n"]:
        notes.append(DM_NAME_NOTE.format(n=r["names_from_symbol_n"]))
    freshness = {"scan_generated_at": _iso(run.get("generated_at")), "scan_date_et": run.get("date_et"),
                 "scan_age_sec": _age_sec(run.get("generated_at"), now), "computed_at": r["computed_at"],
                 "scan_run_id": run_id}
    picks = [dict(p, id=DM_ID_FMT.format(version=version, run_id=run_id, symbol=p.get("symbol")))
             for p in r["picks"]]
    header = {"board": "dual_momentum", "served_version": version, "regime": regime,
              "scan_generated_at": freshness["scan_generated_at"],
              "partial_bar_n": r["partial_n"], "measured": DM_MEASURED,
              "computed_by": {"rows[].rank": "mcp", "rows[].return_*": "mcp", "rows[].score": "mcp",
                              "regime": "mcp"}}

    def make_data(sl: list, page: dict) -> dict:
        return {**header, "rows": sl, "page": page}

    served, page, data = _page("dual_momentum", picks, lambda x: x.get("symbol"), stamp, limit, body, make_data)
    null_reasons.update(_null_reasons(served, DM_NULL_REASONS))
    status = "ok" if picks else "empty"
    return _result(status, data=data, coverage=coverage, freshness=freshness, source=source, notes=notes,
                   null_reasons=null_reasons)


def _serve_dm_v2(r: dict, run: dict, run_id: str, stamp: str, source: dict, now: datetime, limit: int,
                 body: Optional[dict]) -> dict:
    """The v2 answer: the engine's regime as it is (state risk_on / defensive / unknown), its sections, its words."""
    uni, ana = run.get("universe_size"), run.get("analyzed")
    ints = all(isinstance(x, int) and not isinstance(x, bool) for x in (uni, ana))
    known = bool(ints and uni >= ana >= 0)
    not_stored = (ana - r["read_n"]) if (ints and ana > r["read_n"]) else 0
    coverage = {"universe_n": uni if ints else None, "screened_n": ana if ints else None,
                "unscreened_n": (uni - ana) if known else None, "read_n": r["read_n"], "ranked_n": r["ranked_n"],
                "skipped_n": r["skipped_n"], "bad_history_n": r["bad_history_n"], "read_failed_n": r["read_failed_n"],
                "not_stored_n": not_stored if ints else None, "capped_n": None, "coverage_known": known}
    null_reasons: dict = {"coverage.capped_n": "the engine judges every stored row; the served list is its top names"}
    if not known:
        null_reasons["coverage.unscreened_n"] = COVERAGE_UNKNOWN
        if not ints:
            for k in ("universe_n", "screened_n", "not_stored_n"):
                null_reasons[f"coverage.{k}"] = COVERAGE_UNKNOWN
    notes = [DM_RETURNS_NOTE.format(n=r["partial_n"]), DM_MEASURED, r["v2"].get("order_note") or ""]
    notes = [n for n in notes if n]
    if r.get("bill_read_failed"):
        notes.append(DM_BILL_READ_FAILED_NOTE)
    elif not r.get("bill_loaded"):
        notes.append(DM_BILL_NOTE)
    if r.get("splits_read_failed"):
        notes.append(DM_SPLITS_READ_FAILED_NOTE)
    gaps = (r["v2"].get("splits") or {}).get("not_covered") or {}
    if gaps:
        notes.append(DM_SPLITS_NOT_COVERED_NOTE.format(
            n=sum(gaps.values()), why=", ".join(f"{k} {n}" for k, n in sorted(gaps.items()))))
    from sepa import eligibility as EL
    from sepa.antonacci import momentum as AM
    reg = r.get("regime") or {}
    if reg.get("reason") == EL.SESSION_NOT_READ:
        notes.append(DM_SESSION_NOT_READ_NOTE)
    if reg.get("reason") == AM.R_STALE:
        notes.append(DM_SPY_STALE_NOTE.format(spy=reg.get("spy_last_bar"), session=reg.get("session")))
    if r["partial_unknown_n"]:
        notes.append(DM_PARTIAL_UNKNOWN_NOTE.format(n=r["partial_unknown_n"]))
    if r["read_failed_n"]:
        notes.append(DM_READ_FAILED_NOTE.format(n=r["read_failed_n"]))
    if r["spy_read_failed"]:
        notes.append(DM_SPY_READ_FAILED_NOTE)
    if r["skipped_n"] - r["read_failed_n"] > 0:
        notes.append(DM_SKIPPED_NOTE.format(n=r["skipped_n"] - r["read_failed_n"]))
    if not_stored:
        notes.append(DM_NOT_STORED_NOTE.format(n=not_stored))
    if r["names_from_symbol_n"]:
        notes.append(DM_NAME_NOTE.format(n=r["names_from_symbol_n"]))
    freshness = {"scan_generated_at": _iso(run.get("generated_at")), "scan_date_et": run.get("date_et"),
                 "scan_age_sec": _age_sec(run.get("generated_at"), now), "computed_at": r["computed_at"],
                 "scan_run_id": run_id, "as_of": r["v2"].get("as_of"),
                 "bill_covered_to": (r["v2"].get("bill") or {}).get("covered_to")}
    rows = [dict(p, id=DM_ID_FMT.format(version="v2", run_id=run_id, symbol=p.get("symbol"))) for p in r["picks"]]
    header = {"board": "dual_momentum", "served_version": "v2", "regime": dict(r["regime"]),
              "scan_generated_at": freshness["scan_generated_at"], "partial_bar_n": r["partial_n"],
              "measured": DM_MEASURED, **{k: v for k, v in r["v2"].items() if k != "as_of"},
              "computed_by": {"rows[].rank": "mcp", "rows[].return_*": "mcp", "rows[].score": "mcp",
                              "rows[].status": "mcp", "rows[].tbill_hurdle": "mcp", "rows[].spy_benchmark": "mcp",
                              "rows[].rank_12_1": "mcp", "regime": "mcp"}}

    def make_data(sl: list, page: dict) -> dict:
        return {**header, "rows": sl, "page": page}

    served, page, data = _page("dual_momentum", rows, lambda x: x.get("symbol"), stamp, limit, body, make_data)
    null_reasons.update(_null_reasons(served, DM_V2_NULL_REASONS))
    status = "ok" if rows else "empty"
    return _result(status, data=data, coverage=coverage, freshness=freshness, source=dict(source, version="v2", collections=list(source["collections"]) + ["antonacci_inputs", "si_share_basis", "ssr_rule_201"],
                               engine="sepa.dual_momentum.compute(version='v2')"),
                   notes=notes, null_reasons=null_reasons)


# ── 🚀 Explosive Growth ──────────────────────────────────────────────────────────────────────────────────────────
def growth_disclaimer() -> str:
    from growth import screen_measured as SM
    return GROWTH_DISCLAIMER_HEAD + SM.screen_clause() + GROWTH_DISCLAIMER_TAIL


def _read_growth(rdb, now: datetime, limit: int, body: Optional[dict]) -> dict:
    from growth import earnings_fresh as EF
    from growth import screen_measured as SM
    from growth import tracker as GTR
    from sepa import board_metrics as BM
    source = {"board": "explosive_growth", "sub": None, "side": None,
              "collections": [GTR.COLL, BM.COLL, "earnings_calendar"], "engine": "growth.tracker (stored board)"}
    measured = SM.screen_clause()
    doc = rdb[GTR.COLL].find_one({"_id": "latest"})
    if not isinstance(doc, dict):
        if body is not None:
            raise _paging().CursorError("cursor_expired", EXPIRED_TEXT)
        data = {"board": "explosive_growth", "measured": measured, "disclaimer": growth_disclaimer(), "rows": [],
                "page": _paging().page_block(limit, 0, 0, False, None)}
        return _result("no_data", data=data, source=source, notes=[GROWTH_NO_DOC],
                       null_reasons={"data.rows": GROWTH_NO_DOC})
    rows = [dict(x) for x in (doc.get("rows") or []) if isinstance(x, dict)]
    BM.attach(rows, db=rdb)
    ef = EF.attach(rows, db=types.SimpleNamespace(earnings_calendar=rdb["earnings_calendar"]),
                   today=now.astimezone(ET).date().isoformat())
    built = _utc(doc.get("built_at"))
    age_days = None if built is None else round((now - built).total_seconds() / 86400.0, 1)
    capped = len(rows) >= GTR.MAX_ROWS
    stamp = built.isoformat() if built is not None else None
    null_reasons: dict = {}
    if built is None:
        null_reasons["freshness.built_at"] = "the stored board has no build time"
        null_reasons["freshness.built_age_days"] = null_reasons["freshness.built_at"]
    freshness = {"built_at": stamp, "built_age_days": age_days, "rebuild": GROWTH_REBUILT}
    coverage = {"universe_n": None, "rows_n": len(rows), "max_rows": GTR.MAX_ROWS, "capped": capped,
                "coverage_known": False}
    null_reasons["coverage.universe_n"] = GROWTH_NO_UNIVERSE
    header = {"board": "explosive_growth", "built_at": stamp, "built_age_days": age_days, "rebuild": GROWTH_REBUILT,
              "capped": capped, "max_rows": GTR.MAX_ROWS, "screen": doc.get("screen"),
              "earnings_fresh_summary": ef or None, "measured": measured, "disclaimer": growth_disclaimer(),
              "computed_by": {"built_age_days": "mcp"}}

    def make_data(sl: list, page: dict) -> dict:
        return {**header, "rows": sl, "page": page}

    served, page, data = _page("explosive_growth", rows, lambda x: x.get("symbol"), stamp, limit, body, make_data)
    null_reasons.update(_null_reasons(served, {}))
    status = "ok" if rows else "empty"
    return _result(status, data=data, coverage=coverage, freshness=freshness, source=source,
                   notes=[GROWTH_REBUILT], null_reasons=null_reasons)


# ── 📈 Antonacci (spec antonacci 2026-12-24 §7, WP-M) ────────────────────────────────────────────────────────────
ANT_COLL = "antonacci_snapshot"            # spec §7: the page and the MCP read the same stored snapshot (writer: WP-L)
ANT_BOARDS = ("antonacci", "antonacci_industries")
ANT_PROJ = {"charts": 0}                   # chart series never ride a list row (the card's words only)
ANT_DROP_ENTRY_KEYS = ("size",)            # spec §7: no size, account, order or push field
ANT_STATE_READY, ANT_STATE_ERROR, ANT_STATE_OFF = "ready", "error", "off"   # = sepa.antonacci.build / api states
ANT_MEASURED = "UNMEASURED"                # spec §7: "UNMEASURED", or the study verdict with its date
ANT_CAND_ID = "ant:{rules_version}:{symbol}:{rule}:{pivot_date}"              # spec §7 (C25)
ANT_IND_ID = "ant-ind:{rules_version}:{basis}:{etf}:{first_confirmed}"        # spec §7 (C25)
ANT_GROUPS = (("card", "cards"), ("blocked_by_market", "blocked_by_market"), ("needs_deal_check", "needs_deal_check"))
ANT_ENGINE = "sepa.antonacci.build.build_reply (stored snapshot, served as stored)"
ANT_OFF_NOTE = "the Antonacci switch (ANTONACCI_ON) is off: nothing was read"
ANT_NO_SNAPSHOT = ("no Antonacci snapshot is stored: until the store is approved (HC-11) the page builds in memory "
                   "and this board has nothing to serve")
ANT_NOT_READY = "the stored Antonacci snapshot is not a finished board (state {state})"
ANT_FAULT_TEXT = "the stored Antonacci board is an error board"
ANT_NO_PIVOT_DATE = ("no stable id: the row carries no pivot date (the cheat and power-play rules store none), or no "
                     "rule, or the snapshot names no rules_version; never journaled")
ANT_NO_TREND_DATE = ("no stable id: no trend in force, so no first confirmed date (or the snapshot names no "
                     "rules_version or basis)")
ANT_NO_DETAIL = "only the shown industries (qualifying, at most five) carry the page's detail"
ANT_NO_EMPTY_REASON = "the stored board has no card and names no empty reason"
ANT_HEAD_NULL = {
    "snapshot_id": "the stored snapshot has no id",
    "rules_version": "the stored snapshot names no rules_version",
    "basis": "the stored snapshot names no basis",
    "as_of": "the stored snapshot names no session",
    "scan_generated_at": "the stored snapshot does not carry the SEPA scan's build time",
    "built_at": "the stored snapshot has no build time",
    "built_age_sec": "the stored snapshot has no build time",
    "bill_as_of": "the Treasury-bill rate is not loaded in this snapshot",
    "etf_as_of": "no industry ETF is shown in this snapshot, so no ETF bar date",
    "spy_vs_bill": "the stored snapshot carries no SPY-vs-bill read",
    "house_market_state": "the stored snapshot carries no house market read",
}
ANT_HAS_CARDS = "the board has cards, so no empty reason"


def _ant_on() -> bool:
    from sepa.antonacci import constants as AK                      # stdlib only; the switch is read per call
    return AK.antonacci_on()


def _ant_day(v) -> Optional[str]:
    """'YYYY-MM-DD' from a date, a datetime or an ISO string; None when there is no readable day."""
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, str) and len(v.strip()) >= 10:
        try:
            return date.fromisoformat(v.strip()[:10]).isoformat()
        except ValueError:
            return None
    return None


def ant_candidate_id(rules_version, row: dict) -> Optional[str]:
    """`ant:{rules_version}:{SYMBOL}:{SST rule}:{pivot date}` (spec §7). The pivot date is the row's own
    `pivot_set_on`; a row without one has no stable id (None), never a guessed date."""
    sym = str((row or {}).get("symbol") or "").strip().upper()
    rule = (row or {}).get("rule")
    piv = _ant_day((row or {}).get("pivot_set_on"))
    if not (isinstance(rules_version, str) and rules_version and sym and isinstance(rule, str) and rule and piv):
        return None
    return ANT_CAND_ID.format(rules_version=rules_version, symbol=sym, rule=rule, pivot_date=piv)


def ant_industry_id(rules_version, basis, row: dict) -> Optional[str]:
    """`ant-ind:{rules_version}:{basis}:{ETF}:{first confirmed date}` (spec §7); None without a trend in force."""
    etf = str((row or {}).get("etf") or "").strip().upper()
    first = _ant_day((row or {}).get("entry_date"))
    if not (isinstance(rules_version, str) and rules_version and isinstance(basis, str) and basis and etf and first):
        return None
    return ANT_IND_ID.format(rules_version=rules_version, basis=basis, etf=etf, first_confirmed=first)


def _ant_row(r: dict, group: str, rules_version) -> dict:
    """The page's row as stored, plus `group` (card / blocked_by_market / needs_deal_check; the row's own `section`
    is SEPA Short Term's and is kept) and `id`; spec §7 "no size field": the card's `entry.size` words
    ("no budget set") are dropped, nothing else."""
    out = dict(r, group=group, id=ant_candidate_id(rules_version, r))
    if isinstance(out.get("entry"), dict):
        out["entry"] = {k: v for k, v in out["entry"].items() if k not in ANT_DROP_ENTRY_KEYS}
    return out


def _ant_source(board: str, rules_version=None) -> dict:
    return {"board": board, "sub": None, "side": None, "collections": [ANT_COLL], "engine": ANT_ENGINE,
            "version": rules_version}


def _ant_empty_page(limit: int) -> dict:
    return _paging().page_block(limit, 0, 0, False, None)


def _ant_etf_as_of(doc: dict) -> Optional[str]:
    """The snapshot's own `etf_as_of` when it carries one, else the OLDEST last-bar day of the shown industry ETFs."""
    own = _ant_day(doc.get("etf_as_of"))
    if own:
        return own
    days = [_ant_day(((r or {}).get("state") or {}).get("as_of")) for r in doc.get("industries") or []
            if isinstance(r, dict)]
    days = [d for d in days if d]
    return min(days) if days else None


def _ant_header(doc: dict, board: str, now: datetime) -> dict:
    reads = doc.get("reads") if isinstance(doc.get("reads"), dict) else {}
    bill = doc.get("bill") if isinstance(doc.get("bill"), dict) else {}
    measured = doc.get("measured") if isinstance(doc.get("measured"), str) and doc.get("measured").strip() \
        else ANT_MEASURED
    sid = doc.get("snapshot_id") or doc.get("_id")
    return {"board": board, "state": doc.get("state"), "snapshot_id": None if sid is None else str(sid),
            "rules_version": doc.get("rules_version"), "basis": doc.get("basis"), "basis_text": doc.get("basis_text"),
            "as_of": doc.get("as_of"), "scan_generated_at": _iso(doc.get("scan_generated_at")),
            "built_at": _iso(doc.get("built_at")), "built_age_sec": _age_sec(doc.get("built_at"), now),
            "bill_as_of": bill.get("as_of"), "bill_loaded": bill.get("loaded"), "bill_reason": bill.get("reason"),
            "etf_as_of": _ant_etf_as_of(doc), "spy_vs_bill": reads.get("spy_vs_bill"),
            "house_market_state": reads.get("house_market"), "measured": measured,
            "header": doc.get("header"), "subtitle": doc.get("subtitle"), "industry_filter": doc.get("industry_filter"),
            "computed_by": {"built_age_sec": "mcp", "etf_as_of": "mcp", "rows[].id": "mcp"}}


def _ant_head_nulls(header: dict) -> dict:
    out = {}
    for k, why in ANT_HEAD_NULL.items():
        if k in header and header[k] is None:
            if k == "bill_as_of" and header.get("bill_reason"):
                why = header["bill_reason"]
            out[f"data.{k}"] = why
    return out


def _ant_notes(doc: dict, measured: str) -> list:
    info = doc.get("info") if isinstance(doc.get("info"), dict) else {}
    out = [doc.get("header"), doc.get("subtitle"), f"measured: {measured}", doc.get("basis_text"), info.get("caveat")]
    return [n for n in out if isinstance(n, str) and n]


def _ant_snapshot(rdb, board: str, limit: int, body: Optional[dict]) -> tuple:
    """(doc | None, early result | None). The switch is checked BEFORE any read: off → nothing is read."""
    if not _ant_on():
        data = {"board": board, "state": ANT_STATE_OFF, "rows": [], "page": _ant_empty_page(limit)}
        return None, _result("no_data", data=data, source=_ant_source(board), notes=[ANT_OFF_NOTE],
                             null_reasons={"data.rows": ANT_OFF_NOTE})
    doc = rdb[ANT_COLL].find_one({}, ANT_PROJ, sort=[("built_at", -1)])
    if not isinstance(doc, dict) or doc.get("state") not in (ANT_STATE_READY, ANT_STATE_ERROR):
        if body is not None:
            raise _paging().CursorError("cursor_expired", EXPIRED_TEXT)
        why = ANT_NO_SNAPSHOT if not isinstance(doc, dict) else ANT_NOT_READY.format(state=doc.get("state"))
        data = {"board": board, "state": None if not isinstance(doc, dict) else doc.get("state"), "rows": [],
                "page": _ant_empty_page(limit)}
        return None, _result("no_data", data=data, source=_ant_source(board), notes=[why],
                             null_reasons={"data.rows": why})
    doc = {k: v for k, v in doc.items() if k != "charts"}           # the projection, again (a store may ignore it)
    return doc, None


def _ant_fault(doc: dict, board: str, now: datetime, limit: int) -> dict:
    from mcp_rs import envelope as E
    header = _ant_header(doc, board, now)
    data = {**header, "reason": doc.get("reason"), "rows": [], "page": _ant_empty_page(limit)}
    why = doc.get("reason") if isinstance(doc.get("reason"), str) and doc.get("reason") else ANT_FAULT_TEXT
    return _result("fault", data=data, source=_ant_source(board, doc.get("rules_version")),
                   freshness=_ant_freshness(header), notes=[ANT_FAULT_TEXT],
                   null_reasons={"data.rows": ANT_FAULT_TEXT}, error=E.err("source_fault", why))


def _ant_freshness(header: dict) -> dict:
    return {k: header.get(k) for k in ("snapshot_id", "built_at", "built_age_sec", "as_of", "scan_generated_at",
                                       "bill_as_of", "etf_as_of")}


def _read_antonacci(rdb, now: datetime, limit: int, body: Optional[dict]) -> dict:
    board = "antonacci"
    doc, early = _ant_snapshot(rdb, board, limit, body)
    if early is not None:
        return early
    if doc.get("state") == ANT_STATE_ERROR:
        return _ant_fault(doc, board, now, limit)
    header = _ant_header(doc, board, now)
    rv = header["rules_version"]
    folds = doc.get("folds") if isinstance(doc.get("folds"), dict) else {}
    rows = []
    for group, key in ANT_GROUPS:
        src = doc.get("cards") if group == "card" else folds.get(key)
        for r in src or []:
            if isinstance(r, dict):
                rows.append(_ant_row(r, group, rv))
    cards = [r for r in rows if r["group"] == "card"]
    funnel = doc.get("funnel") if isinstance(doc.get("funnel"), dict) else {}
    universe = doc.get("universe") if isinstance(doc.get("universe"), dict) else {}
    coverage = {"names_n": funnel.get("names"), "funnel": dict(funnel), "qualified_n": doc.get("qualified_n"),
                "cards_n": len(cards), "not_shown_over_max": doc.get("not_shown_over_max"),
                "blocked_by_market_n": len([r for r in rows if r["group"] == "blocked_by_market"]),
                "needs_deal_check_n": len([r for r in rows if r["group"] == "needs_deal_check"]),
                "universe_n": universe.get("n"), "no_label_n": universe.get("no_label_n"),
                "coverage_known": isinstance(funnel.get("names"), int)}
    head = {**header, "empty_reason": doc.get("empty_reason"), "concentration": doc.get("concentration"),
            "gates": doc.get("gates"), "groups": [g for g, _ in ANT_GROUPS]}
    stamp = f"{header['snapshot_id']}|{header['built_at']}"

    def make_data(sl: list, page: dict) -> dict:
        return {**head, "rows": sl, "page": page}

    served, page, data = _page(board, rows, lambda x: f"{x.get('group')}:{x.get('symbol')}", stamp, limit, body,
                               make_data)
    null_reasons = _ant_head_nulls(head)
    if head.get("empty_reason") is None:
        null_reasons["data.empty_reason"] = ANT_HAS_CARDS if cards else ANT_NO_EMPTY_REASON
    null_reasons.update(_null_reasons(served, {"id": ANT_NO_PIVOT_DATE}))
    return _result("ok" if cards else "empty", data=data, coverage=coverage, freshness=_ant_freshness(header),
                   source=_ant_source(board, rv), notes=_ant_notes(doc, header["measured"]),
                   null_reasons=null_reasons)


def _read_antonacci_industries(rdb, now: datetime, limit: int, body: Optional[dict]) -> dict:
    board = "antonacci_industries"
    doc, early = _ant_snapshot(rdb, board, limit, body)
    if early is not None:
        return early
    if doc.get("state") == ANT_STATE_ERROR:
        return _ant_fault(doc, board, now, limit)
    header = _ant_header(doc, board, now)
    rv, basis = header["rules_version"], header["basis"]
    universe = doc.get("universe") if isinstance(doc.get("universe"), dict) else {}
    every = [r for r in universe.get("industries_all") or [] if isinstance(r, dict)]
    shown = [r for r in doc.get("industries") or [] if isinstance(r, dict)]
    shown_by = {str(r.get("etf")): r for r in shown}
    order = {str(r.get("etf")): i for i, r in enumerate(shown)}
    first = sorted([r for r in every if str(r.get("etf")) in shown_by], key=lambda r: order[str(r.get("etf"))])
    rest = [r for r in every if str(r.get("etf")) not in shown_by]
    rows = [dict(r, shown=str(r.get("etf")) in shown_by, detail=shown_by.get(str(r.get("etf"))),
                 id=ant_industry_id(rv, basis, r)) for r in first + rest]
    coverage = {"industries_n": len(every), "qualifying_n": doc.get("industries_qualifying_n"),
                "shown_n": len(shown), "no_etf_industries_n": len(universe.get("no_etf_industries") or []),
                "no_label_n": universe.get("no_label_n"), "coverage_known": bool(every)}
    head = {**header, "no_etf_industries": universe.get("no_etf_industries")}
    stamp = f"{header['snapshot_id']}|{header['built_at']}"

    def make_data(sl: list, page: dict) -> dict:
        return {**head, "rows": sl, "page": page}

    served, page, data = _page(board, rows, lambda x: x.get("etf"), stamp, limit, body, make_data)
    null_reasons = _ant_head_nulls(head)
    null_reasons.update(_null_reasons(served, {"id": ANT_NO_TREND_DATE, "detail": ANT_NO_DETAIL}))
    return _result("ok" if rows else "empty", data=data, coverage=coverage, freshness=_ant_freshness(header),
                   source=_ant_source(board, rv), notes=_ant_notes(doc, header["measured"]),
                   null_reasons=null_reasons)


_READERS = {"stockfessor": _read_stockfessor, "dual_momentum": _read_dual_momentum,
            "explosive_growth": _read_growth, "antonacci": _read_antonacci,
            "antonacci_industries": _read_antonacci_industries}


def read(rdb, now: datetime, args: dict) -> dict:
    """The `list_board` reader (frozen interface §6). `args`: board (one of BOARDS), limit (default 20), cursor."""
    args = args if isinstance(args, dict) else {}
    board = args.get("board")
    if board not in BOARDS:
        raise _bad("unknown_board", "board must be one of " + ", ".join(BOARDS))
    limit = _limit(args.get("limit"))
    cursor = args.get("cursor") or ""
    if not isinstance(cursor, str):
        raise _bad("bad_type", "cursor must be a string")
    body = _paging().decode(TOOL, {"board": board}, cursor) if cursor else None
    return _READERS[board](rdb, _now(now), limit, body)


def reset_memo() -> None:
    """Tests / a process restart: drop the one Dual Momentum memo entry."""
    _DM_MEMO.clear()


__all__ = ["TOOL", "BOARDS", "DEFAULT_LIMIT", "read", "reset_memo", "growth_disclaimer", "SF_MEASURED", "DM_MEASURED",
           "GROWTH_REBUILT", "DM_RETURNS_NOTE", "ANT_BOARDS", "ANT_COLL", "ANT_MEASURED", "ant_candidate_id",
           "ant_industry_id"]
