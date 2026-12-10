"""🏷 GG tape + premarket tags — the stored read, served (spec tapetags §3.6, package be-serve, 2026-12-10).

Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags".

INFO ONLY — never a filter, sort, gate, push, alert, lane or Auto-Pilot input. `payload` makes ONE `store.served` find and
ONE `store.read_pass` read, NEVER a fetch, and formats the words: every chip text, hover title and ⓘ line below is built
here from the numbers the cron child stored (gg_tags/runner.py) and the house words it passed through verbatim
(QF._control / QF.read_word). Every non-finite number drops its tag; the whole body goes through `rotation.api._scrub`.

Engine names are reused, never retyped: the 🚦 QQQ-flow names (bucket size, the tape end, the read words) are read off
`tape_read.QF` — the ONE file of this package inside the qqq_flow import fence (spec §3.5 / §7.12).
"""
from __future__ import annotations

import importlib
import json
import logging
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from chart_maps.gg_tags import constants as C
from orderflow import darkpool as DP
from orderflow import tape as TP

log = logging.getLogger("chart_maps.gg_tags.serve")
ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[2]

# ── words (format strings live here; numbers come from the stored read) ─────────────────────────────────────────────
PM_WHY = {"no_float": "no float on file", "float_suspect": "float looks wrong — not used",
          "no_volume": "no premarket volume"}
PM_WHY_DEFAULT = "no_volume"                 # no stored block AND no stored reason (the PM step has not run) → "no volume"
TESTING_LINE = C.TESTING_TEXT + " — no measured read yet"
TESTING_SUFFIX = " · " + C.TESTING_TEXT
RETAIL_NOTE = "🛒 not read under $1 — sub-penny prices are ordinary quotes there"
WHY_FAILED = "read failed — {why}"
WHY_BEHIND = "catching up — read through {cursor}"
WHY_THIN = "thin tape — {n} prints"
WHY_NONE = "no prints yet"
NOTE_FAILED = "last read failed — {why}"


def _sib(name: str):
    """A sibling module of this package, imported at call time (the api never imports the cron child at load; tests
    swap the module in sys.modules)."""
    return importlib.import_module("chart_maps.gg_tags." + name)


def _qf():
    return _sib("tape_read").QF


# ── small pure helpers ───────────────────────────────────────────────────────────────────────────────────────────────
def _num(v) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _need(v) -> float:
    """A number the tag cannot be built without — non-finite / missing RAISES (the caller drops the tag)."""
    f = _num(v)
    if f is None:
        raise ValueError("non_finite")
    return f


def _utc(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo is not None else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str) and v.strip():
        try:
            d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return d if d.tzinfo is not None else d.replace(tzinfo=timezone.utc)
    return None


def _et_hm(v) -> Optional[str]:
    d = _utc(v)
    return d.astimezone(ET).strftime("%H:%M") if d else None


def _epoch(v) -> Optional[int]:
    d = _utc(v)
    return int(d.timestamp()) if d else None


def _usd(v) -> str:
    return f"${_need(v):,.0f}"


def _compact(n) -> str:
    from chart_maps.gajjala.tab import _compact as compact     # the card's own compact number (1.2M)
    return compact(n) or "—"


def _signed(n) -> str:
    return f"{int(round(_need(n))):+,}"


def parse_symbols(symbols) -> list:
    """"A,b, a ,C" or a list → the house spellings, de-duplicated by the house fold (first wins), cut at
    C.MAX_SYMBOLS in the asked order."""
    from chart_maps.gajjala_watch import colls as CO
    raw = symbols.split(",") if isinstance(symbols, str) else list(symbols or [])
    out, seen = [], set()
    for s in raw:
        if not isinstance(s, str):
            continue
        h = CO.house(s.strip())
        if not h or CO.fold(h) in seen:
            continue
        seen.add(CO.fold(h))
        out.append(h)
    return out[:C.MAX_SYMBOLS]


# ── the measured verdict (out of C.TESTING only) ─────────────────────────────────────────────────────────────────────
def verdict_text(key) -> Optional[str]:
    """None while `key` is in C.TESTING. Else the frozen study's words for the tag's feature ids, from
    backend/<C.MEASURED_TAPE> — RAISES when the file, a feature id or an outcome is missing (never a made-up verdict)."""
    if key in C.TESTING:
        return None
    ids = C.STUDY_FEATURES[key]
    data = json.loads((BACKEND / C.MEASURED_TAPE).read_text(encoding="utf-8"))
    words = data["words"]
    parts = []
    for fid in ids:
        per = words[fid]
        parts.append(fid + ": " + ", ".join(f"{o} {per[o]}" for o in C.STUDY_OUTCOMES))
    return f"Measured ({C.STUDY_ID}): " + " · ".join(parts)


