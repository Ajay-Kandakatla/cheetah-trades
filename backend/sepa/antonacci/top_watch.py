"""Antonacci tab: "Top 10 to watch" (2026-12-25). WATCH ONLY. It is not a card, passes no gate and feeds no lane, push,
MCP or feed; no trading module reads it (source-guard test).

Why (Ajay, 2026-12-25): "It just a bunch of tickets alphabetically I was expecting a watch list of entry list for me like
top 10 or soemthing".

PURE: every read is handed in (`load` is one find, made only for the stocks of the groups that pass; the build hands in
`reads`, the same answers kept in its memo, and no load). No fetch, no write, no clock. No new rule and no new number; each piece is an engine this app already has:
  group     the stock's house industry label (`GROUP_OF_LABEL`), or the app's own cybersecurity theme list
            (`supply_demand.sectors`, id "cybersecurity", read and never copied) with BUG. OUR label or list, not the
            fund's verified holdings: every row says so
  fund      in trend (`channel.qualifies` on its `channel.live_state`) and 12-1 above SPY's over the same window
  stock     12-1 (`momentum.series_momentum`) above SPY's; dollar volume = SEPA Short Term's own F5 measure and floor
            (`short_term.build.liquidity`)
  setup     the SEPA Short Term rows read by `candidates._row_read`, in `candidates._best` order: the first Ready one,
            else the first Almost one. A broken setup never hides a near one on the same stock; the best row's own
            reason counts the stock only when no row qualifies. Buy level and stop are the chosen row's own
  ready     every SEPA Short Term cap but the market and the missing deal check is clear. A possible split is a cap
            here too: the buy level and stop may be on the wrong price scale
  almost    a Watch row whose own buy level is not crossed, not extended, stop not hit, with exactly ONE reason left
            besides those two. That one reason may be an EARLIER breakout that failed inside the setup
A known pending or completed deal target is never listed. A deal that is not checked is served with `deal_ok` False and
SEPA Short Term's own words.

THE CLOSED ROW (S2-3, S2-4; badge 2026-12-26). `tag` = exactly one, the first that applies (`tag_of`):
  "Check deal"                 the deal is not checked
  "Watch only", "Almost"       the setup is not done: splits not proven, else one thing left
  "Setup ready — watch only"  the setup is done, and any of splits, Treasury bill, fund holdings or market is not known or
                               does not pass (his words: "even when technical scores pass but bills/holdings are
                               unavailable")
  "Ready"                      the setup is done and every one of those is True. A missing input is never True
The tag speaks of the daily structure only: not of a swing card (its own gates) and not of an hourly or 5-minute entry.
`holding` = the words of the "Holding it back" column: where the SETUP stands ("setup done", or the one thing missing),
then what is this stock's own (deal, then the caution: why the default SEPA Short Term page hides the row,
`candidates._hidden_on_sst`; nothing is dropped for it), then splits, bill and holdings. The word Ready is never there.
BILL = `momentum.absolute_check` of the stock against the bill. HOLDINGS = `holdings.Answer.verified`. Both are handed in.

RISK is measured from the buy level while the setup waits. Once it broke out (`setup_state` buy_ready) it is SEPA Short
Term's own `stop_pct`, measured from the last close.

WHAT "ALMOST" CANNOT SEE. Only cap codes and the cross read's own fields say what is left (`_left`). The detectors' own
pattern parts ("no volatility contraction", "volume not dried up", ...) are served as words with no code. Such a row is
never guessed at: it is not listed, and is counted under `D_NO_CODE`.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from sepa import deal_status as DS
from sepa.antonacci import candidates as CAND
from sepa.antonacci import channel as C
from sepa.antonacci import holdings as HD
from sepa.antonacci import market as MK
from sepa.antonacci import momentum as M

MAX_ROWS = 10                                    # his ask: "like top 10"

# ── groups: OUR label -> (group, fund) ───────────────────────────────────────────────────────────────────────────
THEME_ID, THEME_GROUP, THEME_FUND = "cybersecurity", "Cybersecurity", "BUG"
_REITS = ("REITs", "RWR")
GROUP_OF_LABEL: Dict[str, Tuple[str, str]] = {
    "Biotechnology": ("Biotech", "XBI"),
    "Semiconductors": ("Chips", "XSD"),
    "Telecom Services": ("Telecom", "IYZ"),
    "Oil & Gas Midstream": ("Midstream", "MLPX"),
    "Drug Manufacturers - General": ("Pharma", "XPH"),
    "Drug Manufacturers - Specialty & Generic": ("Pharma", "XPH"),
    "REIT - Residential": ("Residential REITs", "REZ"),
    "REIT - Industrial": ("Industrial REITs", "INDS"),
    "REIT - Diversified": _REITS,
    "REIT - Healthcare Facilities": _REITS,
    "REIT - Hotel & Motel": _REITS,
    "REIT - Office": _REITS,
    "REIT - Retail": _REITS,
    "REIT - Specialty": _REITS,
}
GROUPS: Tuple[Tuple[str, str], ...] = tuple(dict.fromkeys([(THEME_GROUP, THEME_FUND), *GROUP_OF_LABEL.values()]))
FUNDS: Tuple[str, ...] = tuple(dict.fromkeys(f for _g, f in GROUPS))
SOURCE_LABEL, SOURCE_THEME = "house industry label", "house theme list"
GROUP_NOTE = {SOURCE_LABEL: "our industry label, not the fund's verified holdings",
              SOURCE_THEME: "our theme list, not the fund's verified holdings"}

# ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
READY, ALMOST = "ready", "almost"
FOOTER = "Research, not tested. Not a buy list."
SPLIT_PROVEN, SPLIT_NOT_PROVEN = "split history proven", "split history not proven"
TAG_DEAL, TAG_WATCH, TAG_ALMOST, TAG_READY = "Check deal", "Watch only", "Almost", "Ready"
TAG_SETUP = "Setup ready — watch only"                   # Dot's exact words (2026-12-26)
TAGS = (TAG_DEAL, TAG_WATCH, TAG_ALMOST, TAG_SETUP, TAG_READY)
SETUP_DONE, SPLIT_SHORT = "setup done", "splits not proven"
BILL_PASSED, BILL_FAILED = "12-1 above the Treasury bill", "12-1 not above the Treasury bill"
BILL_UNKNOWN = "Treasury-bill check not known"
_BILL_WHY = {M.R_BILL_NOT_LOADED: MK.BILL_NOT_LOADED_TEXT, M.R_PRICE_NOT_ABOVE_BILL: BILL_FAILED,
             M.R_BELOW_BILL: BILL_FAILED}
NOT_BUILT = "Top 10 not built: {why}"
NOT_LISTED_TEXT = "{sym} is not on the Top 10 list now: no chart."
NO_CHART_TEXT = "No daily bars on file for {sym}: no chart."
NO_SCAN = "no SEPA scan on file"
SESSION_NOT_KNOWN = "the last session is not known"
SPY_NOT_KNOWN = "SPY 12-1 not known"
SST_NOT_READY = "SEPA Short Term list not ready"
NONE_LEFT = "No stock passes today."

D_FUND_NOT_READ = "fund not read"
D_FUND_NO_TREND = "fund not in trend"
D_FUND_UNDER_SPY = "fund 12-1 not above SPY"
D_NO_BARS = "no bars"
D_NO_MOM = "12-1 not known"
D_UNDER_SPY = "12-1 not above SPY"
D_VOL_UNKNOWN = "dollar volume not known"
D_VOL_LOW = "dollar volume under the floor"
D_NO_SETUP = "no setup"
D_DEAL = "deal target"
D_STOP_HIT = "stop already hit"
D_EXTENDED = "extended"
D_BROKE_OUT = "already broke out"
D_TOUCHED = "already traded above the buy level"
D_NOT_WATCH = "setup still forming"
D_MANY = "two or more reasons left"
D_NO_CODE = "a reason left has no code: not judged"
D_BAD_NUMBERS = "buy level or stop not usable"
D_SPLIT = "possible split: buy level and stop not sure"
D_CAPPED = "a SEPA Short Term cap still holds it"

# reasons the cross read's own fields name (SEPA Short Term gives them no cap code)
L_DISTANCE, L_FAILED = "distance", "failed_breakout"
FAILED_TEXT = "an earlier breakout failed"         # only when its two dates are not served
DISTANCE_UNKNOWN = "distance not known"

_f = CAND._f


def _r(x: Any, k: int = 2) -> Optional[float]:
    v = _f(x)
    return None if v is None else round(v, k)


# ── groups and funds ─────────────────────────────────────────────────────────────────────────────────────────────
def theme_symbols() -> frozenset:
    """The app's own cybersecurity theme list, read at call time."""
    from supply_demand.sectors import SECTOR_BY_ID
    return frozenset(str(s).upper() for s in SECTOR_BY_ID[THEME_ID]["sp_tickers"])


