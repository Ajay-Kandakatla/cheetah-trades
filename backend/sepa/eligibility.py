"""One eligibility answer for Dual Momentum v2, Chart Maps, MCP and Antonacci (spec 2026-12-24 §5.2). Pure.

`judge(symbol, frame, facts, at) -> {symbol, as_of, status, reasons[], checks{}, tags[], bars_n}`

STATUS (first match wins)
  1. blocked           any check below blocks; `reasons` = every blocking code, in CODES order
  2. unknown           no closed price frame at `at`, or an input the caller declared (facts "bill" / "spy") is None
  3. needs_deal_check  nothing blocks, every input is there, but nobody reviewed the deal at `at` [his answer 4:
                       "unknown deal status belongs in Needs a Deal Check, never top card"]. Never eligible
  4. eligible

BLOCKING CODES
  etf          on `sepa.etf_universe.ETF_UNIVERSE` (the scan's own list). An ETF is not read for a deal
  deal         `sepa.deal_status.deal_status(symbol, at)` is `pending_target` (cash, stock, mixed, or a deal form whose
               terms are not read) or `completed`; the filing it rests on is in checks["deal"]["evidence"]
  tripwire     `sepa.short_term.deals.tripwire` fired on the closed bars, for a name whose deal is NOT CHECKED (the
               same scope SEPA Short Term gives it; a reviewed record answers the question the tripwire guesses at)
  split        `sepa.short_term.cross.split_read` over the 12-month window says unreadable: a 5× one-day cliff, or a
               split on file (facts "splits") that the price jump matches. An ordinary split in ADJUSTED bars never
               blocks; "possible split" is a tag
  history      under LOOKBACKS["return_12m"] + 1 closed bars, or the last bar older than facts "session"
  liquidity    50-day average dollar volume under the SST-F5 floor, from the same frame (`sepa.adr.liquidity_check`).
               Under 50 bars = unknown, never illiquid
  missing_leg  facts "legs" given (the blended rank) and any of the four LOOKBACKS returns missing
  session_not_read   FAIL CLOSED (R2, 2026-12-25): facts "session" not supplied (or None). Without the house calendar's
               last session the `history` check cannot see a stale frame, so the name can never be eligible
  splits_not_read    FAIL CLOSED (R2, 2026-12-25): facts "splits" not supplied (or None: the read failed, or the caller
               has no reader), OR facts "split_record" not supplied, OR supplied and not SPLIT_RECORD_ON_FILE (the
               name was never looked up in `si_share_basis`, or its lookup failed). Without a splits read the `split`
               check cannot see an unadjusted split, so the name can never be eligible. Refix 2026-12-25: a caller
               that passes no "split_record" is BLOCKED too (it was a tag): the judge cannot tell a name never looked
               up from one looked up and clean, so only the per-name record of `sepa.dual_momentum.read_splits`
               (`SplitsOnFile.records`, or the `SplitRows` it keys every asked name with) lets a name through.
               Tags: "splits not read" + "split lookup not checked"

AS-OF. `at` (None = now; a `date` = 23:59:59 ET, `sepa.deal_status.as_moment`). Every bar dated after the ET day of
`at` is cut before any check; a filing accepted after `at` is invisible. `frame` must already be CLOSED bars
(`sepa.short_term.bars.closed`). A facts "session" after the as-of day is refused (ValueError): it would be look-ahead.

FACTS: session (the last completed session; REQUIRED, absent = blocked session_not_read), splits (si_share_basis
rows of this name, [] = none on file; REQUIRED, absent = blocked splits_not_read + tag "splits not read"), split_record
(one of SPLIT_RECORDS, from `sepa.dual_momentum.read_splits`: was this name looked up at all; REQUIRED, absent =
blocked splits_not_read), legs ({return_1m, return_3m, return_6m, return_12m}), bill, spy (declare an input: None = unknown),
deals_doc (an injected reviewed file: tests and studies).

No fetch, no database, no write. `sepa.short_term` is imported inside the functions only, so importing this module
(or `sepa.scanner`) loads no SEPA Short Term module. Surfaces receive `status` and `reasons` from here and never
recompute them.
"""
from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any, Dict, List, Mapping, Optional

from sepa import deal_status as DS
from sepa.antonacci import momentum as M
from sepa.etf_universe import ETF_UNIVERSE

# ── the answer ────────────────────────────────────────────────────────────────────────────────────────────────────
BLOCKED = "blocked"
UNKNOWN = M.UNKNOWN
NEEDS_DEAL_CHECK = "needs_deal_check"          # == sepa.short_term.filters.NEEDS_DEAL_CHECK (pinned by a test)
ELIGIBLE = M.ELIGIBLE
STATUSES = (BLOCKED, UNKNOWN, NEEDS_DEAL_CHECK, ELIGIBLE)

