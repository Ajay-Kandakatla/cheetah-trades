"""Common Watch: what the three intraday adapters share (2026-12-26). Reading helpers and words, no rule of its own.

Ajay via Dot, 2026-12-26: "Never promote prior-session triggered/stopped cards, 9/21 proximity, missing/unknown data or
unverified ETF/cash gates into confirmed A+." So a fault raises (it is never an empty list), a stamp that cannot be read
is an old one, and every limit is the owner's own function or constant, read by name."""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta
from typing import Optional

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as GV
from common_watch import constants as CC
from common_watch import schema as SC
from sepa import deal_status as DS

LONG, SHORT = "long", "short"
PASS_KEYS = ("date", "at", "on_demand", "status", "errors", "n_read", "shortlist")
STAMP_KEYS = {"at": 1, "date": 1}
DEALS_BLOCK = (DS.PENDING_TARGET, DS.COMPLETED)
NEW_READ, OLD_READ, OPEN_READ = "current", "older", "unfinished"
STALE_READ_TEXT = "read is stale"
UNFINISHED_TEXT = "its pass has not finished yet"
NO_PLAN_TEXT = "trigger and stop do not make a plan"
DEALS_UNREAD_TEXT = "deal file unreadable"
MISSED_LABEL, WATCHING_LABEL, ARMED_LABEL, FAILED_LABEL = "missed", "watching", "armed", "failed"
ENDED_LEFT_TEXT = "triggered, session ended"
ENDED_NEVER_TEXT = "session ended, never triggered"
ENDED_LAST_READ_TEXT = "session ended, not triggered at its last read ({hhmm} ET)"
STOPPED_LABEL = "stopped"


# ── time ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def iso_et(ts) -> Optional[str]:
    """An aware moment as ISO ET; None for anything else."""
    return GT._et(ts).isoformat(timespec="seconds") if isinstance(ts, datetime) else None


def bar_iso(stamp) -> Optional[str]:
    """A bar stamp (ET, the bar's close) as ISO ET."""
    t = GA.bar_close_et(stamp) if isinstance(stamp, str) else None
    return t.isoformat(timespec="seconds") if t is not None else None


def hhmm(ts) -> str:
    return GT._hhmm(ts) or "unknown time"


