"""Common Watch, Chart Patterns (review build, 2026-12-26).

The stored pattern scan (`patterns_scan`, `_id` "latest"), read with a plain find. NEVER `patterns.scan.latest()` or
`latest_qualifiers()`: both start a scan when the stored one is old. List only, by constant: a pattern confirms at a
daily close and no entry was ever measured, so a fresh confirmation is "observed", never confirmed.

WHICH DAY THE BARS ARE (`bars_day`). The scan stores its clock, not its last bar. The newest session that had closed by
then is the upper bound; the confirmed rows prove the rest (confirmed day + bars since = that name's last bar), so a scan
run before the day's bars landed is never called fresh. The day it must reach is the page's one last-closed-session clock
(`sst.last_session_iso`), the same as the other three swing lists."""
from datetime import date, datetime
from types import SimpleNamespace
from typing import List, Optional

from common_watch import constants as CC
from common_watch import frames as FR
from common_watch import schema as SC

DOC_ID = "latest"
KEEP = ("symbol", "pattern", "status", "lows", "neckline", "stop", "target", "last_close", "confirmed_date",
        "bars_since_confirm")
UNFINISHED, EARLIER = "from an unfinished bar", "confirmed on an earlier bar"
OLD_SCAN = "the scan is not current"
FORMING_LABEL = "forming, not confirmed"
FAILED_LABEL = "closed at or under its stop"
NEVER_RAN = "No data: no pattern scan on file"

_COLL = None                                                 # one handle: `patterns.scan._coll` opens a client per call


def _coll():
    global _COLL
    if _COLL is None:
        from patterns import scan as PS
        _COLL = PS._coll()
    return _COLL


def default_readers() -> SimpleNamespace:
    from sepa import daily_range as DR
    from sepa import deal_status as DS
    return SimpleNamespace(coll=_coll, deals=DS.load, deals_mtime=FR.deals_mtime, frames=None, ranges=DR.blocks)


def _find(rd, projection=None) -> Optional[dict]:
    """The stored doc, None when there is none. A fault raises: never an empty list."""
    coll = rd.coll()
    if coll is None:
        raise SC.SourceUnreadable("the pattern store does not answer")
    return coll.find_one({"_id": DOC_ID}, projection)


def stamp(now: datetime, rd=None) -> tuple:
    rd = rd or default_readers()
    doc = _find(rd, {"generated_at": 1})
    return ((doc or {}).get("generated_at"), now.date().isoformat(), rd.deals_mtime())


def read(now: datetime, rd=None) -> dict:
    rd = rd or default_readers()
    doc = _find(rd)
    if not doc or not FR.num(doc.get("generated_at")):
        return {"generated_at": None, "rows": []}
    deals = rd.deals()
    rows = [{**{k: r.get(k) for k in KEEP}, "deal": FR.deal_of(r["symbol"], now, deals)}
            for r in doc.get("results") or [] if isinstance(r, dict) and r.get("symbol") and r.get("pattern")]
    return {"generated_at": doc["generated_at"], "rows": rows, "n_scanned": doc.get("symbols_scanned"),
            "n_found": doc.get("n_found"), "n_dropped": doc.get("n_dropped") or 0}


def closed_day(at: datetime) -> date:
    """The newest market day whose regular close is at or before `at` (ET)."""
    from catalysts.medical import reaction as RX
    d = at.date()
    return d if RX.is_market_day(d) and at.time() >= RX.rth_close_time(d) else RX.prev_market_day(d)


def _bars_since(r: dict) -> Optional[int]:
    v = FR.num(r.get("bars_since_confirm"))
    return int(v) if v is not None and v >= 0 else None


def bars_day(rows: List[dict], closed: date) -> date:
    """The last finished bar the scan can have read: `closed`, or older when every confirmed row's last bar is older."""
    from catalysts.medical import reaction as RX
    last = [RX.add_market_days(d, n) for d, n in ((FR.day(r.get("confirmed_date")), _bars_since(r)) for r in rows
                                                  if r.get("status") == "confirmed") if d and n is not None]
    return min(closed, max(last)) if last else closed


def words(pattern: str) -> str:
    return str(pattern).replace("_", " ").capitalize()


def key_of(r: dict) -> str:
    return f"{r['symbol']}|{r['pattern']}|" + ",".join(str(x.get("date")) for x in r.get("lows") or [])


