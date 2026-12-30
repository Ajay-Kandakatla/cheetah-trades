"""Common Watch, BNF 25-day dip (review build, 2026-12-26).

The BNF tab's own memo (`chart_maps.bnf_dip_tab.cached_or_warm`), asked the way its tab asks it: cached closed daily bars,
no fetch, no write. List only, by constant. A signal's trade was measured at THAT close, so a signal row is "observed",
never confirmed and never a top pick; the tab's study numbers are not printed here.

The status word uses the page's one last-closed-session clock (`sst.last_session_iso`), the same as the other three swing
lists. The tab itself moves to the new session at 20:00 ET, so from the close until then this list reads stale."""
from datetime import datetime
from types import SimpleNamespace
from typing import Optional

from common_watch import constants as CC
from common_watch import frames as FR
from common_watch import schema as SC

SIGNAL, DIP = "signal", "watch"                             # = bnf_dip_tab.SECTIONS (pinned by a test)
WORDS = {SIGNAL: "25-day dip, signal candle", DIP: "25-day dip"}
DIP_LABEL = "dip, no signal candle"
WHY_SIGNAL = "the measured trade bought that close"
OLDER_SCAN = "an older scan is shown"
KEEP = ("symbol", "section", "as_of", "entry", "stop", "target", "risk_pct", "dev_pct", "vol_x", "wick_pct", "liquid",
        "missing_sessions")


def default_readers() -> SimpleNamespace:
    from chart_maps import bnf_dip_tab as BT
    from sepa import daily_range as DR
    from sepa import deal_status as DS

    def held_rows(now):
        """The rows of this session's held build. Starts nothing."""
        key = BT.scan_state(now=now)["session"]
        with BT._lock:
            got = [e for k, e in BT._memo.items() if k[0] == key]
        return max(got, key=lambda e: float(e.get("built_ts") or 0)).get("rows") if got else None

    return SimpleNamespace(cached=lambda now: BT.cached_or_warm(now=now), state=lambda now: BT.scan_state(now=now),
                           held_rows=held_rows, deals=DS.load, deals_mtime=FR.deals_mtime, scan_key=BT._cache_key,
                           frames=None, ranges=DR.blocks)


def stamp(now: datetime, rd=None) -> tuple:
    rd = rd or default_readers()
    st = rd.state(now)
    return (st["session"], rd.scan_key(), st["built_ts"], rd.deals_mtime())


def read(now: datetime, rd=None) -> dict:
    rd = rd or default_readers()
    got = rd.cached(now)
    entry = got.get("entry")
    if got.get("state") == "warming":
        raise SC.StillBuilding("still building")
    if got.get("state") != "ready" or not entry:
        raise SC.SourceUnreadable(str(got.get("reason") or "unknown"))
    reads = entry.get("reads") or []
    by_state: dict = {}
    for r in reads:
        by_state[r.get("state")] = by_state.get(r.get("state"), 0) + 1
    doc = rd.deals()
    rows = [{**{k: r.get(k) for k in KEEP}, "deal": FR.deal_of(r["symbol"], now, doc)}
            for r in entry.get("rows") or [] if r.get("section") in (SIGNAL, DIP)]
    return {"session": entry.get("session_iso"), "built_ts": entry.get("built_ts"), "n_names": len(reads),
            "n_ok": by_state.get("ok", 0), "n_stale": by_state.get("stale", 0), "rows": rows,
            "older_scan": bool(got.get("stale_scan"))}


