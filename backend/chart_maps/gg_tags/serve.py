"""🏷 GG tape + premarket tags — words and bodies (spec tapetap rev 2 §3.4, package be-on-tap, 2026-12-10).

Ajay 2026-12-10, on the five tape reads: "Yes please dd these love it", then "May be add tags". His pick 2026-12-10:
"🅿️ now, tape on tap".

INFO ONLY — never a filter, sort, gate, push, alert, lane or Auto-Pilot input. Two bodies are built here:
  * `payload` (the batched GET) — 🅿️ ONLY: ONE `store.served` find and ONE `store.read_pass` read, NEVER a fetch, and
    never the on-tap module. A row is the 🅿️ block or its reason; a doc that still holds an old tape read serves none.
  * `read_body` (the on-tap GET, built by on_tap.py) — ONE name's tape tags from a read made on tap, or `unread` with
    the served reason (failed › thin › no prints › busy). A failed pull never becomes a tag.
Every chip text, hover title and ⓘ line is built here from the numbers (QF._control / QF.read_word words passed
through verbatim). Every non-finite number drops its tag; each body goes through `rotation.api._scrub`.

Engine names are reused, never retyped: the 🚦 QQQ-flow names (bucket size, the read words) are read off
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
WHY_THIN = "thin tape — {n} prints"
WHY_NONE = "no prints yet"
WHY_BUSY = "another tape read is running — open again in a moment"   # MINE · HIS CALL 23
STATE_BUSY = "busy"                         # the on-tap outcome when another name is being read (on_tap.py)
READ_STATES = ("ok", "unread")              # the on-tap body's `read`

# ── 🅿️ # and the page history (spec ptag rev 2 §3.2, package be-ptag, 2026-12-13) ──────────────────────────────────
# Ajay 2026-12-13: "Give a # to Ptag to if its was more than one for a stocks.. I notcied CABO was on our list for quite
# sometime I entered and exited that trade butit made good money at the end". Display only — never a sort / filter /
# gate / push. Counted at serve time from the stored docs of the 📅 window (runseat.keep_window — the runners' own
# WC.RUNNERS_KEEP_SESSIONS); every session the chip PRINTED counts (the 🅿️ study's n_any); the denominator is the
# window sessions ON FILE, never the window length.
COUNT_FROM = 2                                # his "more than one" (2026-12-13) — == the 🅿️ study's REPEAT_MIN
COUNT_TEXT = "#{n}"                           # MINE — "×" is taken: the chip prints "🅿️ ×1.2" for 1.2× float
COUNT_DAY = "{date} {text}"                   # runseat._dayword(day) + that day's chip words without the glyph
COUNT_DAYS_JOIN = ", "                        # MINE
COUNT_HEAD = C.GLYPH["pm"] + " {count}printed on {n} of the {ms} on file: {days}"   # count "" (chip) | "#3 — " (page)
COUNT_SESSIONS_ONE = "1 session"
COUNT_SESSIONS = "{m} sessions"
COUNT_OVER = "; {k} of the {n} at or over the ⓘ's {cut}% cut"    # cut = pm.measured()["cut_pct"]; dropped when none
COUNT_LINE = ("{head}{over}. # counts every session the chip printed a number, whatever its size. No float on file, a "
              "float that looks wrong or no premarket volume: not counted. Looked at: the last {keep} sessions. "
              + C.TESTING_TEXT + " — the count is not measured.")
PAGE_NONE = "no " + C.GLYPH["pm"] + " on the {ms} on file"
PAGE_SINCE = (C.GLYPH["pm"] + " is on file for {m} of the last {keep} sessions (since {first}) — an A+ day before that "
              "shows \"not on file\".")
PAGE_UNFILED = C.GLYPH["pm"] + " is not on file for any of the last {keep} sessions."
PAGE_FAULT = C.GLYPH["pm"] + " could not be read this time — the names, dates and order are right."
PAGE_KEYS = ("state", "keep", "on_file", "note", "by")
PAGE_ROW_KEYS = ("days", "count", "count_text", "summary")
COUNT_KEYS = ("count", "count_text", "count_of", "count_over", "sessions")   # served on the 🅿️ block ONLY when # shows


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
def _printable(pm) -> Optional[tuple]:
    """(pct, volume, of) when the chip prints: pct and volume finite and > 0 and `of` a non-empty word — else None. THE
    one print test: `_pm_block` prints with it and the # counts with it (2026-12-13)."""
    if not isinstance(pm, dict):
        return None
    pct, vol, of = _num(pm.get("pct")), _num(pm.get("volume")), pm.get("of")
    if pct is None or vol is None or pct <= 0 or vol <= 0 or not isinstance(of, str) or not of.strip():
        return None
    return pct, vol, of