def _testing_of(key) -> tuple:
    """(testing, last line). A key out of C.TESTING whose verdict cannot be read stays TESTING — never a tag with
    neither line."""
    if key in C.TESTING:
        return True, TESTING_LINE
    try:
        v = verdict_text(key)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: verdict for %s unreadable: %s", key, type(exc).__name__)
        return True, TESTING_LINE
    return (False, v) if v else (True, TESTING_LINE)


# ── tape tags (one builder per key; a builder returns None when its number does not exist, RAISES on non-finite) ───
def _tone_of_word(word) -> str:
    rw = _qf().READ_WORDS
    return "buy" if word == rw[0] else ("sell" if word == rw[1] else "flat")


def _buyers(read: dict) -> Optional[tuple]:
    if read.get("buy_share") is None:
        return None
    b = _need(read["buy_share"])
    b_s = f"{b:.0f}"
    s_s = f"{100 - int(b_s):.0f}"
    head = f"Buyers {b_s}% · sellers {s_s}% of sided shares"
    lines = [head]
    for k in ("headline", "detail"):
        if isinstance(read.get(k), str) and read[k].strip():
            lines.append(read[k])
    qf = _qf()
    lines.append(f"Session {_signed(read.get('delta_sh'))} sh · last {TP.LATE_WINDOW_MIN} min "
                 f"{_signed(read.get('late_delta_sh'))} sh — {qf.BUCKET_SEC // 60}-minute buckets through "
                 f"{read.get('as_of')} ET (the 🚦 QQQ-flow window, not the Tape tab's)")
    lines.append(C.RULE_NOTE)
    return f"{C.GLYPH['buyers']} {b_s}%", round(b, 1), _tone_of_word(read.get("word")), head, lines


def _bursts(read: dict) -> Optional[tuple]:
    bu = read.get("bursts") if isinstance(read.get("bursts"), dict) else {}
    buy, sell = int(_need(bu.get("buy") or 0)), int(_need(bu.get("sell") or 0))
    n = buy + sell
    if n < 1:
        return None
    tone = "buy" if sell == 0 else ("sell" if buy == 0 else "flat")
    head = f"{n} bursts today: {buy} buy · {sell} sell"
    lines = [head]
    last = bu.get("last") if isinstance(bu.get("last"), dict) else None
    if last and last.get("time_et") and last.get("side"):
        lines.append(f"Last {last['time_et']} ET — {last['side']} {_usd(last.get('dollars'))}")
    lines.append(f"A burst = {TP.BURST_WINDOW_SEC} s, ≥ ${TP.BURST_MIN_DOLLARS:,.0f}, ≥ {TP.BURST_ONE_SIDED:.0%} one side, "
                 f"≥ {TP.BURST_MIN_TRADES} prints; up to {TP.BURSTS_MAX} per {_qf().BUCKET_SEC // 60} min")
    return f"{C.GLYPH['bursts']} {n}", float(n), tone, head, lines


def _blocks(read: dict) -> Optional[tuple]:
    bl = read.get("blocks") if isinstance(read.get("blocks"), dict) else {}
    if bl.get("n") is None:
        return None
    n = int(_need(bl["n"]))
    if n < 1:
        return None
    text = f"{C.GLYPH['blocks']} {_compact(n) if n > 999 else n}"
    head = f"{n:,} block prints (≥ {DP.BLOCK_MIN_SHARES:,} sh or ≥ ${DP.BLOCK_MIN_DOLLARS:,.0f})"
    lines = [head, f"Bought {_usd(bl.get('buy_usd') or 0)} · sold {_usd(bl.get('sell_usd') or 0)} · "
                   f"unsided {_usd(bl.get('unsided_usd') or 0)}"]
    if read.get("price") is not None:
        px = _need(read["price"])
        lines.append(f"At ${px:,.2f} a {DP.BLOCK_MIN_SHARES:,}-share print is {_usd(px * DP.BLOCK_MIN_SHARES)}")
    return text, float(n), "flat", head, lines


def _dark(read: dict) -> Optional[tuple]:
    if read.get("dark_pct") is None:
        return None
    d = _need(read["dark_pct"])
    head = f"{d:.1f}% of volume printed off-exchange"
    return (f"{C.GLYPH['dark']} {d:.0f}%", round(d, 1), "flat", head,
            [head, "Dark pools and retail wholesalers — the tape can't split them"])