def group_of(symbol: str, label: Optional[str], theme: frozenset) -> Optional[dict]:
    """{group, fund, group_source}; the theme list comes first, so a cyber name reads BUG and never its software
    label's fund. None = no group here."""
    if symbol in theme:
        return {"group": THEME_GROUP, "fund": THEME_FUND, "group_source": SOURCE_THEME}
    got = GROUP_OF_LABEL.get(label or "")
    return None if got is None else {"group": got[0], "fund": got[1], "group_source": SOURCE_LABEL}


def pool(scan_rows: Sequence[Mapping]) -> Dict[str, dict]:
    """{symbol: its group}, stocks only."""
    from sepa.etf_universe import ETF_UNIVERSE
    theme = theme_symbols()
    out: Dict[str, dict] = {}
    for row in scan_rows:
        sym = str((row or {}).get("symbol") or "").strip().upper()
        if not sym or sym in out or row.get("is_etf") or sym in ETF_UNIVERSE:
            continue
        g = group_of(sym, row.get("industry"), theme)
        if g is not None:
            out[sym] = g
    return out


def read_funds(frames: Mapping[str, Any], sessions: Sequence[date]) -> Dict[str, dict]:
    """{fund: {state, momentum}} from closed daily frames, through the two shared engines."""
    return {f: {"state": C.live_state(f, frames.get(f), sessions=sessions),
                "momentum": M.series_momentum(f, frames.get(f), sessions)} for f in FUNDS}


