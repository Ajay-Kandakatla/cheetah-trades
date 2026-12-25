"""⏭️ Next in line — ranks 81–240 on the 🏎️ Dual Momentum tab (Ajay 2026-12-19).

The ask (relayed 2026-12-19), item 2 of his message: "for 2 Yes" — the
"next in line" list from the 2026-12-18 Dual Momentum study's his-call list.

WHAT IT IS. The names the ONE ranking engine (`sepa.dual_momentum.compute`)
ranks just under the tab's pool: ranks `pool+1 .. NEAR_MULT*pool`, the study's
`near` band by formula. The tab's memo asks the engine ONCE for
`engine_top_n(pool)` picks and slices; the rank does not depend on `top_n`.

A FACT LIST, NEVER A SIGNAL. It gates, sorts, pushes and alerts nothing. Every
sentence it serves carries the study's measured verdict, read from a generated
extract of the frozen study's results file (`DATA_PATH`, written by
`scripts/dm_ahead_extract_2026_12_19.py`, pinned field-for-field by tests).
No study figure is typed in this module. A missing extract, a judged cell
whose word is not the no-edge word, or a span other than the verdict half
means the list is NOT served (fail closed).

PURE: no Mongo, no clock, no network, no file write. The only read is the
extract file (cached per file stamp).

V2 (DM_V2_ON, spec 2026-12-24 §5.1 "Next in line"). The sessions ledger
(`dm_next_store`) and the study both counted v1's ranks. While v2 is served
the board asks `block(..., old_ranking=True)`: every "Sessions here" cell is a
dash, the sessions note says the counts are on the old ranking, and the
headline and limits carry OLD_RANKING_TEXT. No v2 ledger is built here.
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import date
from pathlib import Path
from typing import Optional

from chart_maps import dual_momentum_tab as DMT

log = logging.getLogger("chart_maps.dm_next")

STUDY_ID = "dm_ahead_2026_12_18"
DATA_PATH = Path(__file__).resolve().parent / "data" / "dm_ahead_2026_12_18.json"
STUDY_DOC = "docs/research/dm_ahead_2026_12_18.md"
RESULTS_REL = "eod-audits/research/2026-12-18_dm_ahead/results.json"
NEAR_MULT = 3                      # the study's dm_const.NEAR_MULT (dm_const.py:191) — test-pinned, defined once
MISS_MULT = 2                      # the study's dm_const.MISS_MULT (dm_const.py:192): the arrival control band
HORIZON = 21                       # path component of the study's one-month cells; verdict() refuses another
SPAN_VERDICT = "later_half"        # the `span` every cited judged cell must carry (= history.verdict_half)
MARK = "\u23ED\uFE0F"              # ⏭️
KIND = "dm_next_in_line"
WORD_NO_EDGE = "NULL"              # every cited judged cell must carry this word or nothing is served
FWD_READS = (("rs_up", "RS rising"), ("stage2", "stage two"), ("new_s2", "newly stage two"),
             ("vcp_base", "a VCP base"), ("dryup", "volume drying up"))
FWD_LEFT_OUT = (("rank_up", "rank climbing"), ("tt", "the trend template"))


def _cell(read: str) -> str:
    return f"q1.fwd.{read}.{HORIZON}"


# name -> path tuple into results.json; the ONE table (the extract script and the tests read it)
VERDICT_PATHS = {
    "study": ("study",), "level": ("level",), "n_cells": ("n_cells",), "words_null": ("words", "NULL"),
    "top_n": ("cohort", "top_n"), "arrivals": ("cohort", "arrivals"),
    "horizon": ("history", "word_horizons", 0),
    "verdict_from": ("history", "verdict_half", 0), "verdict_to": ("history", "verdict_half", 1),
    "panel_first": ("panel", "first"), "panel_last": ("panel", "last"),
    "reach_rate": ("q1", "near", "precision_21"),
    "reach_fired": ("q1", "near", "lift", "21", "fired"),
    "reach_dates": ("q1", "near", "lift", "21", "dates"),
    "reach_numbers_only": ("q1", "near", "numbers_only"),
    "band_word": ("cells", "q1.fwd.near.21", "word"),
    "origin_n": ("cohort", "origin", "21", "n"),
    "origin_near": ("cohort", "origin", "21", "share", "near"),
    "origin_not_on_scan": ("cohort", "origin", "21", "share", "not_on_scan"),
    **{f"fwd_{fld}_{r}": ("cells", _cell(r), fld)
       for r, _lbl in FWD_READS for fld in ("word", "n", "span")},
    "left_out": ("cells_left_out",),
    "arr_word": ("cells", "q2.arr.21", "word"), "arr_xn": ("cells", "q2.arr.21", "xn"),
    "arr_ci_lo": ("cells", "q2.arr.21", "ci", 0), "arr_ci_hi": ("cells", "q2.arr.21", "ci", 1),
    "arr_n": ("cells", "q2.arr.21", "n"), "arr_span": ("cells", "q2.arr.21", "span"),
    "arr_vs_random": ("cells", "q2.arr.21", "vs_random"),
    "parity_overlap": ("parity", "top80_overlap"), "served_top80": ("today", "served_top80"),
    "today_as_of": ("today", "as_of"),
}

# the cited numbers (each must be a finite real, never a bool)
_NUMBERS = ("level", "n_cells", "words_null", "top_n", "arrivals", "horizon", "reach_rate",
            "reach_fired", "reach_dates", "origin_n", "origin_near", "origin_not_on_scan",
            "arr_xn", "arr_ci_lo", "arr_ci_hi", "arr_n", "arr_vs_random", "parity_overlap",
            "served_top80") + tuple(f"fwd_n_{r}" for r, _ in FWD_READS)
_POSITIVE_INTS = ("reach_fired", "reach_dates", "arr_n") + tuple(f"fwd_n_{r}" for r, _ in FWD_READS)
_DATES = ("verdict_from", "verdict_to", "panel_first", "panel_last")
_SHA_RE = re.compile(r"^[0-9a-f]{64}$")

_cache: dict = {}          # {(path, mtime_ns, size): verdict | None}
_logged: set = set()


# ---------------------------------------------------------------------------
# the band
# ---------------------------------------------------------------------------
def pool_n() -> int:
    """The tab's pool — `board.LIMIT_MAX`, read by name (lazy import)."""
    from chart_maps import board
    return int(board.LIMIT_MAX)


