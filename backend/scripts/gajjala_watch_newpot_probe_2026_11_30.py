"""🆕 New potentials on the 👀 Watch — the CONTAINER probe, read-only (2026-11-30, SPEC loudmac REV 2 §5.2, WP-2).

Ajay 2026-11-30, verbatim: "I might be missing them focused on my list already"

The container runs origin/main, where `gajjala_watch/newpot.py` does not exist yet. This script re-implements the 🆕
membership rule from the engines main already has — `alerts.potential_rang_at` ("rang"), `stages.steps` ("broke", the
🧠 tab's ✅ broke), `tab._entry_times` ("A+ rang"), `auto._tracker_docs` / `auto.broker_gate` (the reads) — so the strip
can be read BEFORE deploy. tests/test_gajjala_watch_newpot_2026_11_30.py pins `strip` == `newpot.items` (no ✓) on the
same fixtures at several clocks, and the three copied constants equal to the branch's.

Replay: a session is re-read at a clock T by keeping only the `state_path` steps with `at_et` ≤ T, the push only when
its `at_et` ≤ T, the A+ entries with a clock ≤ T, and no `graveyard_on` (an end-of-session stamp — the §1.7 table
ignores it too; the difference is reported).

Prints (JSON): 2026-11-27 at 16:52 / 16:57 / 17:11 / 17:12 (expected VESI armed → 🎯 broke 16:56 → still at 17:11 → gone
at 17:12) with block bytes and read wall time; for 11-24 / 11-25 / 11-27: the loud-event count (🧠 rang + 🎯 A+ pushed
of the three setups — §1.7: 21 / 9 / 19), the pushed-title hit rate, the strip counts at 08/10/12/14/16/18 ET, and the
C3 split (breaks with / without a rang A+). Writes nothing (find / find_one only).

  docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/gajjala_watch_newpot_probe_2026_11_30.py

Display only. UNMEASURED.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

BACKEND = (str(Path(__file__).resolve().parents[1])
           if str(globals().get("__file__") or "").endswith(".py") else None)
if BACKEND and BACKEND not in sys.path and not __package__:
    sys.path.insert(0, BACKEND)

ET = ZoneInfo("America/New_York")
# Copies of the branch constants (main has none of them) — the repo test pins each equal to its source:
SETUPS = ("bull_flag", "kiss_fly", "intraday_vcp")                       # == GC.ATTENTION_SETUPS
LINGER_MIN = 15                                                           # == C.NEWPOT_APLUS_LINGER_MIN
TRACKER_FIELDS = {"symbol": 1, "setup": 1, "date": 1, "state_path": 1, "push.state": 1, "push.at": 1,
                  "push.at_et": 1, "push.trigger": 1, "push.stop": 1, "last.trigger": 1, "last.stop": 1,
                  "graveyard_on": 1, "url": 1}                            # == C.NEWPOT_TRACKER_FIELDS
SESSIONS = ("2026-11-24", "2026-11-25", "2026-11-27")
VESI_CLOCKS = ("16:52", "16:57", "17:11", "17:12")
STRIP_CLOCKS = ("08:00", "10:00", "12:00", "14:00", "16:00", "18:00")
TITLE_LEAD_SEC, TITLE_WINDOW_SEC = 60, 600


class _OneDoc:
    def __init__(self, doc):
        self._doc = doc

    def get_potential(self, *_a, **_k):
        return self._doc


def rang(doc) -> Optional[str]:
    from chart_maps.gajjala import alerts as AL
    if not isinstance(doc, dict):
        return None
    return AL.potential_rang_at(_OneDoc(doc), doc.get("date"), str(doc.get("symbol") or ""), doc.get("setup"))


def live(doc) -> Optional[str]:
    from chart_maps.gajjala import constants as GC
    path = doc.get("state_path") if isinstance(doc, dict) else None
    last = path[-1] if isinstance(path, list) and path else None
    if isinstance(last, dict) and last.get("state") == GC.POTENTIAL_STATE and last.get("kind") in GC.POTENTIAL_KINDS:
        return last["kind"]
    return None


def broke(doc, entry_at) -> Optional[str]:
    from chart_maps.gajjala import stages as SG
    r = rang(doc)
    if r is None:
        return None
    for s in SG.steps(doc, entry_at=entry_at):
        at = SG.clock_of(s.get("at_et"))
        if s.get("stage") == "aplus" and at is not None and at >= r:
            return at
    return None


def _at(iso, hhmm) -> datetime:
    h, m = hhmm.split(":")
    return datetime.combine(date.fromisoformat(iso[:10]), dtime(int(h), int(m)), tzinfo=ET)


def _ring(doc) -> datetime:
    p = doc.get("push") if isinstance(doc.get("push"), dict) else {}
    a = p.get("at")
    if isinstance(a, datetime):
        return a if a.tzinfo else a.replace(tzinfo=timezone.utc)
    if isinstance(a, str) and a:
        try:
            t = datetime.fromisoformat(a.replace("Z", "+00:00"))
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return _at(doc["date"], rang(doc))


def strip(docs, entries: Optional[dict], now: datetime, *, blocked=frozenset()) -> list:
    """[(SYM, setup, state, broke_et, aplus_rang)] newest ring first — the 🆕 rule with no ✓."""
    from chart_maps.gajjala.store import broker_fold
    from chart_maps.gajjala import stages as SG
    best: dict = {}
    for d in docs or []:
        if not isinstance(d, dict) or d.get("setup") not in SETUPS or d.get("graveyard_on"):
            continue
        r = rang(d)
        sym = str(d.get("symbol") or "").upper()
        iso = str(d.get("date") or "")[:10]
        if r is None or not sym or not iso:
            continue
        b = broke(d, (entries or {}).get((iso, sym, d["setup"])) if entries else None)
        if b is not None:
            if now.astimezone(ET) - _at(iso, b) > timedelta(minutes=LINGER_MIN):
                continue
            state = "aplus"
        else:
            state = live(d)
            if state is None:
                continue
        if entries is None:
            ar = None
        else:
            e = SG.clock_of(entries.get((iso, sym, d["setup"])))
            ar = bool(e is not None and e >= r)
        k = broker_fold(sym)
        if k in blocked:
            continue
        ring = _ring(d)
        if k not in best or ring > best[k][0]:
            best[k] = (ring, (sym, d["setup"], state, b, ar))
    out = sorted(best.values(), key=lambda x: x[1][0])
    out.sort(key=lambda x: x[0], reverse=True)
    return [row for _r, row in out]


def replay(doc: dict, clock: str) -> dict:
    """The doc as the pass knew it at `clock` (ET "HH:MM", same session)."""
    d = dict(doc)
    d.pop("graveyard_on", None)
    path = d.get("state_path") if isinstance(d.get("state_path"), list) else []
    d["state_path"] = [e for e in path if isinstance(e, dict) and isinstance(e.get("at_et"), str) and e["at_et"] <= clock]
    p = d.get("push") if isinstance(d.get("push"), dict) else None
    if p is not None and not (isinstance(p.get("at_et"), str) and p["at_et"] <= clock):
        d.pop("push", None)
    return d


def entries_at(entries: Optional[dict], clock: str) -> Optional[dict]:
    if entries is None:
        return None
    return {k: v for k, v in entries.items() if isinstance(v, str) and v <= clock}


def _loud(st, iso: str, docs: list) -> dict:
    """🧠 rang + 🎯 A+ pushed (GG: claims, kind gajjala_setup) of the three setups, and the pushed-title hit rate."""
    from chart_maps.gajjala import alerts as AL
    from chart_maps.gajjala import constants as GC
    meta = {k: (e, label) for k, e, label in GC.SUBS}
    ev = []
    for d in docs:
        if d.get("setup") in SETUPS and rang(d) is not None:
            ev.append((GC.POTENTIAL_PUSH_KIND, str(d["symbol"]).upper(), d["setup"], _ring(d)))
    claims = st.alerts_coll().find({"date": iso, "state": "pushed"}) if hasattr(st, "alerts_coll") else []
    for c in claims or []:
        cid = str(c.get("_id") or "")
        if (cid.startswith("GG:") and "#" not in cid and c.get("kind", GC.PUSH_KIND) == GC.PUSH_KIND
                and c.get("setup") in SETUPS):
            at = c.get("claimed_at")
            t = datetime.fromisoformat(at) if isinstance(at, str) else at
            if isinstance(t, datetime):
                ev.append((GC.PUSH_KIND, str(c.get("symbol") or "").upper(), c["setup"],
                           t if t.tzinfo else t.replace(tzinfo=ET)))
    hits = 0
    if ev:
        try:
            from push import history as H
            rows = H.list_recent(user_email=AL._owner(), kinds=[GC.POTENTIAL_PUSH_KIND, GC.PUSH_KIND],
                                 since_ts=int(min(e[3].timestamp() for e in ev)) - TITLE_LEAD_SEC, limit=500)
        except Exception:                                           # noqa: BLE001
            rows = []
        for kind, sym, setup, at in ev:
            words = "{} {}".format(*meta[setup])
            a = at.timestamp()
            if any(r.get("kind") == kind and r.get("ticker") == sym and isinstance(r.get("title"), str)
                   and words in r["title"] and a - TITLE_LEAD_SEC <= (r.get("ts") or 0) <= a + TITLE_WINDOW_SEC
                   for r in rows):
                hits += 1
    return {"events": len(ev), "titles_pushed": hits}


def main() -> int:
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala import tab as GT
    from chart_maps.gajjala import variant as V
    from chart_maps.gajjala_watch import auto as AUTO
    st = ST.default()
    out: dict = {}
    folds, _fault = AUTO.broker_gate({V.GG5.key: st})
    for iso in SESSIONS:
        t0 = time.perf_counter()
        docs = AUTO._tracker_docs(st, iso, fields=TRACKER_FIELDS)
        entries = GT._entry_times(st, [date.fromisoformat(iso)], V.GG5)
        read_s = round(time.perf_counter() - t0, 3)
        if docs is None:
            out[iso] = {"state": "unreadable"}
            continue
        sess = {"read_s": read_s, "tracker_docs": len(docs), "entries_unknown": entries is None,
                "loud": _loud(st, iso, docs), "strip": {}}
        for clk in STRIP_CLOCKS:
            rows = strip([replay(d, clk) for d in docs], entries_at(entries, clk), _at(iso, clk), blocked=folds)
            sess["strip"][clk] = len(rows)
        breaks = []
        for d in docs:
            sym = str(d.get("symbol") or "").upper()
            r = rang(d)
            if d.get("setup") not in SETUPS or r is None:
                continue
            e = (entries or {}).get((iso, sym, d["setup"]))
            b = broke(d, e)
            if b is not None:
                breaks.append((sym, b, isinstance(e, str) and e >= r))
        sess["c3"] = {"breaks": len(breaks), "with_rang_aplus": sum(1 for b in breaks if b[2]),
                      "without": sorted(f"{b[0]} {b[1]}" for b in breaks if not b[2])}
        if iso == "2026-11-27":
            sess["vesi"] = {}
            for clk in VESI_CLOCKS:
                rows = strip([replay(d, clk) for d in docs], entries_at(entries, clk), _at(iso, clk), blocked=folds)
                sess["vesi"][clk] = {"rows": [list(r) for r in rows],
                                     "bytes": len(json.dumps([list(r) for r in rows]).encode())}
        out[iso] = sess
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