def day_text(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%A %m-%d")


# ── reads ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def handle(coll):
    if coll is None:
        raise SC.SourceUnreadable("no database handle")
    return coll


def _find_one(coll, q: dict, proj: Optional[dict] = None) -> Optional[dict]:
    try:
        doc = handle(coll).find_one(q, proj) if proj else handle(coll).find_one(q)
    except SC.SourceUnreadable:
        raise
    except Exception as exc:                                        # noqa: BLE001 - a fault is never "nothing on file"
        raise SC.SourceUnreadable(type(exc).__name__) from exc
    return doc if isinstance(doc, dict) else None


def passes(st, proj: Optional[dict] = None) -> tuple:
    """(newest pass, newest cron pass), each {PASS_KEYS} with `at` aware UTC, or None when that pointer is not on file.
    Not `latest_pass()` / `latest_cron_pass()`: the store turns a read fault into None there."""
    c = handle(st.coll(GS.PASSES))
    out = []
    for pointer in (GS.LATEST_ID, GS.LATEST_CRON_ID):
        doc = _find_one(c, {"_id": pointer}, proj)
        out.append(None if doc is None else {**{k: doc.get(k) for k in PASS_KEYS}, "at": GT._at_utc(doc)})
    return tuple(out)


def pass_stamps(st) -> tuple:
    """The two pass clocks, for `stamp()`."""
    return tuple(None if p is None or p["at"] is None else p["at"].isoformat() for p in passes(st, STAMP_KEYS))


def read_docs(st, iso: str) -> list:
    docs = st._find_or_none(GS.READS, {"date": iso})
    if docs is None:
        raise SC.SourceUnreadable("the reads could not be read")
    return [d for d in docs if isinstance(d, dict)]


def trim(doc: dict, doc_keys, read_keys) -> Optional[dict]:
    """One stored read doc without its bars: the named keys, aware stamps, and every setup that has a state."""
    sym = str(doc.get("symbol") or str(doc.get("_id") or "").partition("|")[2]).strip().upper()
    if not sym:
        return None
    setups = {}
    for k, r in (doc.get("setups") if isinstance(doc.get("setups"), dict) else {}).items():
        if isinstance(r, dict) and r.get("state") not in (None, "none"):
            setups[k] = {**{x: r[x] for x in read_keys if x in r}, "setup": k}
    return {"symbol": sym, "updated_at": GT._stamp_utc(doc.get("updated_at")), "setups": setups,
            **{k: doc.get(k) for k in doc_keys}}


def load_deals():
    """The reviewed deal file, or None when it cannot be read (every row then carries that as an unknown)."""
    try:
        return DS.load()
    except Exception:                                               # noqa: BLE001 - blocks the slot, never the list
        return None


# ── the pass ───────────────────────────────────────────────────────────────────────────────────────────────────────
def pass_state(raw: dict, now, *, session: date, open_et: str, v, minor) -> dict:
    """Is the newest five-minute pass good NOW? {kind: live | building | stale, text, clock, cron}.

    The clock is `gajjala.tab.banner_clock` (one definition), so an on-open pass never stands in for a dead one. `minor`
    = the error entries that say nothing about a read (a function of one entry)."""
    iso = raw["session"]
    latest, cron = raw["latest"], raw["cron"]
    clock = GT.banner_clock(latest, now, in_window=True, cron=cron, session=session, v=v)
    if cron is None and latest is not None and not latest.get("on_demand"):
        cron = latest                                                # banner_clock's own rule for a store without a pointer
    out = {"kind": "stale", "clock": clock, "cron": cron}
    if cron is None or cron.get("date") != iso or clock["c_at"] is None:
        first_due = datetime.combine(session, dtime.fromisoformat(open_et), tzinfo=GT.ET)
        if GT._et(now) <= first_due + timedelta(seconds=GV.stale_after_sec(v)):
            return {**out, "kind": "building", "text": "waiting for the first pass of the day"}
        return {**out, "text": "stale: no pass has run this session"}
    at = hhmm(clock["c_at"])
    if clock["c_at"] > GT._et(now):
        return {**out, "text": f"stale: the {at} pass is ahead of this clock"}
    if not clock["cron_ok"]:
        return {**out, "text": f"stale: the last pass was {at} ET"}
    bad = [str(e) for e in (cron.get("errors") or []) if not minor(str(e))]
    if cron.get("status") != "ok" or bad:
        why = f"had errors ({', '.join(bad)})" if bad else f"did not finish well ({cron.get('status') or 'no status'})"
        return {**out, "text": f"stale: the {at} pass {why}"}
    if not clock["live"]:
        return {**out, "text": "stale: the newest pass is not on file"}
    return {**out, "kind": "live", "text": f"live: pass {at} ET"}


def this_pass(raw: dict) -> Optional[dict]:
    """The newest pass of the raw's own session, the five-minute one first."""
    return next((p for p in (raw["cron"], raw["latest"]) if p and p["date"] == raw["session"]), None)


def read_age(name: dict, clock: dict) -> str:
    """Was this read written by the newest finished pass? `gajjala.tab.read_of_pass` says "not older"; a read NEWER than
    that pass belongs to one that is still running."""
    at, upd = clock["at"], name["updated_at"]
    if not GT.read_of_pass(name, at):
        return OLD_READ
    return NEW_READ if GT.read_of_pass({"updated_at": at}, upd) else OPEN_READ


def by_cron(name: dict, clock: dict) -> bool:
    """Written by the five-minute pass itself, not by a scan he started by hand."""
    return clock["c_at"] is not None and read_age(name, {**clock, "at": clock["c_at"]}) == NEW_READ


# ── one row ────────────────────────────────────────────────────────────────────────────────────────────────────────
def plan_ok(side: str, trigger, stop) -> bool:
    """`ledger.plan_of` on the losing side: under the trigger for a long, over it for a short."""
    pair = (stop, trigger) if side == SHORT else (trigger, stop)
    return LG.plan_of(*pair)[0] == LG.PLANS[0]


def deal_of(check: Optional[dict]) -> dict:
    if check is None:
        return dict(SC.DEAL_NONE, text=DEALS_UNREAD_TEXT)
    return {"status": check["status"], "text": check["text"], "checked_on": check.get("reviewed_on")}


def to_deal_fold(kw: dict) -> dict:
    """A known deal wins over any state (spec 1.11). A row that could still be entered loses that word."""
    if kw["deal"]["status"] not in DEALS_BLOCK:
        return kw
    kw = {**kw, "fold": "deal", "why_not": [kw["deal"]["text"]] + list(kw.get("why_not") or ())}
    if kw["state"] in ("confirmed", "armed", "observed"):
        kw.update(state="watching", state_label=kw["deal"]["text"], fresh_until=None)
    return kw


def evidence(read: dict) -> dict:
    """The strategy's own checks; `met` / `checks` leave out the rows with no verdict."""
    rows = [{"key": c.get("key"), "label": c.get("label"), "ok": c.get("ok") if isinstance(c.get("ok"), bool) else None,
             "value": c.get("value") or None} for c in read.get("criteria") or [] if isinstance(c, dict)]
    judged = [r for r in rows if r["ok"] is not None]
    return {"evidence": rows, "met": sum(r["ok"] for r in judged), "checks": len(judged)}


def levels(read: dict) -> dict:
    pct = GT._f(read.get("risk_pct"))
    return {"trigger": GT._f(read.get("trigger")), "stop": GT._f(read.get("stop")),
            "risk_pct": round(pct, 1) if pct is not None else None}


def key_of(iso: str, sym: str, source: str, side: str, setup: str) -> str:
    return f"{iso}|{sym}|{source}|{side}|{setup}"


def chart_url(source: str, sym: str, setup: str) -> str:
    return f"{CC.API_PATH}/chart/{source}/{sym}?setup={setup}"


def in_session(raw: dict, ps: dict, coverage: dict, rows: list, **kw) -> dict:
    """The block of a day source inside its own session. The trade date and the read time are those of what was really
    read today: with no pass and no read yet, both stay empty."""
    p = this_pass(raw)
    return SC.judged(status=ps["kind"], status_text=ps["text"], session_live=True, coverage=coverage, rows=rows,
                     trade_date=raw["session"] if p or raw["names"] else None, read_at=iso_et((p or {}).get("at")), **kw)


# ── a session that is over ─────────────────────────────────────────────────────────────────────────────────────────
def never_triggered_text(name: dict, close_et: datetime) -> str:
    """"Never triggered" only when the read was written after the close; an earlier read cannot know."""
    upd = name["updated_at"]
    if upd is not None and upd >= close_et:
        return ENDED_NEVER_TEXT
    return ENDED_LAST_READ_TEXT.format(hhmm=hhmm(upd))


def history_row(name: dict, read: dict, side: str, setup_words: str, label: str) -> dict:
    lv = levels(read)
    return {"symbol": name["symbol"], "side": side, "setup_words": setup_words, "state_label": label,
            "trigger": lv["trigger"], "stop": lv["stop"], "at": bar_iso(read.get("entry_bar_t"))}


def over(raw: dict, rows: list, **kw) -> dict:
    """The block of a day source with no live session: nothing in the open list, everything in one history fold."""
    iso = raw["session"]
    p = this_pass(raw)
    if p is None and not raw["names"]:
        ever = raw["latest"] or raw["cron"]
        text = f"No data for {day_text(iso)}: its pass did not run" if ever else "No data: no pass and no read on file"
        return SC.judged(status="no_data", status_text=text, coverage={"n": 0, "of": None, "text": "nothing on file"}, **kw)
    return SC.judged(status="last_session", status_text=f"last session: {day_text(iso)}", trade_date=iso,
                     read_at=iso_et((p or {}).get("at")),
                     history={"trade_date": iso, "rows": rows, "total": len(rows)} if rows else None, **kw)


def error_chart(base: dict, exc: Exception) -> dict:
    return {**base, "state": "error", "reason": type(exc).__name__}