def band(pool: int) -> tuple:
    """(lo, hi): lo < rank <= hi."""
    return (int(pool), NEAR_MULT * int(pool))


def miss_hi(pool: int) -> int:
    """Upper rank of the study's arrival control (ranks pool+1 .. this)."""
    return MISS_MULT * int(pool)


def engine_top_n(pool: int) -> int:
    """What the tab's memo asks the engine for: the pool plus the band."""
    return NEAR_MULT * int(pool)


def _rank(p) -> Optional[int]:
    r = p.get("rank") if isinstance(p, dict) else None
    if isinstance(r, bool) or r is None:
        return None
    if isinstance(r, int):
        return r
    if isinstance(r, float) and math.isfinite(r) and r == int(r):
        return int(r)
    return None


def _sym(p) -> str:
    return str((p or {}).get("symbol") or "").strip().upper() if isinstance(p, dict) else ""


def _in_band(picks, pool: int, exclude=()) -> list:
    lo, hi = band(pool)
    taken = set(exclude)
    out = []
    for p in picks or []:
        if not isinstance(p, dict):
            continue
        r, s = _rank(p), _sym(p)
        if r is None or not (lo < r <= hi) or not s or s in taken:
            continue
        taken.add(s)
        out.append(p)
    out.sort(key=lambda p: (_rank(p), _sym(p)))
    return out


def split(picks, pool: int) -> tuple:
    """(top, near). top = the dicts of picks[:pool]; near = the dicts of
    picks[pool:NEAR_MULT*pool] whose rank is in the band, symbol non-empty,
    not in top, not repeated — sorted by (rank, symbol)."""
    picks = picks if isinstance(picks, list) else list(picks or [])
    pool = int(pool)
    top = [p for p in picks[:pool] if isinstance(p, dict)]
    top_syms = {_sym(p) for p in top}
    near = _in_band(picks[pool:engine_top_n(pool)], pool, exclude=top_syms)
    return top, near


# ---------------------------------------------------------------------------
# the verdict — read from the generated extract, fail closed
# ---------------------------------------------------------------------------
def _log_once(key, msg: str) -> None:
    if key not in _logged:
        _logged.add(key)
        log.warning("dm next in line: verdict unusable (%s) — the list is not served", msg)


def _finite(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(float(v)))