def _row(r: dict, expected: Optional[str]) -> dict:
    from chart_maps import bnf_dip as BD
    sig, sym = r["section"] == SIGNAL, r["symbol"]
    current = expected is not None and r.get("as_of") == expected
    entry, stop = FR.num(r.get("entry")), FR.num(r.get("stop"))
    why, unknown = ([WHY_SIGNAL] if sig else ["no signal candle"]), []
    if not current:
        why.insert(0, f"the read is older than the last session ({FR.mmdd(expected)})")
    if r.get("liquid") is False:
        why.append("thin: under the house dollar-volume floor")
    elif r.get("liquid") is None:
        unknown.append("liquidity unknown")
    if (r.get("missing_sessions") or 0) > 0:
        why.append(f"{r['missing_sessions']} sessions missing in its bars")
    if not sig:
        state, fold, label = "watching", "forming", DIP_LABEL
    elif current:
        state, fold, label = "observed", None, f"signal day closed {FR.mmdd(r.get('as_of'))}"
    else:
        state, fold, label = "missed", "stale", f"older signal day, {FR.mmdd(r.get('as_of'))}"
    if FR.deal_blocks(r["deal"]):
        state, fold, label = "watching", "deal", r["deal"]["text"]
    ev = []
    if state == "observed":                                  # a signal row passed all three of the engine's own tests
        for key, name, val, unit in (("dev", f"{BD.DEV_MIN_PCT:g}% or more under the {BD.SMA_N}-day average",
                                      r.get("dev_pct"), "%"),
                                     ("vol", f"Volume {BD.VOL_MULT:g}x its {BD.VOL_N}-day average or more (ours)",
                                      r.get("vol_x"), "x"),
                                     ("wick", f"Lower wick {BD.WICK_MIN_FRAC * 100:g}% of the range or more (ours)",
                                      r.get("wick_pct"), "%")):
            v = FR.num(val)
            ev.append({"key": key, "label": name, "ok": True, "value": None if v is None else f"{v:g}{unit}"})
    target = FR.num(r.get("target"))
    exit_text = None
    if sig and stop is not None:
        exit_text = f"Stop {FR.px(stop)}." + (f" Target the {BD.SMA_N}-day average, {FR.px(target)}."
                                              if target is not None else "")
    return SC.row(
        setup_key=f"{sym}|bnf|{r.get('as_of')}", strategy=CC.BNF, setup=r["section"], setup_words=WORDS[r["section"]],
        symbol=sym, playbook=CC.PLAYBOOK[CC.BNF], hold="swing", state=state, state_label=label,
        native_state=r["section"], fold=fold, trigger=entry if sig else None, trigger_word="signal close",
        stop=stop if sig else None, risk_pct=FR.num(r.get("risk_pct")) if sig else None, exit_text=exit_text,
        evidence=ev, met=len(ev) or None, checks=len(ev) or None, why_not=why, unknown=unknown,
        missing=[] if sig else ["a signal candle"], deal=r["deal"], as_of=FR.close_iso(r.get("as_of")),
        chart=SC.chart("daily", FR.chart_url(CC.BNF, sym), FR.FRAME_DAILY, FR.FRAME_DAILY_LABEL))


def judge(raw: dict, now: datetime) -> dict:
    from common_watch.adapters import sst
    from supply_demand import key_levels as KL
    expected = sst.last_session_iso(now)
    built_for = FR.day(raw.get("session"))
    through = KL.prev_market_day(built_for).isoformat() if built_for else None
    n, of = raw["n_ok"], raw["n_names"]
    notes = [OLDER_SCAN] if raw.get("older_scan") else []
    if raw.get("n_stale"):
        notes.append(f"{raw['n_stale']:,} names have no bar for {FR.mmdd(through)}")
    fits = expected is not None and through == expected
    if fits and n > 0:
        status, text, trade = "last_session", f"bars through {FR.mmdd(expected)}", expected
    elif fits:                                # the new session's bars have not landed: not "no setup"
        status, text, trade = "stale", f"stale: no name has a bar for {FR.mmdd(expected)}", None
    else:
        status, trade = "stale", through
        text = f"stale: bars through {FR.mmdd(through)}, {FR.mmdd(expected)} is missing"
    return SC.judged(status=status, status_text=text, trade_date=trade, read_at=FR.et_iso(raw.get("built_ts")),
                     coverage={"n": n, "of": of, "text": f"{n:,} of {of:,} names read"},
                     rows=[_row(r, expected) for r in raw["rows"]], notes=notes)


def chart(symbol, setup: Optional[str], now: datetime, rd=None) -> dict:
    from chart_maps import bnf_dip as BD
    rd = rd or default_readers()
    sym = FR.clean_symbol(symbol)
    if sym is None:
        return FR.body(CC.BNF, symbol, setup, state="bad_symbol", reason="not a ticker")
    r = next((x for x in rd.held_rows(now) or [] if x.get("symbol") == sym and x.get("section") in (SIGNAL, DIP)), None)
    if r is None:
        return FR.body(CC.BNF, sym, setup, state="empty", reason=FR.NOT_LISTED)
    lines, marks = [], []
    if r.get("section") == SIGNAL:
        lines = [FR.line(r.get("entry"), "SIGNAL CLOSE", "buy"), FR.line(r.get("stop"), "STOP", "stop"),
                 FR.line(r.get("target"), "TARGET", "target")]
        marks = [{"date": r.get("as_of"), "label": "signal day", "kind": "confirm"}]
    got = FR.daily_tile(sym, now=now, lines=lines, markers=marks, sma_n=BD.SMA_N, frames_fn=rd.frames,
                        ranges_fn=getattr(rd, "ranges", None))
    return FR.body(CC.BNF, sym, setup, state="ok" if got["tile"] else "empty", got=got)