def day_text(pm) -> Optional[str]:
    """That session's chip words without the glyph ("38%", "×1.2", "0.3%") when it printed; else None."""
    p = _printable(pm)
    if p is None:
        return None
    return _sib("pm").pm_text(p[0]).replace(C.GLYPH["pm"], "", 1).strip()


def _pm_block(pm: dict, count: Optional[dict] = None) -> Optional[dict]:
    """The served 🅿️ from the stored block (gg_tags/pm.py `block`); None when its numbers are missing / non-finite.
    `count` (count_of's answer) adds the # ONLY when it has a count_text (n >= COUNT_FROM): text "🅿️ 42% #3", the title
    gains the count head, the count line goes LAST, and the COUNT_KEYS appear. count None / under COUNT_FROM → every byte
    as before 2026-12-13."""
    PM = _sib("pm")
    from daytrading import data as DD
    try:
        p = _printable(pm)
        if p is None:
            return None
        pct, vol, of = p
        text = PM.pm_text(pct)
        pct_words = text.replace(C.GLYPH["pm"], "", 1).strip()
        final = pm.get("final") is True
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
    out = {"key": "pm", "text": text, "pct": round(pct, 2), "of": of, "final": final, "as_of_et": as_of,
           "title": head, "lines": lines}
    if isinstance(count, dict) and count.get("count_text"):
        out["text"] = f"{text} {count['count_text']}"
        out["title"] = f"{head} · {count['head']}{count['over_text']}"
        out["lines"] = lines + [count["line"]]
        out.update({"count": count["n"], "count_text": count["count_text"], "count_of": count["m"],
                    "count_over": count["over"], "sessions": [dict(x) for x in count["sessions"]]})
    return out


# ── 🅿️ # — the count over the 📅 window (2026-12-13) ────────────────────────────────────────────────────────────────
def _rs():
    from chart_maps.gajjala_watch import runseat as RS             # call time — nothing new at module load
    return RS


def window_isos(session) -> list:
    """[d.isoformat() for d in runseat.keep_window(session)] — the 📅 runners window, today included, oldest first."""
    return [d.isoformat() for d in _rs().keep_window(session)]


def _dayword(iso: str) -> str:
    from datetime import date
    return _rs()._dayword(date.fromisoformat(iso[:10]))


def _cut() -> Optional[float]:
    """The ⓘ's measured cut, by name: pm.measured()["cut_pct"] when finite and > 0; else None (the clause drops)."""
    try:
        v = _num((_sib("pm").measured() or {}).get("cut_pct"))
    except Exception as exc:                                    # noqa: BLE001
        log.info("gg tape tags: no measured cut (%s)", type(exc).__name__)
        return None
    return v if v is not None and v > 0 else None


def _ms(m: int) -> str:
    return COUNT_SESSIONS_ONE if m == 1 else COUNT_SESSIONS.format(m=m)


def _head(prefix: str, rows: list, m: int) -> str:
    days = COUNT_DAYS_JOIN.join(COUNT_DAY.format(date=_dayword(r["date"]), text=r["text"]) for r in rows)
    return COUNT_HEAD.format(count=prefix, n=len(rows), ms=_ms(m), days=days)