def _beats(a: Optional[M.SeriesMomentum], spy: M.SeriesMomentum) -> Optional[bool]:
    """12-1 above SPY's over the SAME window; None = not known (another window is not known, never a pass)."""
    if a is None or a.window != spy.window or _f(a.mom_12_1) is None or _f(spy.mom_12_1) is None:
        return None
    return M.difference(a.price, spy.price) > 0


def _fund_block(read: Optional[Mapping], spy: M.SeriesMomentum) -> Optional[str]:
    """Why the fund's stocks are not listed; None = they may be."""
    st = (read or {}).get("state") or {}
    if st.get("state") not in (C.ACTIVE, C.INACTIVE):
        return D_FUND_NOT_READ
    if not C.qualifies(st):
        return D_FUND_NO_TREND
    beats = _beats((read or {}).get("momentum"), spy)
    if beats is None:
        return D_FUND_NOT_READ
    return None if beats else D_FUND_UNDER_SPY


def _blocks(funds: Mapping[str, Mapping], spy: M.SeriesMomentum) -> Dict[str, Optional[str]]:
    return {f: _fund_block(funds.get(f), spy) for f in FUNDS}


def wanted(scan_rows: Sequence[Mapping], funds: Mapping[str, Mapping], spy: M.SeriesMomentum) -> List[str]:
    """The stocks whose group passes: the only ones whose bars are read."""
    blocked = _blocks(funds, spy)
    return sorted(s for s, g in pool(scan_rows).items() if blocked[g["fund"]] is None)