def _retail(read: dict) -> Optional[tuple]:
    if read.get("retail_pct") is None:
        return None
    r = _need(read["retail_pct"])
    n = int(_need(read.get("retail_prints") or 0))
    head = f"{r:.1f}% of volume = sub-penny off-exchange prints ({n:,} prints)"
    return f"{C.GLYPH['retail']} {r:.0f}%", round(r, 1), "flat", head, [head, "Unsigned — no quotes pulled"]


BUILDERS = {"buyers": _buyers, "bursts": _bursts, "blocks": _blocks, "dark": _dark, "retail": _retail}


def tag_rows(read: dict, testing: Optional[dict] = None) -> list:
    """The served tape tags in C.KEYS order; a tag is a row ONLY when its number exists. A non-finite number drops
    that tag (one log line), never the row. `testing` = {key: (testing, last line)} (built once per payload)."""
    out = []
    for key in C.TAPE_KEYS:
        try:
            got = BUILDERS[key](read)
        except Exception as exc:                                # noqa: BLE001
            log.warning("gg tape tags: %s tag dropped: %s", key, type(exc).__name__)
            continue
        if got is None:
            continue
        text, value, tone, head, lines = got
        is_t, last = (testing or {}).get(key) or _testing_of(key)
        out.append({"key": key, "text": text, "value": value, "tone": tone, "testing": is_t,
                    "title": head + (TESTING_SUFFIX if is_t else ""), "lines": lines + [last]})
    return out


# ── 🅿️ ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _pm_block(pm: dict) -> Optional[dict]:
    """The served 🅿️ from the stored block (gg_tags/pm.py `block`); None when its numbers are missing / non-finite."""
    PM = _sib("pm")
    from daytrading import data as DD
    try:
        pct, vol = _need(pm.get("pct")), _need(pm.get("volume"))
        if pct <= 0 or vol <= 0:
            return None
        text = PM.pm_text(pct)
        pct_words = text.replace(C.GLYPH["pm"], "", 1).strip()
        final = pm.get("final") is True
        of = pm.get("of")
        if not isinstance(of, str) or not of.strip():
            raise ValueError("no_basis")
        ft = pm.get("float_text")
        head = f"Premarket volume {_compact(vol)} = {pct_words} of {of}" + (f" ({ft})" if ft else "")
        as_of = _et_hm(pm.get("as_of"))
        if final:
            second = (f"Premarket {DD.ET_PREMARKET_OPEN.strftime('%H:%M')}–{DD.ET_RTH_OPEN.strftime('%H:%M')} ET, "
                      "final")
        else:
            second = f"Premarket so far, as of {as_of} ET" if as_of else "Premarket so far"
        lines = [head, second] + [s for s in (PM.measured_lines() or []) if isinstance(s, str)]
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: pm block dropped: %s", type(exc).__name__)
        return None
    return {"key": "pm", "text": text, "pct": round(pct, 2), "of": of, "final": final, "as_of_et": as_of,
            "title": head, "lines": lines}


# ── one row ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def _cursor_m(cursor) -> Optional[int]:
    try:
        return _qf()._min(cursor) if cursor else None
    except Exception:                                           # noqa: BLE001
        return None


def row_of(doc: dict, *, live: bool, now: datetime, target: Optional[str], testing: dict) -> dict:
    """One symbol's served row from its stored doc (store.served projection)."""
    qf = _qf()
    row: dict = {}
    pm = doc.get("pm") if isinstance(doc.get("pm"), dict) else None
    blk = _pm_block(pm) if pm else None
    if blk:
        row["pm"] = blk
    else:
        why = doc.get("pm_why") if doc.get("pm_why") in PM_WHY else PM_WHY_DEFAULT
        row["pm_why"] = PM_WHY[why]

    read = doc.get("read") if isinstance(doc.get("read"), dict) else {}
    fails = doc.get("fails") if isinstance(doc.get("fails"), dict) else {}
    n_fail = _num(fails.get("n")) or 0
    failed = WHY_FAILED.format(why=fails.get("last_why") or "error") if n_fail > 0 else None
    cursor = doc.get("cursor")
    cur_m, tgt_m = _cursor_m(cursor), _cursor_m(target)
    # Review 2026-12-10: "catching up" only while the child can still catch up (inside the live window). After the
    # close / on a closed day the read is final (spec §2.8, C4) — the fold's own "Read through HH:MM ET" says how far.
    behind = (WHY_BEHIND.format(cursor=qf._hm_s(cur_m))
              if live and cur_m is not None and tgt_m is not None and cur_m < tgt_m else None)

    if read.get("state") == "ok":
        notes = []
        if failed:
            notes.append(NOTE_FAILED.format(why=fails.get("last_why") or "error"))
        if behind:
            notes.append(behind)
        if read.get("retail_pct") is None and read.get("retail_why") == "under_1":
            notes.append(RETAIL_NOTE)
        read_at = _epoch(doc.get("read_at"))
        stale = bool(live and read_at is not None and now.timestamp() - read_at > C.STALE_SEC)
        final = bool((not live) and cur_m is not None and cur_m == qf._min(qf.TAPE_END_HM))
        n = _num(read.get("n"))
        row["tape"] = {"as_of_et": read.get("as_of") if isinstance(read.get("as_of"), str) else None,
                       "read_at": read_at, "n": int(n) if n is not None else None,
                       "stale": stale, "final": final, "notes": notes, "tags": tag_rows(read, testing)}
    else:
        if failed:
            why = failed
        elif behind:
            why = behind
        elif read.get("state") == "thin":
            why = WHY_THIN.format(n=int(_num(read.get("n")) or 0))
        else:
            why = WHY_NONE
        row["tape_why"] = why
    return row


