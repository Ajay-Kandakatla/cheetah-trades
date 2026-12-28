"""🥇 Luk short research — one read-only run: stored claims in, one Report out (spec §3.7, 2026-12-27). UNMEASURED.

`run(ro, now=…)` joins the ledger's own rows to their saved bars, judges the context at the trigger, replays every exit
variant from the ledger's fill and compares. A claim always keeps its ledger row: when its context or its replay fails,
that part is empty, the fault is named in `errors`, and the others still run. A context the recorder stored at the
trigger is used as it is, levels included, never judged again.

Report = {as_of, span, fingerprints, ledger_counts, rows: [Row], screen: [ContextResult], compare, parity, errors}
Row    = {id, date, symbol, setup, trigger, stop, fill_px, fill_t, r_usd, dup_of,
          ledger: {state, r, r_now, exit_px, exit_date, exit_t, through_date, graded},
          context, context_basis "recorded" | "rebuilt" | None, late, old_rules, levels,
          exits: {variant: ExitResult}, costs: {variant | "ledger": cost_of(...) + "grid" | None}}
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from chart_maps.gajjala import store as GS
from chart_maps.gajjala.ledger import ET, UTC, _D, _as_date, _aware, _num
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from chart_maps.luk import store as LS
from chart_maps.luk import tab as LT
from chart_maps.luk import weekly as W
from chart_maps.luk import weekly_params as WP
from daytrading.data import ET_RTH_OPEN

from . import compare as CP
from . import context as CX
from . import costs as CO
from . import exits as EX
from . import inputs as IN
from . import levels as LV
from . import params as SP

log = logging.getLogger("chart_maps.luk.short_research.pipeline")

SPAN_ALL = LC.LUK_LEDGER_SPANS[-1]
LINE_WORDS = {"short": "SHORT", "stop": "STOP", "cover": "cover", "vwap": "open VWAP"}
LEVEL_WORDS = {LV.KIND_SWING: "low {md}", LV.KIND_WEEKLY: "wk low {md}", LV.KIND_AVWAP: "AVWAP",
               LV.KIND_EMA21: f"{LC.LUK_SHORT_PULLBACK_EMAS[1]} EMA"}    # short: the price stands behind it at the chart's edge
NO_LEVELS = {"state": LV.LV_UNKNOWN, "why": LV.NOT_KNOWN, "levels": [], "sessions_n": 0}


class _Frames:
    """Each symbol's daily frame, read once per run. A read that raises is not remembered: the next name asks again."""

    def __init__(self, read=None):
        self._memo, self._read = {}, read or IN.daily_frame

    def get(self, symbol: Optional[str]) -> tuple:
        if not symbol:
            return None, None
        if symbol not in self._memo:
            self._memo[symbol] = self._read(symbol)
        return self._memo[symbol]


# ── the context of one name ──────────────────────────────────────────────────────────────────────────────────────
def judge(ro, *, symbol: str, setup: str, session, at: datetime, facts, read, trigger, frames, groups: dict) -> tuple:
    """(ContextResult, LevelSet, Gate) from saved data. `at` = the trigger time, or the session's open for a screen; it
    is the only clock. `trigger` None = a screen."""
    session = _as_date(session)
    frame, _at = frames.get(symbol)
    gate = LV.frame_gate(frame=frame, facts=facts, session=session, now=at, splits=IN.split_rows(ro, symbol))
    levels = LV.levels_at(frame=frame, facts=facts, setup=setup, gate=gate)
    kind = IN.instrument_of(symbol, read)
    etf = symbol if kind == IN.SECTOR_ETF else W.sector_etf_for(*groups.get(symbol, (None, None)))[0] \
        if kind == IN.STOCK else None
    result = CX.evaluate(setup=setup, symbol=symbol, session=session, facts=facts, frame=frame, gate=gate, levels=levels,
                         sector_etf=etf, sector_frame=frames.get(etf)[0], bench_frame=frames.get(WP.LUK_WK_BENCH)[0],
                         earnings=IN.earnings_doc(ro, symbol), instrument=kind, trigger=trigger, now=at)
    return result, levels, gate