# ── the stock's own read (bars only: the build keeps it in its memo) ─────────────────────────────────────────────
def own_read(sym: str, frame: Any, *, sessions: Sequence[date], spy: M.SeriesMomentum) -> Tuple[Optional[float],
                                                                                                Optional[str]]:
    """(12-1, None) when the stock beats SPY and trades enough, else (None, why it is not listed)."""
    from sepa.short_term import build as SB
    if frame is None or len(frame) == 0:
        return None, D_NO_BARS
    sm = M.series_momentum(sym, frame, sessions)
    beats = _beats(sm, spy)
    if beats is None:
        return None, D_NO_MOM
    if not beats:
        return None, D_UNDER_SPY
    try:
        liq = SB.liquidity(frame)
    except ValueError:                                     # no volume on any bar: one name never sinks the list
        return None, D_VOL_UNKNOWN
    if liq["liquid"] is not True:
        return None, D_VOL_LOW if liq["known"] else D_VOL_UNKNOWN
    return _f(sm.mom_12_1), None


# ── the setup ────────────────────────────────────────────────────────────────────────────────────────────────────
def _failed_text(held: Mapping) -> str:
    """'broke out 12-16, failed 12-18' from the cross read's own dates."""
    out, back = CAND._mmdd(held.get("first_cross")), CAND._mmdd(held.get("failed_on"))
    return f"broke out {out}, failed {back}" if out and back else FAILED_TEXT


def _skip_codes() -> frozenset:
    """The caps this list does not count: the market, the missing deal check and its tripwire tag."""
    F, _ = CAND._sst()
    return frozenset((F.C_REGIME, F.C_UNCHECKED, F.C_TRIP))


def _left(row: Mapping) -> Tuple[Dict[str, str], int]:
    """({code: short words} still holding a Watch row besides the market and the missing deal check, how many of the
    detector's reasons have no code). Codes come from SEPA Short Term's caps and the cross read's own fields. The
    reason words are never read for meaning: a cap's own copy is taken off the list and the rest are only COUNTED, so
    a part this function cannot name always blocks and never lets a row in."""
    F, R = CAND._sst()
    from sepa.short_term import cross as X
    caps = row.get("caps") or []
    skip = _skip_codes()
    left = {c["code"]: c["text"] for c in caps if c["code"] not in skip}
    cx = row.get("cross") or {}
    named = 0
    if cx.get("stop_valid") is False:
        named += 1
        left.setdefault(F.C_NOSTOP, F.NO_STOP_TEXT)
    if cx.get("holds_failed_breakout"):
        named += 1
        left[L_FAILED] = _failed_text(cx["holds_failed_breakout"])
    dist = _f(cx.get("dist_pct"))
    window = R.param("SST-STATE", "ready_window_pct")
    if row.get("state_detected") == F.WATCH and (dist is None or not X.le(-dist, window)):
        named += 1
        left[L_DISTANCE] = DISTANCE_UNKNOWN if dist is None else f"too far below the buy level (over {window:g}%)"
    coded = {c["text"] for c in caps} | {F.MARKET_ONLY_TEXT}
    words = [x for x in row.get("reasons") or [] if x not in coded]
    return left, abs(len(words) - named)


def _setup_status(best: Mapping) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """(ready | almost | None, the one thing missing, why it is not listed)."""
    F, _ = CAND._sst()
    from sepa.short_term import cross as X
    row = best["row"]
    codes = {c["code"] for c in row.get("caps") or []}
    if best["ready"]:
        held = codes - _skip_codes()              # `filters.cap` leaves a possible split out of its Ready decision
        return (None, None, D_SPLIT if F.C_SPLIT in held else D_CAPPED) if held else (READY, None, None)
    if best["struct"] != F.WATCH:
        return None, None, D_NOT_WATCH
    cross = (row.get("cross") or {}).get("state")
    if cross == X.STOP_BROKEN:
        return None, None, D_STOP_HIT
    if F.C_EXT in codes:
        return None, None, D_EXTENDED
    if cross in (X.CROSSED, X.CROSSED_AND_LOST):
        return None, None, D_BROKE_OUT
    if cross == X.TOUCHED:
        return None, None, D_TOUCHED
    if cross != X.NOT_CROSSED:
        return None, None, D_NO_CODE
    left, uncoded = _left(row)
    if len(left) + uncoded >= 2:
        return None, None, D_MANY
    if uncoded or not left:
        return None, None, D_NO_CODE
    return ALMOST, next(iter(left.values())), None