ETF = "etf"
DEAL = "deal"
TRIPWIRE = "tripwire"
SPLIT = "split"
HISTORY = "history"
LIQUIDITY = "liquidity"
MISSING_LEG = "missing_leg"
SESSION_NOT_READ = "session_not_read"            # fail closed: no house-calendar session supplied (R2, 2026-12-25)
SPLITS_NOT_READ = "splits_not_read"              # fail closed: no splits read, or this name never looked up (R2)
CODES = (ETF, DEAL, TRIPWIRE, SPLIT, HISTORY, LIQUIDITY, MISSING_LEG, SESSION_NOT_READ, SPLITS_NOT_READ)

# reasons of a status that is not `blocked`
NO_FRAME = M.R_NO_FRAME
BILL_NOT_LOADED = M.R_BILL_NOT_LOADED
SPY_NOT_KNOWN = M.R_SPY_MISSING
DEAL_NOT_CHECKED = "deal_not_checked"

DEAL_NOT_CHECKED_TAG = DS.TEXT[DS.NOT_CHECKED]  # "deal not checked"
SPLITS_NOT_READ_TAG = "splits not read"
SESSION_NOT_CHECKED_TAG = "last session not checked"
SPLIT_RECORD_NOT_GIVEN_TAG = "split lookup not checked"      # with a block since the 12-25 refix

# facts "split_record": what `si_share_basis` holds for this ONE name (`sepa.dual_momentum.read_splits` records)
SPLIT_RECORD_ON_FILE = "on_file"                 # a good splits read is stored (rows or none)
SPLIT_RECORD_NONE = "never_looked_up"            # no record, or a record with no splits read
SPLIT_RECORD_FAILED = "lookup_failed"            # a record whose splits read never succeeded
SPLIT_RECORDS = (SPLIT_RECORD_ON_FILE, SPLIT_RECORD_NONE, SPLIT_RECORD_FAILED)
SPLIT_RECORD_TEXT = {SPLIT_RECORD_NONE: "this name was never looked up for splits on file",
                     SPLIT_RECORD_FAILED: "the splits lookup on file for this name failed"}
SPLIT_RECORD_NOT_GIVEN_TEXT = "no per-name splits lookup record given: never-looked-up cannot be told from clean"


class SplitRows(list):
    """One name's split rows WITH its per-name record (`split_record`, one of SPLIT_RECORDS). Minted only by
    `sepa.dual_momentum.read_splits`, which keys EVERY asked name, so a caller that hands the judge facts
    "splits" = `reader(syms).get(sym, [])` carries the record without passing facts "split_record" (refix 2026-12-25:
    the Antonacci build's facts shape). A plain list carries no record: blocked splits_not_read."""

    def __init__(self, rows=(), split_record: Optional[str] = None):
        super().__init__(rows)
        self.split_record = split_record

DEAL_BLOCKS = (DS.PENDING_TARGET, DS.COMPLETED)


# ── small readers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _num(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _day(x) -> date:
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    return date.fromisoformat(str(x)[:10])


def _window_bars() -> int:
    """253: LOOKBACKS["return_12m"] (HOUSE 252) sessions back plus the start bar (`momentum.bars_needed`)."""
    return M.bars_needed()


def _cut(frame, as_of_day: date):
    """The frame with every bar dated after `as_of_day` removed (the date part of the stamp, as SST reads it)."""
    import pandas as pd
    from sepa.short_term import cross as X
    if frame is None or len(frame) == 0:
        return None
    df = frame.copy()
    for col in ("open", "high", "low", "close", "volume"):
        if col not in df.columns:
            df[col] = float("nan")
    df = df[["open", "high", "low", "close", "volume"]]
    df.index = pd.DatetimeIndex(df.index)
    keep = [d <= as_of_day for d in X.days_of(df)]
    df = df[keep]
    return df if len(df) else None


def _check(blocks: bool = False, known: bool = True, text: Optional[str] = None, **detail) -> dict:
    out = {"blocks": bool(blocks), "known": bool(known), "text": text}
    out.update(detail)
    return out


# ── the checks ────────────────────────────────────────────────────────────────────────────────────────────────────
def _etf(sym: str) -> dict:
    hit = sym in ETF_UNIVERSE
    return _check(hit, True, "an ETF, not a stock" if hit else None, source="sepa.etf_universe")