def _trigger(claim: dict) -> dict:
    """The claim's own trigger, with the detector's saved read of that setup beside it."""
    read = ((claim.get("read") or {}).get("setups") or {}).get(claim["setup"]) or {}
    return {"at": claim["at"], "entry_bar_t": read.get("entry_bar_t"), "trigger": claim["trigger"],
            "stop": claim["stop"], "read": read}


# ── one row ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _ledger_part(claim: dict, cell: dict) -> dict:
    doc = claim.get("doc") if (claim.get("doc") or {}).get("version") == LL.GRADE_VERSION else {}
    w = doc.get("walk") if isinstance(doc.get("walk"), dict) else {}
    is_filled = cell["state"] in CP.LEDGER_FILLED
    return {"state": cell["state"], "r": cell["r"], "r_now": cell["r_now"], "exit_px": _num(w.get("exit_px")),
            "exit_date": w.get("exit_date"), "exit_t": w.get("exit_t"), "last_close": _num(w.get("last_close")),
            "through_date": w.get("through_date"),
            "graded": bool(w.get("through_date")) if is_filled else cell["state"] != "pending"}


def _with_grid(claim: dict, legs: list, open_px: Optional[float]) -> dict:
    return dict(CO.cost_of(claim, legs, open_px=open_px), grid=CO.grid(claim, legs, open_px=open_px))


def _ledger_costs(claim: dict, led: dict) -> Optional[dict]:
    """The ledger's own exit as one cover, or its open short at the stored mark; None while it is not graded."""
    if led["state"] in CP.LEDGER_CLOSED:
        if led["exit_px"] is None:
            return None
        return _with_grid(claim, [{"frac": 1.0, "px": led["exit_px"], "t": led["exit_t"] or led["exit_date"],
                                   "why": EX.STOP if led["state"] == CP.LEDGER_CLOSED[0] else EX.EMA9_CLOSE,
                                   "res": None}], None)
    return _with_grid(claim, [], led["last_close"]) if led["last_close"] is not None else None


def _exit_costs(claim: dict, result: dict, sessions: list) -> Optional[dict]:
    """What the variant pays; a short still on is charged a cover at the last close it was seen at. None when no close
    was seen."""
    if result["state"] == EX.CLOSED:
        return _with_grid(claim, result["legs"], None)
    mark = next((s["close"] for s in sessions if s["date"] == result["known_through"]), None)
    return None if mark is None else _with_grid(claim, result["legs"], mark)


def _row(ro, claim: dict, cell: dict, recorded: Optional[dict], *, now, frames, groups, errors: list) -> tuple:
    """(Row, the claim's sessions). Never raises: a failed part is empty and named in `errors`."""
    def failed(stage: str, exc: Exception) -> None:
        log.warning("luk short research: %s of %s failed: %s", stage, claim["id"], type(exc).__name__)
        errors.append({"id": claim["id"], "stage": stage, "error": type(exc).__name__})

    row = {k: claim[k] for k in ("id", "date", "symbol", "setup", "trigger", "stop", "fill_px", "fill_t")}
    row.update(r_usd=claim["row"].get("r_usd"), dup_of=cell.get("dup_of"), ledger=_ledger_part(claim, cell), context=None,
               context_basis=None, late=False, old_rules=False, levels=NO_LEVELS, exits={}, costs={"ledger": None})
    sessions: list = []
    try:
        if (recorded or {}).get("context"):
            row.update(context=recorded["context"], context_basis=CP.RECORDED, late=recorded.get("late") is not False,
                       old_rules=recorded.get("fingerprint") != SP.fingerprint("context"),
                       levels=recorded["context"].get("levels") or NO_LEVELS)
        elif claim.get("at") is not None:
            ctx, levels, _gate = judge(ro, symbol=claim["symbol"], setup=claim["setup"], session=claim["date"],
                                       at=claim["at"], facts=claim["facts"], read=claim["read"], trigger=_trigger(claim),
                                       frames=frames, groups=groups)
            row.update(context=ctx, context_basis=CP.REBUILT, levels=levels)
    except Exception as exc:                                    # noqa: BLE001 — one claim never costs the others
        failed("context", exc)
    if row["ledger"]["state"] not in CP.LEDGER_FILLED:
        return row, sessions
    try:
        row["costs"]["ledger"] = _ledger_costs(claim, row["ledger"])
    except Exception as exc:                                    # noqa: BLE001
        failed("ledger costs", exc)
    try:
        frame, cached_at = frames.get(claim["symbol"])
        sessions = IN.sessions_for(ro, claim, frame, cached_at, now)
        for key, *_rest in SP.EXIT_VARIANTS:
            row["exits"][key] = EX.simulate(claim, sessions, row["levels"], key)
            row["costs"][key] = _exit_costs(claim, row["exits"][key], sessions)
    except Exception as exc:                                    # noqa: BLE001
        row["exits"], row["costs"] = {}, {"ledger": row["costs"]["ledger"]}
        failed("exits", exc)
    return row, sessions