def _in_best_order(reads: Sequence[dict]) -> List[dict]:
    """Every read in `candidates._best` order: its own choice, taken again and again. The order is never copied here."""
    left, out = list(reads), []
    while left:
        top = CAND._best(left)
        out.append(top)
        left = [x for x in left if x is not top]
    return out


def _choose(reads: Sequence[dict]) -> Optional[Tuple[dict, Optional[str], Optional[str], Optional[str]]]:
    """(the read to show, status, missing, why not): the first Ready, else the first Almost, else the best read with
    its own reason. None = no read. `_best` puts every ready read first, so the first that qualifies is that one."""
    judged = [(b, *_setup_status(b)) for b in _in_best_order(reads)]
    if not judged:
        return None
    return next((j for j in judged if j[1] is not None), judged[0])


def _deal_text(best: Mapping) -> str:
    """The deal words. Not checked = the SEPA Short Term row's own cap text, which names a review that could not be
    dated against this setup. Read from the served row: `candidates.recap_checked` takes that cap off the shown one."""
    F, _ = CAND._sst()
    if not best["deal"]["ok"]:
        for c in best["served_row"].get("caps") or []:
            if c.get("code") == F.C_UNCHECKED and c.get("text"):
                return c["text"]
    return best["deal"]["text"]


def _known_deal(rows: Sequence[Mapping]) -> bool:
    """A reviewed record names it a pending or completed target (any cap code of a deal on file counts too)."""
    F, _ = CAND._sst()
    on_file = set(F.DEAL_CODES) - {F.C_UNCHECKED, F.C_TRIP}
    return any(((r.get("deal") or {}).get("check") in (DS.PENDING_TARGET, DS.COMPLETED))
               or any(c.get("code") in on_file for c in r.get("caps") or []) for r in rows)


def _bill_read(check: Any) -> Tuple[bool, str]:
    """(the stock is known to beat the bill, the words). Not handed in = the bill is not loaded."""
    if check is None:
        return False, MK.BILL_NOT_LOADED_TEXT
    if not isinstance(check, M.Check):
        return False, BILL_UNKNOWN
    return (True, BILL_PASSED) if check.state == M.PASS else (False, _BILL_WHY.get(check.reason, BILL_UNKNOWN))


def _held_read(answer: Any, fund: str, sym: str) -> Tuple[bool, str]:
    """`holdings.card_words` of an answer about THIS fund and THIS stock; an answer about another one counts for nothing."""
    if isinstance(answer, HD.Answer) and (answer.fund, answer.ticker) != (fund, sym):
        answer = None
    return HD.card_words(answer)


def tag_of(*, deal_ok: Any = None, split_ok: Any = None, bill_ok: Any = None, holdings_ok: Any = None,
           status: Any = None, regime: Any = None) -> str:
    """The closed row's one tag. Only True counts: anything missing or not known reads the cautious way."""
    F, _ = CAND._sst()
    if deal_ok is not True:
        return TAG_DEAL
    if status != READY:
        return TAG_ALMOST if status == ALMOST and split_ok is True else TAG_WATCH
    clear = split_ok is True and bill_ok is True and holdings_ok is True and regime == F.REGIME_OK
    return TAG_READY if clear else TAG_SETUP


def _caution(best: Mapping, regime: str) -> Optional[str]:
    """'RS 65': why the default SEPA Short Term page hides this row, in the cards' own words. None = it shows it."""
    said = CAND._hidden_on_sst(best["served_row"], regime)
    return said.partition(": ")[2] or said if said else None


