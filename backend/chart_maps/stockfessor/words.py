"""🎓 Stock Fessor — every served word, typed ONCE (spec rev 5 §3.6, the words half). Pure: rules + setup only (the
price formatter is the house one, `gajjala.tab._px`, imported lazily — one formatter per concept).

Every number in a word is BUILT from a `rules` constant (read at call time) or from the doc being labelled — never
typed. "Reversal", never the b-word; no all-caps buy word; no "9:30 push" wording on a served surface.
"""
from __future__ import annotations

import inspect
import io
import math
import re
import tokenize
from datetime import datetime
from fractions import Fraction
from functools import lru_cache
from typing import Optional
from zoneinfo import ZoneInfo

from . import rules as SFR
from . import setup as SU

_ET = ZoneInfo("America/New_York")
_LABEL_FMT = "%Y-%m-%d %H:%M"
_HM = "%H:%M"
_DASH = "—"

STATE_WORDS = {                                                # keyed by setup.STATES minus no_facts / split (those are quiet)
    "not_held": "🎓 didn't hold ½",
    "waiting": "🎓 day 2 · y-high {level}",
    "first_push": "🎓 first push over {pdh} {push_t} — skip",
    "push_failed": "🎓 first push failed {fail_t} · reclaim > {level}",
    "held_over": "🎓 first push never failed by {to} — no entry",
    "no_push": "🎓 never over {pdh} by {to}",
    "triggered": "🎓 ▲ reclaim {reclaim_t} · in {entry_px}",
    "late": "🎓 reclaim {reclaim_t} — past {to}",
    "too_extended": "🎓 reclaim {reclaim_t} — up {gain}%, over {cap}%",
    "closed": "🎓 no reclaim by {to}",
}
TRIGGERED_STOPPED = " · stopped"
TRIGGERED_SOLD = " · sold by {rest}"
QUIET_WORDS = {
    "not_held": "🎓 didn't hold ½",
    "split": "🎓 split — not read",
    "split_unchecked": "🎓 split check failed — retrying",
    "no_facts": "🎓 day 1 not read yet",
    "bars_disagree": "🎓 day-1 bars disagree — not read",
    "no_bars": "🎓 no 5-min bars yet",
    "over_limit": "🎓 past the {n}-name limit — not read this pass",
    "card_fault": "🎓 card could not be built",
    "float_over": "🎓 float {f} — his under {cap} (S3)",       # Ajay 2026-12-14: "Yes make it hard filter please" — APPEND only
}
READ_STATE_WORDS = {                                           # {day} = the day the board fills in (session / day 1)
    "unread": "🎓 not read yet for {day} — the 5-minute pass has not run.",
    "fault": "🎓 could not be read this time — the next re-read tries again.",
    "off": "🎓 switched off.",
    "no_list": "🎓 yesterday's runner list is not built — the nightly job has not run.",
    "empty": "No runner on {day}.",
}


