"""👀 Gajjala's Watch — clear the automatic seats earned under GG's band: ONE tested cleanup run (2026-12-11, spec seat50
rev 2 §2–§3, WP be-cleanup).

Ajay 2026-12-10, asked "ZBAO, INV and UAVS are under 50¢ and sit on the 👀 Watch through the 📅 runner seats … Should
those seats follow the 50¢ rule too?", picked: "Yes, 50¢ everywhere (Recommended)" = "No automatic Watch seat for a name
under $0.50; ZBAO, INV and UAVS leave on the next pass. Names you add yourself still stay."
Ajay 2026-12-11 ~01:10 ET, asked which price says "under 50¢", picked: "Clear all 35 now (Recommended)" — reading A, the
scanner's last stored price, a one-time cleanup.

DRY RUN UNLESS --apply. The dry run reads and prints; it writes nothing.

What it does:
  * reads the five list docs (owner / auto / rules / eod / runners) in ONE find, the newest stored 🚩 scanner doc of
    every seated name over the last C.RUNNERS_KEEP_SESSIONS + GC.STAY_LISTED_SESSIONS sessions (ONE find), and the
    newest finite close of every OPEN 📅 runners record (ONE find);
  * judges every automatic seat with `scanner.stored_in_band` — THE band test of the 🧠 list; no number is compared here:
      in        the stored price is inside GG's band → never cleared (not even with --clear)
      clear     out of band, and the close on file is out of band too (or there is none) → cleared
      held      out of band, but a close on file is IN band (a split / a later move) → kept until --clear names it
      no_price  a stored doc with no price → never cleared (unknown is not under the floor)
      no_doc    no stored doc in the window → never cleared
  * with --apply: removes the cleared entries from the `rules`, `eod` and `runners` docs ONLY, each through the house
    compare-and-set (`auto._cas`), and stores reason "out_of_band" + a text in that doc's own `removed` list (the same
    write). His own list (`owner`), the 🤖 `auto` doc and the 📅 record are never written. Every new automatic seat
    from 2026-12-10 07:25 ET on starts from a stored price that passed the band, so this runs once.

Run (the container runs origin/main; the script is piped in, no deploy):

  docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/gajjala_watch_seat_floor_cleanup.py
  docker exec -i -w /app cheetah-market-app-api-1 python - --apply --keep AIFC < backend/scripts/gajjala_watch_seat_floor_cleanup.py

Flags: --apply (write; only inside the 🚩 pass window unless --off-hours) · --keep A,B (never clear these) · --clear A,B
(also clear these HELD names; a name whose stored price is in band, has no price / no doc, or holds no automatic seat is
refused — nothing is written) · --keep-his (leave the automatic entry of a name that is also on his own list) ·
--off-hours (let --apply run outside the pass window).

Exit codes: 0 ok · 2 bad_clear · 3 list / scan / record unreadable (nothing written) · 4 write_failed (run it again —
a second --apply is a no-op for what already landed) · 5 outside_window (nothing written).

Display / tracking only. UNMEASURED.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Optional

from catalysts.medical.reaction import next_market_day
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import context as CX
from chart_maps.gajjala import promo_names as PN
from chart_maps.gajjala import run as RUN
from chart_maps.gajjala import scanner as SC
from chart_maps.gajjala import store as GST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import trader_names as TN
from chart_maps.gajjala_watch import allrules as RULES
from chart_maps.gajjala_watch import auto as AUTO
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import eodwatch as EOD
from chart_maps.gajjala_watch import runseat as RS
from chart_maps.gajjala_watch import runtrack as RT
from chart_maps.gajjala_watch import tags as TG
from chart_maps.gajjala_watch.store import _CAS_TRIES

# ── constants — inside the tool only (spec §3.1) ─────────────────────────────────────────────────────────────────
REASON = "out_of_band"                # the house word (promo_names.SKIP_WORDS / trader_names.SKIP_TEXT) — never "under_floor"
TEXT = "last scanner price ${px} on {md} — {band}"
BY = "seat_floor_cleanup"
WRITES = (C.RULES_DOC_ID, C.EOD_DOC_ID, C.RUNNERS_DOC_ID)      # the ONLY docs ever written, in this order
READ_ONLY = (C.LIST_DOC_ID, C.AUTO_DOC_ID)                     # read for the report, never written
SCAN_FIELDS = {"symbol": 1, "date": 1, "held": 1, "last.price": 1}
TRACK_FIELDS = {"symbol": 1, "state": 1, "sessions.date": 1, "sessions.close": 1}
LIST_FIELDS = {"symbols": 1, "entries": 1, "session": 1}
VERDICTS = ("in", "clear", "held", "no_price", "no_doc")
EXIT = {None: 0, "bad_clear": 2, "list_unreadable": 3, "scan_unreadable": 3, "record_unreadable": 3,
        "write_failed": 4, "outside_window": 5}

if REASON not in PN.SKIP_WORDS or REASON not in TN.SKIP_TEXT:
    raise RuntimeError(f"{REASON!r} is not the house out-of-band word")

_IN, _CLEAR, _HELD, _NO_PRICE, _NO_DOC = VERDICTS
_ENGINES = {
    C.RULES_DOC_ID: (RULES.read_doc, RULES._entries),
    C.EOD_DOC_ID: (EOD.read_doc, EOD._entries),
    C.RUNNERS_DOC_ID: (RS.read_doc, RS._entries),
}


def _sessions() -> int:
    """The look-back: the longest seat (📅 C.RUNNERS_KEEP_SESSIONS) + the sessions a listing outlives its doc
    (GC.STAY_LISTED_SESSIONS). Read at call time."""
    return int(C.RUNNERS_KEEP_SESSIONS) + int(GC.STAY_LISTED_SESSIONS)


# ── reads ────────────────────────────────────────────────────────────────────────────────────────────────────────
def window(session) -> list:
    """ISO dates, oldest first, ending at `session` (`session` included)."""
    d = RULES._as_date(session)
    if d is None:
        return []
    return [x.isoformat() for x in CX.history_window(next_market_day(d), _sessions())]


def newest_scan(st, isos) -> dict:
    """{FOLD: the stored scanner doc with the newest `date`} — ONE projected find (tags._find_scan: held docs dropped).
    RAISES on no handle / a fault."""
    out: dict = {}
    for d in TG._find_scan(st, list(isos), None, fields=SCAN_FIELDS):
        sym, day = d.get("symbol"), d.get("date")
        if not (isinstance(sym, str) and sym.strip() and isinstance(day, str)):
            continue
        k = CO.fold(sym)
        if k not in out or day > out[k]["date"]:
            out[k] = d
    return out


def last_closes(rt) -> dict:
    """{FOLD: (iso, close)} — the newest dated row with a finite close, OPEN 📅 records only. ONE projected find.
    RAISES on no handle / a fault."""
    if rt is None:
        raise LookupError("no runtrack handle")
    out: dict = {}
    for d in rt.find({"state": RT.STATES[0]}, TRACK_FIELDS):
        if not isinstance(d, dict) or not isinstance(d.get("symbol"), str) or not d["symbol"].strip():
            continue
        k = CO.fold(d["symbol"])
        for r in d.get("sessions") or []:
            if not isinstance(r, dict) or not isinstance(r.get("date"), str):
                continue
            cl = RT._fin(r.get("close"))
            if cl is not None and (k not in out or r["date"] > out[k][0]):
                out[k] = (r["date"], cl)
    return out


# ── the judgement (PURE) ─────────────────────────────────────────────────────────────────────────────────────────
def in_band(price) -> bool:
    """THE band test — `scanner.stored_in_band` on a price; no number is compared in this file."""
    return SC.stored_in_band({"last": {"price": price}})


def _price(doc) -> Optional[float]:
    last = doc.get("last") if isinstance(doc, dict) else None
    return SC._f(last.get("price")) if isinstance(last, dict) else None


def verdict(doc, close) -> str:
    """One of VERDICTS. `close` = (iso, close) or None."""
    if not isinstance(doc, dict):
        return _NO_DOC
    if _price(doc) is None:
        return _NO_PRICE
    if SC.stored_in_band(doc):
        return _IN
    if close is not None and in_band(close[1]):
        return _HELD
    return _CLEAR


def _folds(names) -> set:
    return {CO.fold(n) for n in (names or ()) if isinstance(n, str) and n.strip()}


def _seat_entries(lists: dict, session: Optional[str]) -> dict:
    """{doc_id: [entry]} — the engines' own normalisers; the 🤖 doc through auto.entries_of (today's session only)."""
    out = {i: _ENGINES[i][1](lists.get(i) or {}) for i in WRITES}
    a = lists.get(C.AUTO_DOC_ID) or {}
    out[C.AUTO_DOC_ID] = AUTO.entries_of(a, session if session is not None else a.get("session"))
    return out


def plan(lists, scan, closes, *, keep=(), clear=(), keep_his=False, session=None) -> dict:
    """PURE. `lists` = {doc_id: stored list doc}; `scan` = newest_scan; `closes` = last_closes. See spec §3.2."""
    lists = lists if isinstance(lists, dict) else {}
    his = _folds(CO.symbols_of(lists.get(C.LIST_DOC_ID)))
    keep_k, clear_k = _folds(keep), _folds(clear)
    seats = _seat_entries(lists, session)
    rows: dict = {}
    for doc_id in WRITES + (C.AUTO_DOC_ID,):
        for e in seats[doc_id]:
            k = CO.fold(e["symbol"])
            r = rows.get(k)
            if r is None:
                doc, cl = scan.get(k), closes.get(k)
                r = rows[k] = {"symbol": CO.house(e["symbol"]), "fold": k, "docs": [],
                               "price": _price(doc), "date": doc.get("date") if isinstance(doc, dict) else None,
                               "close": cl[1] if cl else None, "close_date": cl[0] if cl else None,
                               "his": k in his, "verdict": verdict(doc, cl)}
            if doc_id not in r["docs"]:
                r["docs"].append(doc_id)
    error = None
    for k in sorted(clear_k):
        r = rows.get(k)
        if r is None or r["verdict"] in (_IN, _NO_PRICE, _NO_DOC):
            error = "bad_clear"

    def leaves(r) -> bool:
        return r["verdict"] == _CLEAR or (r["verdict"] == _HELD and r["fold"] in clear_k)

    def kept(r) -> bool:
        return r["fold"] in keep_k or (keep_his and r["his"])

    drop = {}
    for doc_id in WRITES:
        fs = []
        for e in seats[doc_id]:
            k = CO.fold(e["symbol"])
            if leaves(rows[k]) and not kept(rows[k]) and k not in fs:
                fs.append(k)
        drop[doc_id] = [] if error else fs
    ordered = sorted(rows.values(), key=lambda r: r["fold"])
    auto_out = [r["symbol"] for r in ordered if C.AUTO_DOC_ID in r["docs"] and r["verdict"] in (_CLEAR, _HELD)]
    b_only = [r["symbol"] for r in ordered if r["verdict"] == _IN and r["close"] is not None
              and not in_band(r["close"]) and r["date"] is not None and r["close_date"] >= r["date"]]
    return {"his": sorted(his), "rows": ordered, "drop": drop,
            "clear": [r["symbol"] for r in ordered if leaves(r) and not kept(r)],
            "held": [r["symbol"] for r in ordered if r["verdict"] == _HELD and r["fold"] not in clear_k],
            "kept": [r["symbol"] for r in ordered if leaves(r) and kept(r)],
            "no_price": [r["symbol"] for r in ordered if r["verdict"] == _NO_PRICE],
            "no_doc": [r["symbol"] for r in ordered if r["verdict"] == _NO_DOC],
            "auto_out": auto_out, "b_only": b_only, "error": error}


def removal_text(row) -> str:
    """The stored text: the price through tab._px, the doc date MM-DD, the band words of promo_names.SKIP_WORDS."""
    return TEXT.format(px=GT._px(row.get("price")), md=str(row.get("date") or "")[5:10], band=PN.SKIP_WORDS[REASON])


# ── the write (one doc, compare-and-set) ─────────────────────────────────────────────────────────────────────────
def _drop_once(doc_id, doc, folds, rows, now, siso) -> tuple:
    """(new entries, new removed, [SYM dropped]) from a fresh read of `doc_id`."""
    if doc_id == C.RULES_DOC_ID:
        entries, removed = RULES._entries(doc), RULES._pairs_list(doc, "removed")
    elif doc_id == C.EOD_DOC_ID:
        entries, removed = EOD._entries(doc), EOD._pairs(doc, "removed")
    else:
        entries, removed = RS._entries(doc), RS._list(doc, "removed")
    keep, gone, seen = [], [], set()
    rk = RS._removed_keys(removed) if doc_id == C.RUNNERS_DOC_ID else set()
    for e in entries:
        k = CO.fold(e["symbol"])
        if k not in folds:
            keep.append(e)
            continue
        text = removal_text(rows.get(k) or {})
        if doc_id == C.RUNNERS_DOC_ID:
            if (k, e.get("run_day")) not in rk:
                removed.append(RS._removed_rec(e, now, siso, REASON, text))
                rk.add((k, e.get("run_day")))
        elif k not in seen:
            if doc_id == C.RULES_DOC_ID:
                removed.append(RULES._removed_rec(e["symbol"], now, siso, REASON, text))
            else:
                removed.append(EOD._removed_rec(e["symbol"], siso, now, REASON, text))   # (sym, session, now, …)
        if k not in seen:
            seen.add(k)
            gone.append(CO.house(e["symbol"]))
    if doc_id == C.RUNNERS_DOC_ID:
        keep, removed = RS._norm(keep), RS._norm(removed)
    return keep, removed, gone


def apply_doc(cs, doc_id, folds, rows, now, siso) -> dict:
    """{"removed": [SYM], "landed": bool} — up to store._CAS_TRIES tries, each a fresh read and a fresh drop. Nothing to
    drop → no write, landed True. A raise or _CAS_TRIES lost races → landed False."""
    read = _ENGINES[doc_id][0]
    folds = set(folds or ())
    if not folds:
        return {"removed": [], "landed": True}
    try:
        for _ in range(_CAS_TRIES):
            doc = read(cs)
            if doc is None:
                return {"removed": [], "landed": False}
            entries, removed, gone = _drop_once(doc_id, doc, folds, rows, now, siso)
            if not gone:
                return {"removed": [], "landed": True}
            if AUTO._cas(cs["list"], doc, {"entries": entries, "removed": removed, "updated_at": now, "by": BY},
                         doc_id=doc_id):
                return {"removed": gone, "landed": True}
    except Exception as exc:                                    # noqa: BLE001
        print(f"WRITE FAILED {doc_id}: {type(exc).__name__}", file=sys.stderr, flush=True)
    return {"removed": [], "landed": False}


# ── the run ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _empty(session, win, error=None) -> dict:
    return {"session": session, "window": [win[0], win[-1]] if win else [None, None], "applied": False,
            "seats": {}, "rows": [], "clear": [], "held": [], "kept": [], "no_price": [], "no_doc": [],
            "auto_out": [], "b_only": [], "docs": {i: {"removed": [], "landed": None} for i in WRITES},
            "error": error}


def execute(now=None, *, db=None, store=None, track=None, apply=False, keep=(), clear=(), keep_his=False,
            off_hours=False) -> dict:
    now = RULES._u(RUN._utc(now))
    siso = BLD.session_of(now)[0].isoformat()
    win = window(siso)
    res = _empty(siso, win)
    cs = CO.colls(db)
    if cs is None:
        return dict(res, error="list_unreadable")
    try:
        ids = list(READ_ONLY + WRITES)
        lists = {d["_id"]: d for d in cs["list"].find({"_id": {"$in": ids}}, LIST_FIELDS)
                 if isinstance(d, dict) and d.get("_id") in ids}
    except Exception:                                           # noqa: BLE001
        return dict(res, error="list_unreadable")
    try:
        scan = newest_scan(store if store is not None else GST.default(), win)
    except Exception:                                           # noqa: BLE001
        return dict(res, error="scan_unreadable")
    try:
        closes = last_closes(track if track is not None else CO.runtrack_coll(db))
    except Exception:                                           # noqa: BLE001
        return dict(res, error="record_unreadable")
    p = plan(lists, scan, closes, keep=keep, clear=clear, keep_his=keep_his, session=siso)
    seats = _seat_entries(lists, siso)
    res.update({k: p[k] for k in ("rows", "clear", "held", "kept", "no_price", "no_doc", "auto_out", "b_only",
                                  "error")})
    res["seats"] = dict({i: len(seats[i]) for i in (C.AUTO_DOC_ID,) + WRITES},
                        **{C.LIST_DOC_ID: len(CO.symbols_of(lists.get(C.LIST_DOC_ID)))})
    if not apply or p["error"]:
        return res
    if not RUN.in_window(now) and not off_hours:
        return dict(res, error="outside_window")
    rows = {r["fold"]: r for r in p["rows"]}
    for doc_id in WRITES:
        for e in seats[doc_id]:
            if CO.fold(e["symbol"]) in set(p["drop"][doc_id]):
                print("PREIMAGE " + json.dumps({"doc": doc_id, "entry": e}, default=str, sort_keys=True),
                      flush=True)
    res["applied"] = True
    for doc_id in WRITES:
        res["docs"][doc_id] = apply_doc(cs, doc_id, p["drop"][doc_id], rows, now, siso)
    if any(v["landed"] is False for v in res["docs"].values()):
        res["error"] = "write_failed"
    return res


def _row_line(r) -> str:
    close = f"close ${GT._px(r['close'])} {str(r['close_date'])[5:]}" if r["close"] is not None else "no close on file"
    px = f"${GT._px(r['price'])} {str(r['date'] or '')[5:]}" if r["price"] is not None else "no price"
    return f"  {r['symbol']:<7} scanner {px:<16} {close:<22} {'+'.join(r['docs'])}" + ("  👤 his" if r["his"] else "")


def render(result) -> str:
    rows = {r["symbol"]: r for r in result.get("rows") or []}
    out = [f"👀 seat floor cleanup — session {result.get('session')} · window {result['window'][0]} … "
           f"{result['window'][1]} · {'APPLIED' if result.get('applied') else 'DRY RUN (nothing written)'}"]
    seats = result.get("seats") or {}
    if seats:
        out.append("seats: " + " · ".join(f"{k} {v}" for k, v in seats.items()))
    oob = [r for r in rows.values() if r["verdict"] in (_CLEAR, _HELD)]
    out.append(f"automatic names {len(rows)} · out of band {len(oob)} (his own: "
               f"{', '.join(r['symbol'] for r in oob if r['his']) or 'none'})")
    sections = (("clear", "CLEAR — leave"), ("held", "HELD — a close on file is in band; --clear to remove"),
                ("kept", "KEPT — --keep / --keep-his"), ("no_price", "NO PRICE — never cleared"),
                ("no_doc", "NO SCANNER DOC — never cleared"),
                ("auto_out", "🤖 OUT OF BAND — reported only, the auto doc is never written"),
                ("b_only", "would also leave under a latest-close rule — NOT cleared"))
    for key, head in sections:
        names = result.get(key) or []
        out.append(f"{head} ({len(names)})")
        out += [_row_line(rows[s]) for s in names if s in rows]
    for doc_id, d in (result.get("docs") or {}).items():
        if d.get("landed") is not None:
            out.append(f"{doc_id}: landed {d['landed']} · removed {len(d['removed'])}: {' '.join(d['removed'])}")
    out.append(f"error: {result.get('error')}")
    return "\n".join(out)


def _names(s) -> list:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Clear the 👀 Watch automatic seats earned outside GG's band (dry run "
                                             "unless --apply).")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--keep", default="")
    ap.add_argument("--clear", default="")
    ap.add_argument("--keep-his", action="store_true")
    ap.add_argument("--off-hours", action="store_true")
    a = ap.parse_args(argv)
    res = execute(datetime.now(timezone.utc), apply=a.apply, keep=_names(a.keep), clear=_names(a.clear),
                  keep_his=a.keep_his, off_hours=a.off_hours)
    print(render(res), flush=True)
    return EXIT.get(res.get("error"), 1)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