def history(db, isos, names, *, today=None) -> dict:
    """{"on_file": [iso…], "days": {SYM: [{"date", "text", "pct"} … oldest first]}} — `days` holds ONLY the sessions
    the chip printed (`_printable`). ONE store.pm_history over `isos` minus `today` (the caller holds today's doc) + ONE
    store.sessions_on_file over ALL of `isos`. RAISES."""
    ST = _sib("store")
    isos = [str(i)[:10] for i in (isos or [])]
    want = set(isos)
    syms = []
    for s in names or []:
        if isinstance(s, str) and s.strip() and s.strip().upper() not in syms:
            syms.append(s.strip().upper())
    past = [i for i in isos if i != today]
    got = ST.pm_history(db, past, syms) if (past and syms) else {}
    on_file = sorted(i for i in (ST.sessions_on_file(db, isos) if isos else []) if i in want)
    days: dict = {}
    for s in syms:
        per = got.get(s) if isinstance(got, dict) and isinstance(got.get(s), dict) else {}
        rows = []
        for iso in sorted(per):
            if iso not in want or iso == today:
                continue
            t = day_text(per[iso])
            if t:
                rows.append({"date": iso, "text": t, "pct": round(_printable(per[iso])[0], 2)})
        days[s] = rows
    return {"on_file": on_file, "days": days}


def count_of(days, on_file, keep) -> Optional[dict]:
    """One name's count from its `history` days (+ today's own entry, appended by the caller). None when it is empty.
    {"n", "m", "over", "count_text" ("#n" | None under COUNT_FROM), "head", "over_text", "line", "sessions"}.
    m = the sessions on file (a printed session is on file by construction); `over` = how many reached the ⓘ's
    measured cut (None when the file has no cut)."""
    rows = sorted((r for r in (days or []) if isinstance(r, dict) and isinstance(r.get("text"), str) and r["text"]
                   and isinstance(r.get("date"), str)), key=lambda r: r["date"])
    if not rows:
        return None
    n = len(rows)
    m = len(set(on_file or []) | {r["date"] for r in rows})
    cut = _cut()
    k = None
    over_text = ""
    if cut is not None:
        # The rows' pct (2 decimals), NOT the printed day words: 24.6 prints "25%" and is under a 25 cut. Left as the
        # spec's pct >= cut on purpose (review 2026-12-13, HIS CALL: compare the printed words instead).
        k = sum(1 for r in rows if _num(r.get("pct")) is not None and _num(r.get("pct")) >= cut)
        over_text = COUNT_OVER.format(k=k, n=n, cut=_sib("pm")._g(cut))
    head = _head("", rows, m)
    return {"n": n, "m": m, "over": k, "count_text": COUNT_TEXT.format(n=n) if n >= COUNT_FROM else None,
            "head": head, "over_text": over_text, "line": COUNT_LINE.format(head=head, over=over_text, keep=keep),
            "sessions": [{"date": r["date"], "text": r["text"]} for r in rows]}


def _keep_default() -> int:
    from chart_maps.gajjala_watch import constants as WC
    return int(WC.RUNNERS_KEEP_SESSIONS)