def _deal(sym: str, t: datetime, doc: Optional[dict]) -> dict:
    ds = DS.deal_status(sym, t, doc=doc)
    st = ds["status"]
    return _check(st in DEAL_BLOCKS, st != DS.NOT_CHECKED, ds["text"], status=st, kind=ds["kind"],
                  file_status=ds["file_status"], evidence=ds["evidence"], known_from=ds["known_from"],
                  acquirer=ds["acquirer"], reviewed_at=ds.get("reviewed_at"))


def _tripwire(df, deal_unchecked: bool) -> dict:
    from sepa.short_term import deals as D
    if df is None:
        return _check(False, False, None, fired=None, applies=deal_unchecked)
    if df["high"].isna().all() or df["low"].isna().all():
        return _check(False, False, "no high or low in the bars", fired=None, applies=deal_unchecked)
    tw = D.tripwire(df)
    fired = bool(tw.get("fired"))
    blocks = fired and deal_unchecked
    return _check(blocks, True, D.TRIPWIRE_TEXT if blocks else None, fired=fired, applies=deal_unchecked,
                  leg=tw.get("reason"), a=tw.get("a"), b=tw.get("b"))


def _split(df, facts: Mapping[str, Any]) -> dict:
    from sepa.short_term import cross as X
    from sepa.short_term import filters as F
    if df is None:
        return _check(False, False, None, possible=[], splits_read=("splits" in facts))
    b = X.Bars(df)
    start = max(b.n - _window_bars(), 0)
    sr = X.split_read(b, start, facts.get("splits"))
    tags = [F.SPLIT_TEXT] if sr["possible"] else []
    return _check(sr["unreadable"], True, sr["reason"], possible=sr["possible"], splits_read=("splits" in facts),
                  window_start=b.day(start), tags=tags)


def _history(df, session: Optional[date]) -> dict:
    need = _window_bars()
    n = 0 if df is None else len(df)
    if df is None:
        return _check(False, False, None, bars=0, need=need, last_bar=None, session=None, stale=None)
    from sepa.short_term import cross as X
    last = X.days_of(df)[-1]
    short = n < need
    stale = None if session is None else last < session
    why = []
    if short:
        why.append(f"{n} closed bars: under {need}")
    if stale:
        why.append(f"last closed bar {last.isoformat()} is older than the last session {session.isoformat()}")
    return _check(short or bool(stale), True, "; ".join(why) or None, bars=n, need=need, last_bar=last.isoformat(),
                  session=session.isoformat() if session else None, stale=stale)


def _liquidity(df) -> dict:
    from sepa.adr import liquidity_check
    from sepa.short_term import rules as R
    floor = R.param("SST-F5", "min_dollar_vol")
    period = int(R.param("SST-F5", "period_sessions"))
    if df is None or len(df) < period:
        return _check(False, False, f"under {period} bars: liquidity unknown", floor=floor, period=period,
                      avg_dollar_vol=None)
    tail = df.iloc[-period:]
    if not all(_num(x) is not None for x in tail["close"].tolist() + tail["volume"].tolist()):
        return _check(False, False, "a close or volume is missing: liquidity unknown", floor=floor, period=period,
                      avg_dollar_vol=None)
    lc = liquidity_check(df, min_dollar_vol=floor, period=period)
    low = not lc["liquid"]
    return _check(low, True, f"under ${floor / 1e6:g}M a day ({period}-day average)" if low else None, floor=floor,
                  period=period, avg_dollar_vol=lc["avg_dollar_vol"])


def _legs(facts: Mapping[str, Any]) -> dict:
    if "legs" not in facts:
        return _check(False, True, None, applies=False, missing=[])
    legs = facts.get("legs") or {}
    names = list(M._lookbacks())
    miss = [k for k in names if _num(legs.get(k)) is None]
    return _check(bool(miss), True, ("missing: " + ", ".join(miss)) if miss else None, applies=True, missing=miss)


def _session_cover(session: Optional[date]) -> dict:
    miss = session is None
    return _check(miss, True, "no last session supplied: a stale frame cannot be seen" if miss else None,
                  supplied=not miss)


def _splits_cover(facts: Mapping[str, Any]) -> dict:
    rows = facts.get("splits")
    read = rows is not None
    given = "split_record" in facts
    rec = facts.get("split_record") if given else None
    if not given and isinstance(rows, SplitRows):                # the record rides with the rows (`read_splits`)
        given, rec = True, rows.split_record
    if not read:
        return _check(True, True, "splits on file not read", splits_read=False, record=rec, record_given=given)
    if not given:
        return _check(True, True, SPLIT_RECORD_NOT_GIVEN_TEXT, splits_read=True, record=None, record_given=False)
    if rec != SPLIT_RECORD_ON_FILE:
        text = SPLIT_RECORD_TEXT.get(rec, f"split lookup status not known: {rec!r}")
        return _check(True, True, text, splits_read=True, record=rec, record_given=True)
    return _check(False, True, None, splits_read=True, record=rec, record_given=True)