def _served(items: list) -> list:
    """The ledger's own cells for the claims, its duplicates marked — the calls 🏁 itself makes."""
    docs = {c["id"]: c["doc"] for c in items if c["doc"]}
    out = [LL.cells(c["row"], docs.get(c["id"])) for c in items]
    LL.mark_dups(out, docs, {c["id"]: c["row"] for c in items})
    return out


# ── screens (no trigger) ─────────────────────────────────────────────────────────────────────────────────────────
def _screen_setup(read: dict) -> str:
    """The profile a name without a claim is judged by: the parabolic one when it meets that detector's own first row
    (so many daily ranges over the weekly 9 EMA), else the pullback."""
    ext = _num((read.get("facts") or {}).get("ext_w9_adr"))
    return LV.PARABOLIC if ext is not None and _D(ext) >= _D(LC.LUK_PARABOLIC_ADR_MULT) else LV.PULLBACK


def _screens(ro, *, session, claimed: set, frames, errors: list) -> list:
    """Today's read names with no claim, by symbol, at most SCREEN_MAX. A screen is never an entry and enters no cell."""
    reads = [d for d in ro[LS.SHORT_READS].find({"date": session.isoformat()})
             if d.get("symbol") and d["symbol"] not in claimed]
    reads = sorted(reads, key=lambda d: d["symbol"])[:SP.SCREEN_MAX]
    groups = IN.company_groups(ro, [d["symbol"] for d in reads])
    at = datetime.combine(session, ET_RTH_OPEN, tzinfo=ET).astimezone(UTC)
    out = []
    for d in reads:
        try:
            out.append(judge(ro, symbol=d["symbol"], setup=_screen_setup(d), session=session, at=at, facts=d.get("facts"),
                             read=d, trigger=None, frames=frames, groups=groups)[0])
        except Exception as exc:                                # noqa: BLE001
            log.warning("luk short research: the screen of %s failed: %s", d["symbol"], type(exc).__name__)
            errors.append({"id": GS.key(session, d["symbol"]), "stage": "screen", "error": type(exc).__name__})
    return out


# ── the run ──────────────────────────────────────────────────────────────────────────────────────────────────────
def run(ro, *, now, span: str = SPAN_ALL, with_screen: bool = False) -> dict:
    """The Report over the stored short claims of `span` (an unknown span reads as all). Raises LedgerReadError when the
    claims or the ledger cannot be read. Every claim of the span is judged and replayed: MAX_CLAIMS caps the served list
    (`serve.payload_of`), never what is counted."""
    now = _aware(now)
    today = now.astimezone(ET).date()
    session = LT.session_for(now)[0]                            # what 🏁 around the fold calls "today"
    record = LL.record_sessions(max(session, today))
    want = {d.isoformat() for d in LL.span_sessions(span, session, record)}
    every = IN.claims(ro, sessions=record, now=now)
    weeks = LL.entry_weeks([LL.cells(c["row"], c["doc"]) for c in every])
    items = [c for c in every if c["date"] in want]
    served = _served(items)
    recorded = IN.recorded_contexts(ro, sorted(want))
    groups = IN.company_groups(ro, [c["symbol"] for c in items])
    frames, errors = _Frames(), []
    rows = [_row(ro, c, cell, recorded.get(c["id"]), now=now, frames=frames, groups=groups, errors=errors)[0]
            for c, cell in zip(items, served)]
    screen = _screens(ro, session=today, claimed={c["symbol"] for c in every if c["date"] == today.isoformat()},
                      frames=frames, errors=errors) if with_screen else []
    return {"as_of": now.isoformat(), "span": span if span in LC.LUK_LEDGER_SPANS else SPAN_ALL,
            "fingerprints": {p: SP.fingerprint(p) for p in ("context", "exit")},
            "ledger_counts": LL.counts_of(served, weeks, side=LL.SIDE_SHORT)[0], "rows": rows, "screen": screen,
            "compare": CP.compare(rows), "parity": CP.parity(rows), "errors": errors}


