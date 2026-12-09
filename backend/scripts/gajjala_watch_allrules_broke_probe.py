"""✅ All rules met — "a name leaves when it breaks the rules": the CONTAINER probe, read-only (2026-12-09, spec
rulesbroke rev 2 §4 WP-B, §5.2).

Ajay 2026-12-09, verbatim: "Also can you clean up the all rules met ones the break the rules"; his two answers the same
day, verbatim: G0 "Next morning" · G1 "Leave Watch entirely".

The container runs origin/main, where `allrules.read_meets` / `rule_reads` / `rules_broken` / `_judged` do not exist
yet. This script re-implements them, and the ⛔🩳🔒 demotion test, from the pieces main already has, so what a step of
session `--date` will keep / remove can be read BEFORE the deploy (`--next`: the next session's first step, judged on
the reads stored so far — "who leaves tomorrow morning"):

  meets     a board read doc (`gajjala_reads`, `auto._read_docs`) where some GC.SETUPS read is trigger armed
            (PT.potential_kind == GC.POTENTIAL_KINDS[0]) or an all-rules-met break (state in entry_marks.BREAK_STATES)
            — and the doc is not an ADDED ⛔🔒 read (si_ssr_names.is_add); no readable read → unknown
  newest    per name, the NEWEST window session holding a read doc of it decides (an unreadable newest read is unknown;
            an older readable one is NOT used)
  judged    G0: only an entry whose `last_met_session` is STRICTLY EARLIER than the session judged (`judged`, the
            engine's `_judged`); one that met them that session stays all day ("met_today")
  broken    a judged entry of BROKEN_KINDS whose newest read says False, read on or after its `last_met_session`
  back      G1: TO_SISSR is False, so none goes back — every broken entry leaves. With the switch on, a broken entry
            whose STORED ⛔🩳🔒 stamp session is inside the window would go back to ⛔🩳🔒. NOT modelled: the engine's
            fallback to the in-window stamp of that step's ⛔🩳🔒 tracker record (`allrules._to_sissr(fresh=…)`) when
            the stored stamp is outside the window — the probe reads no tracker, so with the switch on such a name is
            reported "rules_broken" where the engine sends it back. Moot while TO_SISSR is False.

tests/test_gajjala_watch_allrules_broke_probe_2026_12_09.py pins the four functions == the engine's on a table of read
docs / sessions, `judge` == `allrules.step(dry=True)` on one fixture (switch off and on), and the two constant copies
== the engine's.

The probe writes nothing (find / find_one only). `read` raises on any fault — an unknown is reported, never guessed.

  python -m scripts.gajjala_watch_allrules_broke_probe [--date 2026-12-09 | --next] [--n 20]
  docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/gajjala_watch_allrules_broke_probe.py
  docker exec -i -w /app cheetah-market-app-api-1 python - --next < backend/scripts/gajjala_watch_allrules_broke_probe.py
  docker exec -i -w /app cheetah-market-app-api-1 python - --dump < backend/scripts/gajjala_watch_allrules_broke_probe.py

`--dump` prints ONLY the ✅ doc as JSON (stamps as ISO strings) — the pre-deploy snapshot a revert restores from.

Display / tracking only. No signal, no edge claimed.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

BACKEND = (str(Path(__file__).resolve().parents[1])
           if str(globals().get("__file__") or "").endswith(".py") else None)
if BACKEND and BACKEND not in sys.path and not __package__:
    sys.path.insert(0, BACKEND)

# Copies of the branch's constants (main has neither) — the repo test pins them equal to C.RULES_BROKEN_KINDS and
# C.RULES_BROKEN_TO_SISSR (G1 "Leave Watch entirely" → False).
BROKEN_KINDS = ("armed", "aplus")
TO_SISSR = False
OUT_KEYS = ("kept", "unknown", "to_sissr", "rules_broken", "out_of_scope",
            "met_today")                                         # G0 2026-12-09 — APPENDED: met them this session → stays


def judged(since, iso) -> bool:
    """G0 "Next morning" — the engine's `allrules._judged`: evidence of session `since` is judged only when `since` is
    a str STRICTLY EARLIER than the session `iso` judged."""
    return isinstance(since, str) and isinstance(iso, str) and since < iso


def _readable(r) -> bool:
    return isinstance(r, dict) and isinstance(r.get("state"), str) and bool(r["state"])


def _read_words(docs) -> list:
    """House words of every readable setup read of `docs`, de-duplicated; the no-setup word only when nothing else."""
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import potential as PT
    none = PT.state_word(None, None)
    words: list = []
    for d in docs:
        setups = d.get("setups") if isinstance(d, dict) and isinstance(d.get("setups"), dict) else {}
        for s in GC.SETUPS:
            r = setups.get(s)
            if not _readable(r):
                continue
            w = PT.state_word(r["state"], PT.potential_kind(r))
            if w == none:
                continue
            w = f"{PT._setup_meta(s)[0]} {w}"
            if w not in words:
                words.append(w)
    return words or [none]


def read_meets(rdoc) -> Optional[bool]:
    """True = a setup read is trigger armed or an all-rules-met break (and the doc is no ADDED ⛔🔒 read); False = a
    readable read and none meets (or an add read); None = unknown (no readable read, or the add test raised)."""
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import entry_marks as EM
    from chart_maps.gajjala import potential as PT
    setups = rdoc.get("setups") if isinstance(rdoc, dict) else None
    if not isinstance(setups, dict):
        return None
    seen = met = False
    for s in GC.SETUPS:
        r = setups.get(s)
        if not _readable(r):
            continue
        seen = True
        if PT.potential_kind(r) == GC.POTENTIAL_KINDS[0] or r["state"] in EM.BREAK_STATES:
            met = True
    if not seen:
        return None
    if not met:
        return False
    try:
        from chart_maps.gajjala import si_ssr_names as SSN
        return not bool(SSN.is_add(rdoc))
    except Exception:                                            # noqa: BLE001
        return None


def rule_reads(rdocs_by_iso) -> dict:
    """{FOLD: {"session", "meets", "words"}} — per name the NEWEST session of `rdocs_by_iso` ({iso: {source: docs}})
    holding any read doc of it, across auto.read_sources(). One True → True; else one None → None; else False."""
    from chart_maps.gajjala_watch import auto as AUTO
    from chart_maps.gajjala_watch import colls as CO
    out: dict = {}
    for s in sorted(rdocs_by_iso or {}, reverse=True):
        here: dict = {}
        for key in AUTO.read_sources():
            for d in (rdocs_by_iso[s] or {}).get(key) or []:
                sym = AUTO._up(d.get("symbol")) if isinstance(d, dict) else ""
                if sym:
                    here.setdefault(CO.fold(sym), []).append(d)
        for k, docs in here.items():
            if k in out:
                continue
            vs = [read_meets(d) for d in docs]
            meets = True if any(v is True for v in vs) else (None if any(v is None for v in vs) else False)
            out[k] = {"session": s, "meets": meets, "words": _read_words(docs)}
    return out


def rules_broken(fold, since, reads) -> Optional[dict]:
    """The verdict when the name's newest board read says it no longer meets the rules, else None (no verdict, meets
    not False, `since` not a str, or the read older than `since`)."""
    rd = reads.get(fold) if isinstance(reads, dict) else None
    if not isinstance(rd, dict) or rd.get("meets") is not False:
        return None
    if not isinstance(since, str) or not isinstance(rd.get("session"), str) or rd["session"] < since:
        return None
    return rd


def to_sissr(e, win) -> Optional[str]:
    """The ⛔🩳🔒 stamp's session when a rules-broken entry goes back there (TO_SISSR on, a stamp dict whose session is
    inside `win` with a readable `first_at`), else None. Never mutates `e`."""
    from chart_maps.gajjala import potential as PT
    from chart_maps.gajjala_watch import allrules as R
    if not TO_SISSR or not isinstance(e, dict):
        return None
    st = e.get(PT.SI_SSR_TAG_KEY)
    if not isinstance(st, dict):
        return None
    s = st.get("session")
    if not (isinstance(s, str) and s in set(win or ())) or R._u(st.get("first_at")) is None:
        return None
    return s


def judge(entries, rdocs_by_iso, win, iso) -> dict:
    """Pure. {kept, unknown, out_of_scope, met_today: [symbol]; to_sissr, rules_broken: [{symbol, kind, session,
    words}]} as a step of session `iso` sees them. out_of_scope = not judged by this rule (a ⛔🩳🔒 entry, or last met
    outside `win` — the engine's "aged"); met_today = a ✅ entry that met them on `iso` (G0: it stays all day)."""
    from chart_maps.gajjala_watch import colls as CO
    w = set(win or ())
    reads = rule_reads(rdocs_by_iso)
    out: dict = {k: [] for k in OUT_KEYS}
    for e in entries or []:
        if not (isinstance(e, dict) and isinstance(e.get("symbol"), str) and e["symbol"].strip()):
            continue
        sym, kind = CO.house(e["symbol"]), e.get("kind")
        if kind not in BROKEN_KINDS or e.get("last_met_session") not in w:
            out["out_of_scope"].append(sym)
            continue
        if not judged(e.get("last_met_session"), iso):
            out["met_today"].append(sym)
            continue
        k = CO.fold(sym)
        rd = rules_broken(k, e.get("last_met_session"), reads)
        if rd is None:
            out["kept" if (reads.get(k) or {}).get("meets") is True else "unknown"].append(sym)
            continue
        row = {"symbol": sym, "kind": kind, "session": rd["session"], "words": list(rd["words"])}
        back = to_sissr(e, w)
        if back is not None:
            out["to_sissr"].append(dict(row, stamp_session=back))
        else:
            out["rules_broken"].append(row)
    return out


def read(iso: str, db=None, stores=None) -> dict:
    """The ✅ doc + every window session's board read docs — find / find_one only. Raises on any fault."""
    from chart_maps.gajjala_watch import allrules as R
    from chart_maps.gajjala_watch import auto as AUTO
    from chart_maps.gajjala_watch import colls as CO
    doc = R.read_doc(CO.colls(db))
    if doc is None:
        raise RuntimeError("✅ rules doc unreadable")
    win = sorted(R._window_isos(iso))
    if not win:
        raise RuntimeError(f"no keep window for session {iso!r}")
    stores = stores if stores is not None else AUTO._default_stores()
    rdocs: dict = {}
    for s in win:
        per = {k: AUTO._read_docs((stores or {}).get(k), s) for k in AUTO.read_sources()}
        bad = [k for k, v in per.items() if v is None]
        if bad:
            raise RuntimeError(f"board reads unreadable: {bad} {s}")
        rdocs[s] = per
    return {"session": iso, "win": win, "doc": doc, "entries": R.entries_in_window(doc, iso), "rdocs_by_iso": rdocs}


def _safe(x):
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if isinstance(x, dict):
        return {str(k): _safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_safe(v) for v in x]
    if x is None or isinstance(x, (str, int, float, bool)):
        return x
    return str(x)


def dump(db=None) -> dict:
    """The ✅ doc, JSON-safe (stamps as ISO strings). Raises when it cannot be read."""
    from chart_maps.gajjala_watch import allrules as R
    from chart_maps.gajjala_watch import colls as CO
    doc = R.read_doc(CO.colls(db))
    if doc is None:
        raise RuntimeError("✅ rules doc unreadable")
    return _safe(doc)


def _ms_stats(xs: list) -> dict:
    return {"median": round(statistics.median(xs), 2), "min": round(min(xs), 2), "max": round(max(xs), 2)}


def timing(iso: str, n: int = 20, stores=None) -> dict:
    """median / min / max ms over `n` runs of today's board read and of the whole window's; docs per session."""
    from chart_maps.gajjala_watch import allrules as R
    from chart_maps.gajjala_watch import auto as AUTO
    stores = stores if stores is not None else AUTO._default_stores()
    win = sorted(R._window_isos(iso))
    keys = AUTO.read_sources()

    def one(s):
        per = {k: AUTO._read_docs((stores or {}).get(k), s) for k in keys}
        if any(v is None for v in per.values()):
            raise RuntimeError(f"board reads unreadable: {s}")
        return sum(len(v) for v in per.values())

    today, whole, docs = [], [], {}
    for _ in range(max(1, int(n))):
        t = time.perf_counter()
        one(iso)
        today.append((time.perf_counter() - t) * 1000)
        t = time.perf_counter()
        for s in win:
            docs[s] = one(s)
        whole.append((time.perf_counter() - t) * 1000)
    return {"n": max(1, int(n)), "today_ms": _ms_stats(today), "window_ms": _ms_stats(whole), "docs": docs}


def next_session(iso: str) -> str:
    """The market session after `iso` (the house calendar, as `allrules.keep_window` uses it)."""
    from catalysts.medical.reaction import next_market_day
    return next_market_day(date.fromisoformat(iso)).isoformat()


def run(iso: str, db=None, stores=None, n: int = 20) -> dict:
    inp = read(iso, db=db, stores=stores)
    j = judge(inp["entries"], inp["rdocs_by_iso"], inp["win"], iso)
    kinds: dict = {}
    for e in inp["entries"]:
        kinds[e.get("kind")] = kinds.get(e.get("kind"), 0) + 1
    out = {"session": iso, "win": inp["win"], "rev": inp["doc"].get("rev"), "entries": len(inp["entries"]),
           "entries_in_doc": len([e for e in inp["doc"].get("entries") or [] if isinstance(e, dict)]),
           "kinds": kinds, "counts": {k: len(v) for k, v in j.items()}, **j}
    if n:
        out["timing"] = timing(iso, n, stores=stores)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="session ISO (default: the current Watch session)")
    ap.add_argument("--next", action="store_true", help="judge as the NEXT session's first step (reads so far)")
    ap.add_argument("--dump", action="store_true", help="print ONLY the ✅ doc as JSON")
    ap.add_argument("--n", type=int, default=20, help="timing runs (0 = no timing)")
    a = ap.parse_args(argv)
    if a.dump:
        print(json.dumps(dump(), indent=1, sort_keys=True))
        return 0
    iso = a.date
    if not iso:
        from chart_maps.gajjala_watch import auto as AUTO
        from chart_maps.gajjala_watch import build as BLD
        iso = AUTO._iso(BLD.session_of(datetime.now(timezone.utc))[0])
    if a.next:
        iso = next_session(iso)
    print(json.dumps(run(iso, n=a.n), indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