def _read_stock(sym: str, g: Mapping, own: Tuple[Optional[float], Optional[str]], *, rows, deal_checks, at, regime,
                split_proof, bill_check, holdings) -> Tuple[Optional[dict], Optional[str]]:
    """(row, None) or (None, why it is not listed). `own` = `own_read`."""
    F, R = CAND._sst()
    mom, why = own
    if why is not None:
        return None, why
    if _known_deal(rows):
        return None, D_DEAL
    got = _choose([CAND._row_read(x, sym, None, deal_checks, at, regime) for x in rows])
    if got is None:
        return None, D_NO_SETUP
    best, status, missing, why = got
    if status is None:
        return None, why
    row = best["row"]
    pivot, stop, close = _f(row.get("pivot")), _f(row.get("stop")), _f(row.get("last_close"))
    if pivot is None or stop is None or close is None or not (0 < stop < pivot) or close <= 0:
        return None, D_BAD_NUMBERS
    risk = _f(row.get("stop_pct")) if best["struct"] == F.BUY_READY else (pivot - stop) / pivot * 100
    if risk is None:
        return None, D_BAD_NUMBERS
    rid = row.get("rule")
    proven = split_proof is not None and split_proof(sym) is True
    deal_ok, caution = best["deal"]["ok"] is True, _caution(best, regime)
    bill_ok, bill_text = _bill_read(None if bill_check is None else bill_check(sym))
    held_ok, held_text = _held_read(None if holdings is None else holdings(g["fund"], sym), g["fund"], sym)
    holding = [SETUP_DONE if status == READY else missing, None if deal_ok else CAND.DEAL_NOT_CHECKED, caution,
               None if proven else SPLIT_SHORT, None if bill_ok else bill_text,
               None if held_ok else HD.NOT_VERIFIED_TEXT]
    return {"symbol": sym, "group": g["group"], "fund": g["fund"], "group_source": g["group_source"],
            "group_note": GROUP_NOTE[g["group_source"]], "close": close, "buy_above": pivot, "stop": stop,
            "risk_pct": _r(risk), "to_go_pct": _r((pivot / close - 1) * 100),
            "mom_12_1": mom, "setup": R.RULES[rid]["title"] if rid in R.RULES else rid, "rule": rid,
            "setup_state": best["struct"], "status": status, "missing": missing,
            "tag": tag_of(deal_ok=deal_ok, split_ok=proven, bill_ok=bill_ok, holdings_ok=held_ok, status=status,
                          regime=regime),
            "holding": [x for x in holding if x], "caution": caution,
            "deal_ok": deal_ok, "deal_text": _deal_text(best),
            "split_ok": proven, "split_text": SPLIT_PROVEN if proven else SPLIT_NOT_PROVEN,
            "bill_ok": bill_ok, "bill_text": bill_text, "holdings_ok": held_ok, "holdings_text": held_text}, None


# ── the list ─────────────────────────────────────────────────────────────────────────────────────────────────────
def market_line(market: Optional[Mapping]) -> dict:
    F, _ = CAND._sst()
    st = F.regime_state((market or {}).get("state"))
    return {"state": st, "text": {F.REGIME_CORRECTION: "Market in correction: wait. Watch only.",
                                  F.REGIME_OK: "Market not in correction. Watch only."}.get(
                                      st, "Market state not known: watch only.")}


def empty(reason: str, *, session: Optional[date] = None, market: Optional[Mapping] = None) -> dict:
    """The served block with no row and one plain reason."""
    return {"as_of": session.isoformat() if session else None, "rows": [], "n_ready": 0, "n_almost": 0,
            "market": market_line(market), "pool_n": 0, "dropped": {}, "groups": [], "reason": reason, "text": reason}