def page_history(session, names, db=None) -> dict:
    """The stored 🅿️ of `names` over runseat.keep_window(session), in words — for a page that prints PAST days (the 🅰️
    page, spec ptag rev 2 §3.0 — the ONE seam). NEVER raises. Reads: ONE store.pm_history find + ONE
    store.sessions_on_file distinct. Nothing is fetched.
    {"state": "ok" | "off" | "error", "keep": len(window), "on_file": [iso…], "note": PAGE_SINCE / PAGE_UNFILED /
     PAGE_FAULT | None, "by": {SYM: {"days": {iso: "38%"}, "count", "count_text", "summary"}}}
    state "ok" → EVERY asked name is a key of `by` (count 0 included). "off" / "error" → by == {}."""
    keep = _keep_default()
    try:
        if not _sib("runner").enabled():
            return {"state": "off", "keep": keep, "on_file": [], "note": None, "by": {}}
        isos = window_isos(session)
        keep = len(isos)
        asked = []
        for s in names or []:
            if isinstance(s, str) and s.strip() and s.strip() not in asked:
                asked.append(s.strip())
        h = history(db if db is not None else _db(), isos, asked)
        on_file = list(h["on_file"])
        by: dict = {}
        for s in asked:
            rows = h["days"].get(s.upper()) or []
            c = count_of(rows, on_file, keep)
            if c is None:
                by[s] = {"days": {}, "count": 0, "count_text": None,
                         "summary": PAGE_NONE.format(ms=_ms(len(on_file))) if on_file else None}
                continue
            prefix = (c["count_text"] + " — ") if c["count_text"] else ""
            by[s] = {"days": {r["date"]: r["text"] for r in c["sessions"]}, "count": c["n"],
                     "count_text": c["count_text"], "summary": _head(prefix, c["sessions"], c["m"]) + c["over_text"]}
        if not on_file:
            note = PAGE_UNFILED.format(keep=keep)
        elif len(on_file) < keep:
            note = PAGE_SINCE.format(m=len(on_file), keep=keep, first=_dayword(on_file[0]))
        else:
            note = None
        return {"state": "ok", "keep": keep, "on_file": on_file, "note": note, "by": by}
    except Exception as exc:                                    # noqa: BLE001 — never raises
        log.warning("gg tape tags: page history failed: %s", type(exc).__name__)
        return {"state": "error", "keep": keep, "on_file": [], "note": PAGE_FAULT, "by": {}}


# ── one row (🅿️ only) ───────────────────────────────────────────────────────────────────────────────────────────────
def row_of(doc: dict, count: Optional[dict] = None) -> dict:
    """🅿️ only: {"pm": _pm_block(...)} or {"pm_why": PM_WHY[...]} (PM_WHY_DEFAULT when neither is stored). Nothing of
    the tape — the tape is read on tap (`read_body`); an old stored `read` / `cursor` / `fails` is never served.
    `count` → the # on the block (see `_pm_block`); never on a `pm_why` row."""
    pm = doc.get("pm") if isinstance(doc.get("pm"), dict) else None
    blk = _pm_block(pm, count) if pm else None
    if blk:
        return {"pm": blk}
    why = doc.get("pm_why") if doc.get("pm_why") in PM_WHY else PM_WHY_DEFAULT
    return {"pm_why": PM_WHY[why]}


# ── one on-tap read ──────────────────────────────────────────────────────────────────────────────────────────────────
def tape_block(read: dict, *, read_at, final: bool) -> dict:
    """The served tape of an ok read: exactly six keys. NO "stale" [C7]: a kept read lives one QF.BUCKET_SEC bucket and
    C.STALE_SEC is two of them (F26), so a served flag could never be true — the page ages the read it HOLDS from
    read_at + stale_after_sec + live."""
    n = _num(read.get("n"))
    notes = [RETAIL_NOTE] if (read.get("retail_pct") is None and read.get("retail_why") == "under_1") else []
    return {"as_of_et": read.get("as_of") if isinstance(read.get("as_of"), str) else None,
            "read_at": _epoch(read_at), "n": int(n) if n is not None else None, "final": bool(final),
            "notes": notes, "tags": tag_rows(read, {k: _testing_of(k) for k in C.TAPE_KEYS})}


def unread_why(outcome: dict) -> str:
    """The ONE served reason of an outcome that is not an ok read: failed › thin › no prints › busy; anything else is
    a failed read ("error") — never a zero, never a tag."""
    o = outcome if isinstance(outcome, dict) else {}
    st = o.get("state")
    if st == "failed":
        why = o.get("why")
        return WHY_FAILED.format(why=why if isinstance(why, str) and why.strip() else "error")
    if st == "thin":
        return WHY_THIN.format(n=int(_num(o.get("n")) or 0))
    if st == "no_prints":
        return WHY_NONE
    if st == STATE_BUSY:
        return WHY_BUSY
    return WHY_FAILED.format(why="error")