def _state(r: dict, closed: date, through: date, current: bool) -> tuple:
    """(state, fold, label, why not). First match wins."""
    if FR.deal_blocks(r["deal"]):
        return "watching", "deal", r["deal"]["text"], []
    last, stop = FR.num(r.get("last_close")), FR.num(r.get("stop"))
    if last is not None and stop is not None and last <= stop:
        return "invalidated", "failed", FAILED_LABEL, [f"last close {FR.px(last)}, stop {FR.px(stop)}"]
    if r.get("status") != "confirmed":
        return "watching", "forming", FORMING_LABEL, ["no close over the neckline yet"]
    on, since = FR.day(r.get("confirmed_date")), _bars_since(r)
    if on is not None and on > closed:
        return "watching", "forming", UNFINISHED, [f"the {FR.mmdd(on)} session had not closed when the scan ran"]
    if on is None or since is None:
        return "missed", "stale", "confirm day not known", ["confirm day not known"]
    if since > 0 or on < through:
        return "missed", "stale", EARLIER, [f"confirmed at the {FR.mmdd(on)} close"]
    if not current:
        return "missed", "stale", OLD_SCAN, [f"confirmed at the {FR.mmdd(on)} close"]
    return "observed", None, f"confirmed at the {FR.mmdd(on)} close, entry not measured", ["entry not measured"]


def _row(r: dict, closed: date, through: date, current: bool) -> dict:
    state, fold, label, why = _state(r, closed, through, current)
    neck, stop, target = (FR.num(r.get(k)) for k in ("neckline", "stop", "target"))
    exit_text = None
    if stop is not None:
        exit_text = f"Stop {FR.px(stop)}." + (f" Measured target {FR.px(target)}." if target is not None else "")
    forming = r.get("status") != "confirmed"
    return SC.row(
        setup_key=key_of(r), strategy=CC.PATTERNS, setup=r["pattern"], setup_words=words(r["pattern"]),
        symbol=r["symbol"], playbook=CC.PLAYBOOK[CC.PATTERNS], hold="swing", state=state, state_label=label,
        native_state=r.get("status"), fold=fold, trigger=neck, trigger_word="neckline", stop=stop,
        risk_pct=FR.risk_pct(neck, stop), exit_text=exit_text, why_not=why,
        missing=[f"a daily close over {FR.px(neck)}"] if forming and neck is not None else [], deal=r["deal"],
        as_of=FR.close_iso(through),
        chart=SC.chart("daily", FR.chart_url(CC.PATTERNS, r["symbol"], r["pattern"]), FR.FRAME_DAILY,
                       FR.FRAME_DAILY_LABEL))


def judge(raw: dict, now: datetime) -> dict:
    from catalysts.medical import reaction as RX
    from common_watch.adapters import sst
    at = RX.as_et(raw.get("generated_at"))
    if at is None:
        return SC.judged(status="no_data", status_text=NEVER_RAN,
                         coverage={"n": 0, "of": None, "text": "no scan on file"})
    expected = FR.day(sst.last_session_iso(now))
    closed = closed_day(at)
    through = bars_day(raw["rows"], closed)
    ahead = at > now                                         # a stamp past the page's clock proves nothing
    current = expected is not None and through >= expected and not ahead
    when = f"{at:%m-%d %H:%M} ET"
    if current:
        text = f"scan of {when}, bars through {FR.mmdd(through)}"
    else:
        text = f"stale: the scan of {when} is ahead of this clock" if ahead \
            else f"stale: scanned {when}, {FR.mmdd(expected)} is missing"
    n, found = raw.get("n_scanned"), raw.get("n_found")
    cov = f"{n:,} charts scanned, {found:,} patterns" if isinstance(n, int) and isinstance(found, int) \
        else f"{len(raw['rows']):,} patterns on file"
    notes = [f"{raw['n_dropped']:,} more patterns were cut by the scan's own row limit"] if raw.get("n_dropped") else []
    return SC.judged(status="last_session" if current else "stale", status_text=text, trade_date=through.isoformat(),
                     read_at=at.isoformat(timespec="seconds"), coverage={"n": n, "of": n, "text": cov},
                     rows=[_row(r, closed, through, current) for r in raw["rows"]], notes=notes)


def chart(symbol, setup: Optional[str], now: datetime, rd=None) -> dict:
    rd = rd or default_readers()
    sym = FR.clean_symbol(symbol)
    if sym is None:
        return FR.body(CC.PATTERNS, symbol, setup, state="bad_symbol", reason="not a ticker")
    r = next((x for x in (_find(rd) or {}).get("results") or []
              if x.get("symbol") == sym and (not setup or x.get("pattern") == setup)), None)
    if r is None:
        return FR.body(CC.PATTERNS, sym, setup, state="empty", reason=FR.NOT_LISTED)
    lows = [x for x in r.get("lows") or [] if x.get("date")]
    marks = [{"date": x["date"], "label": "low", "kind": "touch_d", "price": x.get("price")} for x in lows]
    if r.get("status") == "confirmed":
        marks.append({"date": r.get("confirmed_date"), "label": "confirmed", "kind": "confirm"})
    got = FR.daily_tile(sym, now=now, markers=marks, first_day=lows[0]["date"] if lows else None, frames_fn=rd.frames,
                        ranges_fn=getattr(rd, "ranges", None),
                        lines=[FR.line(r.get("neckline"), "NECKLINE", "buy"), FR.line(r.get("stop"), "STOP", "stop"),
                               FR.line(r.get("target"), "TARGET", "target")])
    return FR.body(CC.PATTERNS, sym, setup, state="ok" if got["tile"] else "empty", got=got)