# ── the payload ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _legend(testing: dict) -> list:
    out = []
    for key in C.KEYS:
        is_t = key != "pm" and testing[key][0]
        out.append({"key": key, "glyph": C.GLYPH[key], "name": C.NAME[key], "testing": is_t,
                    "note": C.TESTING_TEXT if is_t else None})
    return out


def _pass_block(p: Optional[dict]) -> Optional[dict]:
    if not isinstance(p, dict):
        return None
    names = p.get("names")
    names = len(names) if isinstance(names, (list, tuple)) else (int(_num(names)) if _num(names) is not None else None)
    faults = p.get("faults")
    nf = (sum(int(_num(v) or 0) for v in faults.values()) if isinstance(faults, dict)
          else (int(_num(faults)) if _num(faults) is not None else None))
    behind = _num(p.get("behind"))
    wall = _num(p.get("wall_s"))
    return {"at_et": _et_hm(p.get("at")), "target_et": p.get("target") if isinstance(p.get("target"), str) else None,
            "names": names, "behind": int(behind) if behind is not None else None, "faults": nf,
            "wall_s": round(wall, 1) if wall is not None else None, "busy_at_et": _et_hm(p.get("busy_at"))}


def _closed(state: str, **extra) -> dict:
    return {"state": state, **extra, "rows": {}}


def _db():
    from portfolio.store import _get_db
    db = _get_db()
    if db is None:
        raise RuntimeError("no database")
    return db


def payload(symbols, now=None, db=None) -> dict:
    """The served body. Never raises: switch off → state "off"; any fault → state "error" with the exception's type
    name. ONE `store.served` + ONE `store.read_pass`; nothing is fetched."""
    from rotation.api import _scrub
    try:
        if not _sib("runner").enabled():
            return _closed("off")
        from chart_maps.gajjala import tab
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        session, _is_today, live = tab.session_for(now)
        session_iso = session.isoformat()
        names = parse_symbols(symbols)
        testing = {k: _testing_of(k) for k in C.TAPE_KEYS}
        rows: dict = {}
        pass_doc = None
        if names:
            ST = _sib("store")
            d = db if db is not None else _db()
            got = ST.served(d, session_iso, names) or {}
            pass_doc = ST.read_pass(d)
            from chart_maps.gajjala_watch import colls as CO
            by_fold = {CO.fold(k): v for k, v in got.items() if isinstance(v, dict)}
            target = None
            if isinstance(pass_doc, dict) and str(pass_doc.get("session") or "") == session_iso:
                target = pass_doc.get("target") if isinstance(pass_doc.get("target"), str) else None
            for sym in names:
                doc = by_fold.get(CO.fold(sym))
                if doc is None:
                    continue
                rows[sym] = row_of(doc, live=bool(live), now=now, target=target, testing=testing)
        body = {"state": "ok", "session": session_iso, "live": bool(live),
                "served_at_et": now.astimezone(ET).strftime("%H:%M"),
                "max_symbols": C.MAX_SYMBOLS, "ttl_sec": C.CADENCE_SEC, "stale_after_sec": C.STALE_SEC,
                "rule": C.RULE, "pass": _pass_block(pass_doc), "legend": _legend(testing), "rows": rows}
        return _scrub(body)
    except Exception as exc:                                    # noqa: BLE001 — never a 500
        log.warning("gg tape tags: payload failed: %s", type(exc).__name__)
        return _closed("error", reason=type(exc).__name__)


def iter_strings(o) -> Iterable[str]:
    """Every string in a served body (tests and the wording guards walk it)."""
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from iter_strings(k)
            yield from iter_strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from iter_strings(v)