def read_body(sym, session_iso, *, live, now, outcome, read_at=None, final=False, cached=False) -> dict:
    """The owner's on-tap body (not yet scrubbed). outcome["state"] == "ok" → read "ok" + "tape"; else read "unread" +
    "why" and NO "tape" key. `session` rides in both (the page draws a held read only in its own session) [C2]."""
    now = _utc(now) or datetime.now(timezone.utc)
    body = {"state": "ok", "symbol": sym, "session": session_iso, "live": bool(live),
            "served_at_et": now.astimezone(ET).strftime("%H:%M"), "stale_after_sec": C.STALE_SEC, "rule": C.RULE}
    if isinstance(outcome, dict) and outcome.get("state") == "ok":
        body.update({"read": READ_STATES[0], "cached": bool(cached),
                     "tape": tape_block(outcome, read_at=read_at, final=final)})
    else:
        body.update({"read": READ_STATES[1], "cached": bool(cached), "why": unread_why(outcome)})
    return body


# ── the payload ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _legend(testing: dict) -> list:
    out = []
    for key in C.KEYS:
        is_t = key != "pm" and testing[key][0]
        out.append({"key": key, "glyph": C.GLYPH[key], "name": C.NAME[key], "testing": is_t,
                    "note": C.TESTING_TEXT if is_t else None})
    return out


def _pass_block(p: Optional[dict]) -> Optional[dict]:
    """The 🅿️ pass doc, served: {"at_et", "names", "wall_s", "busy_at_et"} (no tape counters — the pass reads no tape)."""
    if not isinstance(p, dict):
        return None
    names = p.get("names")
    names = len(names) if isinstance(names, (list, tuple)) else (int(_num(names)) if _num(names) is not None else None)
    wall = _num(p.get("wall_s"))
    return {"at_et": _et_hm(p.get("at")), "names": names,
            "wall_s": round(wall, 1) if wall is not None else None, "busy_at_et": _et_hm(p.get("busy_at"))}


def _closed(state: str, **extra) -> dict:
    return {"state": state, **extra, "rows": {}}


def _db():
    from portfolio.store import _get_db
    db = _get_db()
    if db is None:
        raise RuntimeError("no database")
    return db


def _counts(db, session, session_iso: str, docs: dict) -> dict:
    """{SYM: count_of(...)} for the names whose chip prints TODAY (2026-12-13). No name prints → {} and NO read. Else
    ONE history find + ONE distinct, whatever the number of names. A fault → {} + ONE log line (rows served without
    the #)."""
    today = {s: d.get("pm") for s, d in docs.items() if _printable(d.get("pm"))}
    if not today:
        return {}
    try:
        isos = window_isos(session)
        h = history(db, isos, list(today), today=session_iso)
        out = {}
        for s, pm in today.items():
            mine = list(h["days"].get(s.upper()) or [])
            mine.append({"date": session_iso, "text": day_text(pm), "pct": round(_printable(pm)[0], 2)})
            out[s] = count_of(mine, h["on_file"], len(isos))
        return out
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gg tape tags: pm count unavailable: %s", type(exc).__name__)
        return {}


def payload(symbols, now=None, db=None) -> dict:
    """The batched body (🅿️ only). Never raises: switch off → state "off"; any fault → state "error" with the
    exception's type name. ONE `store.served` + ONE `store.read_pass` (+ ONE history find + ONE distinct when a chip
    prints, for the # — 2026-12-13); nothing is fetched, on_tap is never imported."""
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
            docs = {sym: by_fold[CO.fold(sym)] for sym in names if by_fold.get(CO.fold(sym)) is not None}
            counts = _counts(d, session, session_iso, docs)
            for sym, doc in docs.items():
                rows[sym] = row_of(doc, counts.get(sym))
        body = {"state": "ok", "session": session_iso, "live": bool(live),
                "served_at_et": now.astimezone(ET).strftime("%H:%M"),
                "max_symbols": C.MAX_SYMBOLS, "ttl_sec": C.CADENCE_SEC,
                "pass": _pass_block(pass_doc), "legend": _legend(testing), "rows": rows}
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