def _iso_date(v) -> bool:
    if not isinstance(v, str) or len(v) != 10:
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _check(doc) -> tuple:
    """(verdict dict, None) or (None, why)."""
    if not isinstance(doc, dict):
        return None, "not an object"
    if doc.get("study") != STUDY_ID:
        return None, "wrong study"
    fields = doc.get("fields")
    if not isinstance(fields, dict):
        return None, "no fields"
    v: dict = {}
    for name, path in VERDICT_PATHS.items():
        f = fields.get(name)
        if not isinstance(f, dict) or "value" not in f:
            return None, f"field {name} missing"
        if list(f.get("path") or []) != list(path):
            return None, f"field {name} path changed"
        v[name] = f["value"]
    sha = doc.get("source_sha256")
    if not isinstance(sha, str) or not _SHA_RE.match(sha):
        return None, "source sha"
    if v["study"] != STUDY_ID:
        return None, "wrong study field"
    for name in _NUMBERS:
        if not _finite(v[name]):
            return None, f"{name} not finite"
    if v["horizon"] != HORIZON:
        return None, "horizon"
    words = [v[f"fwd_word_{r}"] for r, _ in FWD_READS] + [v["arr_word"]]
    if any(w != WORD_NO_EDGE for w in words):
        return None, "a judged word is not the no-edge word"
    spans = [v[f"fwd_span_{r}"] for r, _ in FWD_READS] + [v["arr_span"]]
    if any(s != SPAN_VERDICT for s in spans):
        return None, "a span is not the verdict half"
    if v["band_word"] is not None:
        return None, "band word"
    if v["reach_numbers_only"] is not True:
        return None, "reach not numbers only"
    if v["origin_n"] != v["arrivals"]:
        return None, "origin n != arrivals"
    left = v["left_out"]
    if not isinstance(left, list):
        return None, "left_out"
    left_cells = {str(x.get("cell")) for x in left if isinstance(x, dict)}
    if any(_cell(r) not in left_cells for r, _ in FWD_LEFT_OUT):
        return None, "a left-out cell missing"
    if not (0 < float(v["level"]) < 100):
        return None, "level"
    for name in _POSITIVE_INTS:
        x = v[name]
        if not isinstance(x, int) or isinstance(x, bool) or x <= 0:
            return None, f"{name} not a positive int"
    for name in _DATES:
        if not _iso_date(v[name]):
            return None, f"{name} not a date"
    if not isinstance(v["today_as_of"], str) or not _iso_date(v["today_as_of"][:10]):
        return None, "today_as_of not a date"
    v["source_sha256"] = sha
    return v, None


def verdict(path=None) -> Optional[dict]:
    """{name: value for every VERDICT_PATHS name, "source_sha256"} from the
    extract, or None when it is unusable. Cached per file stamp; never raises."""
    p = Path(path) if path is not None else DATA_PATH
    try:
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
    except (OSError, TypeError, ValueError):
        _log_once((str(p), "missing"), "extract missing")
        return None
    if key in _cache:
        got = _cache[key]
        return dict(got) if got is not None else None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        v, why = _check(doc)
    except Exception as exc:                                    # noqa: BLE001
        v, why = None, f"unreadable: {type(exc).__name__}"
    if v is None:
        _log_once(key, why or "unknown")
    _cache.clear()
    _cache[key] = v
    return dict(v) if v is not None else None


# ---------------------------------------------------------------------------
# the served sentences — every figure from `v`, the rows or the band constants
# ---------------------------------------------------------------------------
def _pct_share(x) -> int:
    return int(round(100 * float(x)))