# ── formatters ────────────────────────────────────────────────────────────────────────────────────────────────────
def _fin(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _px(x) -> str:
    v = _fin(x)
    if v is None:
        return _DASH
    from chart_maps.gajjala.tab import _px as tab_px
    return tab_px(v)


def _num(x) -> str:
    """A constant or a measured % printed plainly: 40.0 → "40", 0.5 → "0.5", 56.886… → "56.9"."""
    v = _fin(x)
    if v is None:
        return _DASH
    if v == int(v):
        return str(int(v))
    return f"{v:.1f}"


def _hhmm(v) -> str:
    """A bucket label ("YYYY-MM-DD HH:MM", ET) or an ISO instant → ET "HH:MM"; anything else → "—"."""
    if not isinstance(v, str) or not v:
        return _DASH
    try:
        return datetime.strptime(v, _LABEL_FMT).strftime(_HM)
    except ValueError:
        pass
    try:
        t = datetime.fromisoformat(v)
    except ValueError:
        return _DASH
    if t.tzinfo is None:
        return t.strftime(_HM)
    return t.astimezone(_ET).strftime(_HM)


def _compact(x) -> str:
    """A share count the house way (`gajjala.tab._compact`, imported lazily — one formatter per concept: one decimal and
    a K / M / B suffix); None / unreadable → "—"."""
    v = _fin(x)
    if v is None:
        return _DASH
    from chart_maps.gajjala.tab import _compact as tab_compact
    return tab_compact(v) or _DASH


def _money(x) -> str:
    """A dollar floor in plain words: under a dollar → cents ("50¢"), else "$" + the house price."""
    v = _fin(x)
    if v is None:
        return _DASH
    if v < 1:
        return f"{_num(v * 100)}¢"
    return f"${_px(v)}"


# ── labels ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _fields(rd: dict) -> dict:
    return {"level": _px(rd.get("level")),
            "pdh": _px(rd.get("pdh") if rd.get("pdh") is not None else rd.get("level")),
            "push_t": _hhmm(rd.get("push_t")), "fail_t": _hhmm(rd.get("fail_t")),
            "reclaim_t": _hhmm(rd.get("reclaim_t")), "entry_px": _px(rd.get("entry_px")),
            "gain": _num(rd.get("gain_pct")), "cap": _num(SFR.SF_MAX_DAY_GAIN_PCT),
            "to": SFR.SF_WINDOW_TO_ET, "rest": SFR.SF_REST_EXIT_ET}


def _pdh_of(doc: dict) -> Optional[float]:
    facts = doc.get("facts")
    if isinstance(facts, dict):
        return _fin(facts.get("pdh"))
    return None


def _walk_tail(doc: dict) -> str:
    walks = doc.get("walks")
    w = walks.get(SFR.SF_EXIT_RULE) if isinstance(walks, dict) else None
    if not isinstance(w, dict) or w.get("final") is not True:
        return ""
    legs = w.get("legs") if isinstance(w.get("legs"), list) else []
    if any(isinstance(x, dict) and x.get("why") == "stop" for x in legs):
        return TRIGGERED_STOPPED
    return TRIGGERED_SOLD.format(rest=SFR.SF_REST_EXIT_ET)


def quiet_words(why: str, doc=None, *, n=None) -> str:
    """QUIET_WORDS[why] with its fields filled: n = the name limit (default SFR.SF_MAX_NAMES, read at call time), f = the
    doc's stored float, cap = SFR.SF_FLOAT_MAX — both through the house share formatter (a missing float → "—")."""
    d = doc if isinstance(doc, dict) else {}
    return QUIET_WORDS[why].format(n=SFR.SF_MAX_NAMES if n is None else n, f=_compact(d.get("float")),
                                   cap=_compact(SFR.SF_FLOAT_MAX))


def state_label(doc: dict) -> str:
    """The 🎓 words for one day doc: its read state's label (from doc["read"]), else its quiet reason (doc["why"]);
    never raises on a partial doc (→ QUIET_WORDS["no_facts"])."""
    try:
        if not isinstance(doc, dict):
            return QUIET_WORDS["no_facts"]
        rd = doc.get("read")
        st = rd.get("state") if isinstance(rd, dict) else None
        if st in STATE_WORDS:
            f = _fields(dict(rd, pdh=_pdh_of(doc)))
            text = STATE_WORDS[st].format(**f)
            return text + _walk_tail(doc) if st == SU.TRIGGERED else text
        why = doc.get("why")
        if why in QUIET_WORDS:
            return quiet_words(why, doc)
        return QUIET_WORDS["no_facts"]
    except Exception:                                           # noqa: BLE001 — a label never breaks a page
        return QUIET_WORDS["no_facts"]


def tag_words(doc: dict) -> dict:
    """THE tag payload on a GG A+ row: {"sf_text", "sf_title"}."""
    return {"sf_text": SFR.SF_TAG_TEXT, "sf_title": state_label(doc)}


# ── the ⓘ fold ────────────────────────────────────────────────────────────────────────────────────────────────────
def honesty_text() -> str:
    return (f"Shadow — nothing rings your phone. Every US stock that ran +{_num(SFR.SF_RAN_MIN_PCT)}% in REGULAR hours "
            f"yesterday on our own nightly list ({_money(SFR.SF_LIST_MIN_PRICE)} floor). A run made only after hours "
            f"or only premarket is not seen. The float is the figure on file — not realtime. "
            f"His win rate is his own log. UNMEASURED.")


def rule_text() -> str:
    """His setup in plain words, every number from a constant, each with its source."""
    sells = ", ".join(f"{_frac(fr)} at +{_num(p)}%" for p, fr in SFR.SF_PARTIALS)
    return (f"Day 1: ran +{_num(SFR.SF_RAN_MIN_PCT)}% over the prior close in regular hours (the 📅 rule, Ajay 11-22) "
            f"and held {_frac(SFR.SF_HOLD_FRACTION)} its candle — the close at or over the open→high middle "
            f"(his T 0:30, his pick 12-13 Q2). "
            f"Float under {_compact(SFR.SF_FLOAT_MAX)} only — a filter (his S3 3:40; Ajay 12-14: hard filter): a bigger "
            f"float is listed under the cards, never a card; a float not on file is not checked and keeps its card. "
            f"Day 2: the first push over yesterday's high has to fail — a red 5-min close back at or under it "
            f"(his T 6:00, his pick Q4). Then a 5-min body close over yesterday's high is the reclaim (Ajay 12-01); "
            f"in at the next minute's open, {SFR.SF_WINDOW_FROM_ET.strftime(_HM)}–{SFR.SF_WINDOW_TO_ET} only, "
            f"never up over +{_num(SFR.SF_MAX_DAY_GAIN_PCT)}% on the day (his T 9:45). "
            f"His exit: sell {sells}, the rest out by {SFR.SF_REST_EXIT_ET} (his S3, T 9:00); "
            f"stop {_num(SFR.SF_STOP_PCT)}% under the entry (the top of his S9 range). "
            f"His research race: +{_num(SFR.SF_WIN_UP_PCT)}% before −{_num(SFR.SF_WIN_DOWN_PCT)}% (T 2:30), shown only.")


_GLYPH = {"1/2": "½", "1/3": "⅓"}                             # str(Fraction) → its glyph (words, not numbers)


def _frac(fr) -> str:
    """½ / ⅓ as glyphs, else "N%" of the position."""
    key = str(Fraction(fr))
    if key in _GLYPH:
        return _GLYPH[key]
    return f"{_num(float(fr) * 100)}%"


_LEAD = re.compile(r'^(?P<src>SF (?:T \[\d+:\d\d\]|D|S\d+ \S+ (?:\[\d+:\d\d\]|\(no stamp\)))) "(?P<phrase>[^"]+)"')


@lru_cache(maxsize=1)
def _stated_sources() -> tuple:
    """((KEY, source, phrase), …) for SFR.STATED_KEYS — read from rules.py's own comments (the ONE citation)."""
    src = inspect.getsource(SFR)
    comments: dict = {}
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            comments.setdefault(tok.start[0], tok.string.lstrip("#").strip())
    out = []
    lines = src.splitlines()
    for key in SFR.STATED_KEYS:
        row = next((i for i, ln in enumerate(lines, 1) if ln.startswith(f"{key} = ")), None)
        m = _LEAD.match(comments.get(row, "")) if row else None
        if m:
            out.append((key, m.group("src"), m.group("phrase")))
    return tuple(out)


def sources_text() -> str:
    """Every stated number with his words and where he said them (video UuibHWRfdOw = T / D; his other videos = S#)."""
    head = "His words, video UuibHWRfdOw (T = captions m:ss, D = his description) and his other videos (S# by id):"
    rows = [f"{src} “{phrase}”" for _key, src, phrase in _stated_sources()]
    return "\n".join([head] + rows)