# ── one claim, to draw ───────────────────────────────────────────────────────────────────────────────────────────
def _chart_bars(minute: Optional[dict], read: Optional[dict]) -> list:
    """One session's 5-minute bars as the cards draw them ({t: CLOSE stamp ET, o, h, l, c, v, s?}): the stored tile, else
    the saved minutes through the house resample. Drawing only, so it keeps the hours around the session."""
    tile = ((read or {}).get("tile") or {}).get("bars5")
    if tile:
        return list(tile)
    if not (minute or {}).get("bars"):
        return []
    import pandas as pd
    from chart_maps.support import _frame_bars
    from supply_demand.timeframes import resample_ohlcv
    df = pd.DataFrame(minute["bars"])
    df["ts_utc"] = pd.to_datetime(df["ts_utc"])
    five = resample_ohlcv(df.set_index("ts_utc").sort_index(), "%dmin" % EX.RES_MINUTES[IN.RES_5M])
    return [] if five is None else _frame_bars(five)


def _line(key: str, price, label: Optional[str] = None) -> Optional[dict]:
    p = _num(price)
    return None if p is None else {"key": key, "price": p, "label": label or LINE_WORDS[key]}


def _level_words(lv: dict) -> str:
    words, day = LEVEL_WORDS.get(lv.get("kind")), _as_date(lv.get("date"))
    return words.format(md=f"{day:%m-%d}") if words and day else lv["label"]


def _lines(claim: dict, row: dict) -> list:
    """The fill, the stop, the frozen cover level, and on a parabolic the open VWAP of the read. His daily averages are
    not here: `facts` carries them for `luk.charts.levels`."""
    fill = _num(claim.get("fill_px"))
    out = [_line("short", fill if fill is not None else claim["trigger"]), _line("stop", claim["stop"])]
    if fill is not None and row["levels"]["state"] == LV.LV_OK:
        gap = float(_D(SP.EXIT_L1_MIN_R) * (_D(claim["stop"]) - _D(claim["trigger"])))
        lv = LV.nearest_below(row["levels"]["levels"], fill, min_dist=gap)
        out.append(_line("cover", lv["price"], _level_words(lv)) if lv else None)
    if claim["setup"] == LV.PARABOLIC:
        read = ((claim.get("read") or {}).get("setups") or {}).get(claim["setup"]) or {}
        out.append(_line("vwap", (read.get("facts") or {}).get("vwap")))
    return [x for x in out if x]


def claim_view(ro, claim_id: str, *, now) -> Optional[dict]:
    """One claim to draw: {id, row, facts, sessions: [{date, res, through_t, bars}], lines: [{key, price, label}],
    legs: {variant: [Leg]}, errors}; None when no such claim is stored. Sessions run through the last one any variant
    was seen in."""
    day = _as_date(str(claim_id or "").split("|")[0])
    if day is None:
        return None
    items = IN.claims(ro, sessions=[day], now=now)
    i = next((n for n, c in enumerate(items) if c["id"] == claim_id), None)
    if i is None:
        return None
    claim, cell, errors = items[i], _served(items)[i], []
    row, sessions = _row(ro, claim, cell, IN.recorded_contexts(ro, [day]).get(claim_id), now=_aware(now), frames=_Frames(),
                         groups=IN.company_groups(ro, [claim["symbol"]]), errors=errors)
    held = max([x["sessions"] for x in row["exits"].values()] + [1])
    out = []
    for s in sessions[:held] or [{"date": claim["date"], "res": None, "through_t": None}]:     # never filled: its own day
        minute, read = IN.session_reads(ro, claim["symbol"], s["date"])
        out.append({"date": s["date"], "res": s["res"], "through_t": s["through_t"], "bars": _chart_bars(minute, read)})
    return {"id": claim_id, "row": row, "facts": claim["facts"], "sessions": out, "lines": _lines(claim, row),
            "legs": {k: x["legs"] for k, x in row["exits"].items()}, "errors": errors}


__all__ = ["run", "claim_view", "judge"]