def build(*, scan_rows: Optional[Sequence[Mapping]], load: Optional[Callable[[List[str]], Mapping[str, Any]]] = None,
          session: Optional[date], sessions: Sequence[date], spy: Optional[M.SeriesMomentum],
          funds: Mapping[str, Mapping], sst_rows: Optional[Mapping[str, List[dict]]], market: Optional[Mapping],
          deal_checks: Sequence[dict], at: datetime, sst_reason: Optional[str] = None,
          split_proof: Optional[Callable[[str], bool]] = None,
          bill_check: Optional[Callable[[str], Optional[M.Check]]] = None,
          holdings: Optional[Callable[[str, str], Optional[HD.Answer]]] = None,
          reads: Optional[Mapping[str, Tuple[Optional[float], Optional[str]]]] = None) -> dict:
    """The served block. `load(symbols)` -> {symbol: CLOSED daily frame}, called at most once; or `reads` =
    {symbol: `own_read`} already made (then nothing is loaded; a name missing there has no bars). `funds` = `read_funds`.
    `sst_rows` = `candidates.sst_rows_by_symbol` of this session's reply, None = that list is not ready.
    `split_proof(symbol)` is True only when the split history of the 12-1 window is proven; not given = not proven.
    `bill_check(symbol)` = the stock against the bill; not given = the bill is not loaded. `holdings(fund, symbol)` = the
    issuer-list answer; not given = not verified.

    `pool_n` = every stock in a group; `n_ready` / `n_almost` = all that pass, before the cut to ten;
    pool_n = n_ready + n_almost + the sum of `dropped`. `mom_12_1` is a fraction; `*_pct` are percents. A row with
    `setup_state` buy_ready already broke out: its `to_go_pct` is negative, so the page prints words, not that number."""
    def none(reason: str) -> dict:
        return empty(reason, session=session, market=market)

    out = {**none(FOOTER), "reason": None}
    if scan_rows is None:
        return none(NO_SCAN)
    if session is None or not sessions or sessions[-1] != session:
        return none(SESSION_NOT_KNOWN)
    if spy is None or _f(spy.mom_12_1) is None:
        return none(SPY_NOT_KNOWN)
    if sst_rows is None:
        return none(SST_NOT_READY + (f": {sst_reason}" if sst_reason else ""))

    names = pool(scan_rows)
    blocked = _blocks(funds, spy)
    for group, fund in GROUPS:
        rd = funds.get(fund) or {}
        st, sm = rd.get("state") or {}, rd.get("momentum")
        out["groups"].append({
            "group": group, "fund": fund, "n": sum(1 for g in names.values() if g["group"] == group),
            "listed": blocked[fund] is None, "reason": blocked[fund], "in_trend": C.qualifies(st),
            "trend_since": st.get("entry_date"), "mom_12_1": None if sm is None else _f(sm.mom_12_1),
            "spy_12_1": _f(spy.mom_12_1)})
    dropped: Dict[str, int] = {}

    def leave_out(why: str) -> None:
        dropped[why] = dropped.get(why, 0) + 1

    alive = []
    for sym in sorted(names):
        if blocked[names[sym]["fund"]] is None:
            alive.append(sym)
        else:
            leave_out(blocked[names[sym]["fund"]])
    if reads is None:
        frames = (load(alive) or {}) if alive and load is not None else {}
        reads = {s: own_read(s, frames.get(s), sessions=sessions, spy=spy) for s in alive}
    regime = out["market"]["state"]
    found: List[dict] = []
    for sym in alive:
        row, why = _read_stock(sym, names[sym], reads.get(sym) or (None, D_NO_BARS), rows=sst_rows.get(sym) or [],
                               deal_checks=deal_checks, at=at, regime=regime, split_proof=split_proof,
                               bill_check=bill_check, holdings=holdings)
        if row is None:
            leave_out(why)
        else:
            found.append(row)
    found.sort(key=lambda r: (r["status"] != READY, -r["mom_12_1"], r["symbol"]))
    out.update(rows=[{"rank": i, **r} for i, r in enumerate(found[:MAX_ROWS], 1)],
               n_ready=sum(r["status"] == READY for r in found), n_almost=sum(r["status"] == ALMOST for r in found),
               pool_n=len(names), dropped=dict(sorted(dropped.items(), key=lambda kv: (-kv[1], kv[0]))))
    return out if found else {**out, "reason": NONE_LEFT, "text": NONE_LEFT}


__all__ = ["build", "empty", "wanted", "own_read", "tag_of", "TAGS", "pool", "group_of", "read_funds", "theme_symbols", "market_line", "GROUP_OF_LABEL", "GROUPS",
           "FUNDS", "MAX_ROWS", "READY", "ALMOST", "FOOTER"]