def sentences(v: dict, *, pool: int, first: int, last: int, n: int) -> dict:
    lo1 = int(pool) + 1
    hi = engine_top_n(pool)
    mh = miss_hi(pool)
    reach = _pct_share(v["reach_rate"])
    k = len(FWD_READS)
    level = float(v["level"])
    fwd_n = [int(v[f"fwd_n_{r}"]) for r, _ in FWD_READS]
    reads = ", ".join(lbl for _, lbl in FWD_READS)
    left = ", ".join(lbl for _, lbl in FWD_LEFT_OUT)
    vf, vt = v["verdict_from"], v["verdict_to"]
    headline = (f"{MARK} Next in line — {n} names in ranks {first}–{last} · a fact list, not a "
                f"signal · about {reach} in 100 reached the list within a month; none of the "
                f"{k} reads judged on them beat look-alikes after costs")
    lines = [
        (f"Reach rate — of {int(v['reach_fired']):,} name-days in ranks {lo1}–{hi} on "
         f"{int(v['reach_dates'])} monthly dates ({vf} → {vt}), about {reach} in 100 reached "
         f"the list within a month ({int(v['horizon'])} sessions). A plain share: no look-alikes, "
         "no interval."),
        (f"Where arrivals came from — of {int(v['arrivals']):,} arrivals over the full history "
         f"(prices {v['panel_first']} → {v['panel_last']}), {_pct_share(v['origin_near'])}% sat in "
         f"ranks {lo1}–{hi} a month before; {_pct_share(v['origin_not_on_scan'])}% were not on "
         "the scan at all."),
        (f"Reads on these names — none of the {k} judged beat look-alikes after costs "
         f"({vf} → {vt}; {min(fwd_n):,} to {max(fwd_n):,} trades each; intervals at "
         f"{level:.2f}%): {reads}. Too few look-alikes to judge: {left}."),
        (f"Buying on arrival — did not beat ranks {lo1}–{mh} either: "
         f"{float(v['arr_xn']):+.2f}% a trade vs them ({float(v['arr_ci_lo']):+.2f}% to "
         f"{float(v['arr_ci_hi']):+.2f}% at {level:.2f}%, by date; {int(v['arr_n']):,} trades, "
         f"{vf} → {vt}). Against random names on the scan: {float(v['arr_vs_random']):+.2f}% "
         "(numbers only)."),
    ]
    limits = (f"One tape, one-month holds, after costs. The list as a whole was never compared "
              f"with look-alikes, and the arrival control (ranks {lo1}–{mh}) is half of this "
              "list — nothing here is a reason to buy it. The study re-ranked history from its "
              f"own prices: on {str(v['today_as_of'])[:10]} its top {int(v['top_n'])} matched the "
              f"served list on {int(v['parity_overlap'])} of {int(v['served_top80'])}; the overlap "
              f"of ranks {lo1}–{hi} was not measured. Study: {STUDY_DOC}")
    return {"headline": headline, "lines": lines, "limits": limits}


def _day(v) -> Optional[date]:
    if isinstance(v, date):
        return v
    if isinstance(v, str) and _iso_date(v[:10]):
        return date.fromisoformat(v[:10])
    return None


def sessions_note(streak, *, pool: int) -> str:
    lo1, hi = int(pool) + 1, engine_top_n(pool)
    s = streak if isinstance(streak, dict) else {}
    asof = _day(s.get("asof"))
    if s.get("available") is True:
        since = _day(s.get("since"))
        if asof is not None and since is not None:
            return (f"Sessions here = closes in a row in ranks {lo1}–{hi}, as recorded by the scan "
                    f"after each close — through {asof:%a %m-%d}, counted since {since:%a %m-%d}. "
                    "0 = not in these ranks at that close. How long a name has sat here was not "
                    "studied.")
    elif s.get("reason") == "no_record":
        return ("Sessions here: no close recorded yet — counting starts at the next scan after "
                "the close.")
    elif s.get("reason") == "missed" and asof is not None:
        return (f"Sessions here: a close was not recorded (last record {asof:%a %m-%d}) — counts "
                "restart at the next scan after the close.")
    return "Sessions here could not be read this time."


# ---------------------------------------------------------------------------
# the block
# ---------------------------------------------------------------------------
COLUMNS = ({"key": "rank", "label": "Rank"}, {"key": "symbol", "label": "Name"},
           {"key": "return_12m", "label": "12m"}, {"key": "sessions", "label": "Sessions here"})


def _count(x) -> Optional[int]:
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, int):
        return x if x >= 0 else None
    if isinstance(x, float) and math.isfinite(x) and x >= 0 and x == int(x):
        return int(x)
    return None


def _row(p: dict, *, streak_ok: bool, counts: dict, capped: set, href_fn) -> dict:
    sym = _sym(p)
    rank = _rank(p)
    href = None
    if callable(href_fn):
        try:
            href = href_fn(sym)
        except Exception:                                       # noqa: BLE001
            href = None
        href = href if isinstance(href, str) and href else None
    r12 = DMT._f(p.get("return_12m"))
    n = _count(counts.get(sym, 0)) if streak_ok else None
    if n is None:
        txt = "—"
    else:
        txt = f"{n}+" if sym in capped else str(n)
    name = p.get("name")
    return {"symbol": sym, "name": name if isinstance(name, str) and name else sym,
            "href": href, "rank": rank, "rank_text": f"#{rank}",
            "return_12m": r12, "return_12m_text": DMT._pct(r12),
            "sessions": n, "sessions_text": txt}