# ── the answer ────────────────────────────────────────────────────────────────────────────────────────────────────
def judge(symbol: str, frame, facts: Optional[Mapping[str, Any]], at) -> dict:
    """The shared eligibility answer for one name as of `at`. See the module text for the rule."""
    sym = str(symbol or "").strip().upper()
    fx: Mapping[str, Any] = facts or {}
    t = DS.as_moment(at)
    as_of_day = t.astimezone(DS.ET).date()
    session = _day(fx["session"]) if fx.get("session") is not None else None
    if session is not None and session > as_of_day:
        raise ValueError(f"session {session.isoformat()} is after the as-of day {as_of_day.isoformat()}: look-ahead")
    df = _cut(frame, as_of_day)

    checks: Dict[str, dict] = {}
    tags: List[str] = []
    checks[ETF] = _etf(sym)
    is_etf = checks[ETF]["blocks"]
    if is_etf:
        checks[DEAL] = _check(False, True, None, status=None, applies=False)
        checks[TRIPWIRE] = _check(False, True, None, fired=None, applies=False)
    else:
        checks[DEAL] = _deal(sym, t, fx.get("deals_doc"))
        unchecked = checks[DEAL]["status"] == DS.NOT_CHECKED
        checks[TRIPWIRE] = _tripwire(df, unchecked)
        if unchecked:
            tags.append(DEAL_NOT_CHECKED_TAG)
        if checks[TRIPWIRE]["blocks"]:
            tags.append(checks[TRIPWIRE]["text"])
    checks[SPLIT] = _split(df, fx)
    tags.extend(checks[SPLIT].pop("tags", []))
    checks[HISTORY] = _history(df, session)
    checks[LIQUIDITY] = _liquidity(df)
    checks[MISSING_LEG] = _legs(fx)
    checks[SESSION_NOT_READ] = _session_cover(session)
    if checks[SESSION_NOT_READ]["blocks"]:
        tags.append(SESSION_NOT_CHECKED_TAG)
    checks[SPLITS_NOT_READ] = _splits_cover(fx)
    if checks[SPLITS_NOT_READ]["blocks"]:
        tags.append(SPLITS_NOT_READ_TAG)
        if checks[SPLITS_NOT_READ]["splits_read"] and not checks[SPLITS_NOT_READ]["record_given"]:
            tags.append(SPLIT_RECORD_NOT_GIVEN_TAG)

    blocking = [c for c in CODES if checks[c]["blocks"]]
    missing = []
    if df is None:
        missing.append(NO_FRAME)
    if "bill" in fx and fx.get("bill") is None:
        missing.append(BILL_NOT_LOADED)
    if "spy" in fx and fx.get("spy") is None:
        missing.append(SPY_NOT_KNOWN)
    if blocking:
        status, reasons = BLOCKED, blocking
    elif missing:
        status, reasons = UNKNOWN, missing
    elif not is_etf and checks[DEAL]["status"] == DS.NOT_CHECKED:
        status, reasons = NEEDS_DEAL_CHECK, [DEAL_NOT_CHECKED]
    else:
        status, reasons = ELIGIBLE, []
    return {"symbol": sym, "as_of": t.isoformat().replace("+00:00", "Z"), "status": status, "reasons": reasons,
            "checks": checks, "tags": list(dict.fromkeys(tags)), "bars_n": 0 if df is None else len(df)}


__all__ = ["judge", "STATUSES", "BLOCKED", "UNKNOWN", "NEEDS_DEAL_CHECK", "ELIGIBLE", "CODES", "ETF", "DEAL",
           "TRIPWIRE", "SPLIT", "HISTORY", "LIQUIDITY", "MISSING_LEG", "NO_FRAME", "BILL_NOT_LOADED",
           "SPY_NOT_KNOWN", "DEAL_NOT_CHECKED", "DEAL_NOT_CHECKED_TAG", "SPLITS_NOT_READ_TAG",
           "SESSION_NOT_CHECKED_TAG", "DEAL_BLOCKS", "SESSION_NOT_READ", "SPLITS_NOT_READ",
           "SPLIT_RECORD_NOT_GIVEN_TAG", "SPLIT_RECORD_ON_FILE", "SPLIT_RECORD_NONE", "SPLIT_RECORD_FAILED",
           "SPLIT_RECORDS", "SPLIT_RECORD_NOT_GIVEN_TEXT", "SplitRows"]