OLD_RANKING_TEXT = "measured on the old ranking"
OLD_RANKING_SESSIONS_NOTE = ("Sessions here: \u2014 counted on the old ranking. The ledger and the study counted the "
                             "v1 list; this list is ranked by v2, and nothing has counted it yet.")
ON_LIST_TEXT = "on the list"        # the Sessions cell of a rank 1..pool row (Ajay 2026-12-22 "show me all from rank 1")


def top_rows(top, *, pool: int, href_fn=None) -> list:
    """Ranks 1..pool (the tab's own list) as table rows, served above the band —
    Ajay 2026-12-22: "Can you show me all from rank 1 here please?". Same row
    shape as the band; the Sessions cell says ON_LIST_TEXT (the ledger counts
    only the band). Bad rank / empty or repeated symbol / rank outside 1..pool
    -> dropped. Sorted by (rank, symbol). Never raises."""
    try:
        pool = int(pool)
        seen, keep = set(), []
        for p in top if isinstance(top, list) else list(top or []):
            if not isinstance(p, dict):
                continue
            r, s = _rank(p), _sym(p)
            if r is None or not (1 <= r <= pool) or not s or s in seen:
                continue
            seen.add(s)
            keep.append(p)
        keep.sort(key=lambda p: (_rank(p), _sym(p)))
        out = []
        for p in keep:
            row = _row(p, streak_ok=False, counts={}, capped=set(), href_fn=href_fn)
            row["sessions_text"] = ON_LIST_TEXT
            row["on_list"] = True
            out.append(row)
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm next in line: top rows failed: %s", exc)
        return []


def block(near, *, pool: int, streak=None, href_fn=None, verdict_fn=None, top=None,
          old_ranking: bool = False) -> Optional[dict]:
    """The served ⏭️ block, or None (no names in the band, no usable verdict,
    or the study's pool is not this pool). Never raises.

    `old_ranking=True` (v2 served): no session count is shown and the verdict is
    labelled OLD_RANKING_TEXT (see the module text)."""
    try:
        pool = int(pool)
        rows_in = _in_band(near if isinstance(near, list) else list(near or []), pool)
        if not rows_in:
            return None
        v = (verdict_fn or verdict)()
        if not isinstance(v, dict) or v.get("top_n") != pool:
            return None
        s = streak if isinstance(streak, dict) else {}
        streak_ok = s.get("available") is True and not old_ranking
        counts = s.get("sessions") if isinstance(s.get("sessions"), dict) else {}
        capped = {str(x).upper() for x in (s.get("capped") or []) if isinstance(x, str)}
        rows = [_row(p, streak_ok=streak_ok, counts=counts, capped=capped, href_fn=href_fn)
                for p in rows_in]
        first, last = rows[0]["rank"], rows[-1]["rank"]
        txt = sentences(v, pool=pool, first=first, last=last, n=len(rows))
        lo, hi = band(pool)
        tops = top_rows(top, pool=pool, href_fn=href_fn)
        if old_ranking:
            txt = dict(txt, headline=f"{txt['headline']} · {OLD_RANKING_TEXT}",
                       limits=f"{txt['limits']} Every figure here was {OLD_RANKING_TEXT}.")
        out = {"kind": KIND, "is_signal": False, "lo": lo, "hi": hi, "n": len(rows),
                "first_rank": first, "last_rank": last,
                "headline": txt["headline"], "lines": list(txt["lines"]),
                "limits": txt["limits"], "sessions_note": sessions_note(s, pool=pool),
                "columns": [dict(c) for c in COLUMNS],
                "rows": rows,
                "sessions": {"available": streak_ok,
                             "asof": s.get("asof") if streak_ok else None,
                             "since": s.get("since") if streak_ok else None},
                "study": {"id": STUDY_ID, "doc": STUDY_DOC, "results": RESULTS_REL,
                          "sha256": v["source_sha256"]},
                # 2026-12-22 "show me all from rank 1": ranks 1..pool above the band
                "top_rows": tops,
                "top_divider": (f"Ranks 1–{pool}: the Dual Momentum list ({len(tops)} names)"
                                if tops else None),
                "band_divider": (f"Ranks {lo + 1}–{hi}: next in line ({len(rows)} names)"
                                 if tops else None)}
        if old_ranking:
            out["sessions_note"] = OLD_RANKING_SESSIONS_NOTE
            out["ranking_note"] = OLD_RANKING_TEXT
            out["sessions"]["reason"] = "counted_on_old_ranking"
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("dm next in line: block failed: %s", exc)
        return None
