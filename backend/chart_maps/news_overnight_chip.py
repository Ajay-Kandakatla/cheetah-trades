"""📰 Overnight-news chip on the scan — the per-symbol block (spec news_track/build/spec.md §3.1, rev 2, WP be-chip).

Ajay 2026-12-20, verbatim: "During our scan for all stocks use this new results to have a bullish or bearish sentiment
and also maintaing a track record... of if the reaction is actual winrate"

GG tag 🟡 display only (GG U8 = no news gate). The chip is the 🌙 Overnight news view's OWN per-ticker read for the
session the view serves by default: ONE labels `find` (the view's filter, byte for byte) + `C.aggregate` (the view's
score — no second aggregation). Unmeasured on this app's data — a label, not a forecast. Nothing here gates a scan,
sorts a board, pushes a phone, sizes a position or enters a lane.

Two deliveries of the same block:
  * `with_chips(out)` — the `GET /chart-maps` route, for the view's reader only, on a COPY of the board: a NEW
    top-level dict, a NEW dict for every matched tile, the SAME object for every other tile. It never writes a key
    into what `board()` returned (board.py: "The memo is shared across requests") [fixed: C5].
  * `chip_map()` — the body of the owner-gated `GET /chart-maps/news/overnight/chips` (SEPA cards look their
    symbol up in it).

Module top: stdlib + the pure core. Everything else is imported lazily. Reads only; never writes.
"""
from __future__ import annotations

import importlib
import logging
import math
import threading
from datetime import datetime, timezone
from typing import Optional

from . import news_overnight_core as C

log = logging.getLogger("chart_maps.news_overnight_chip")

CHIP_GLYPH = "\U0001F4F0"                                   # 📰
SIDE_BULL, SIDE_BEAR, SIDE_NONE = "bullish", "bearish", "no_read"
SIDES_SHOWN = (SIDE_BULL, SIDE_BEAR, SIDE_NONE)              # HIS CALL 5: drop SIDE_NONE to hide the no-read chip
SIDE_WORD = {SIDE_BULL: "bullish", SIDE_BEAR: "bearish", SIDE_NONE: "no read"}
SIDE_DOT = {SIDE_BULL: "\U0001F7E2 ", SIDE_BEAR: "\U0001F534 ", SIDE_NONE: ""}   # the view's own 🟢 / 🔴
BADGE_UNMEASURED = "UNMEASURED"                             # the ONE place the word is typed
UNMEASURED_LINE = BADGE_UNMEASURED + " on this app's data \u2014 a label, not a forecast."
TAIL_LINE = "Display only \u2014 gates nothing. Tap for the headlines."
HREF_FMT = "/chart-maps?tab=news&view=overnight&session=%s"
CHIPS_PATH = "/chart-maps/news/overnight/chips"

_UNSET = object()
_TRACK_MOD = "news_overnight_track"
_BADGE_LOCK = threading.Lock()
_BADGE_MEMO = {"at": None, "val": None}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _reset() -> None:
    """Tests: clears the badge memo."""
    with _BADGE_LOCK:
        _BADGE_MEMO["at"] = None
        _BADGE_MEMO["val"] = None


def href_for(session_iso: str) -> str:
    return HREF_FMT % session_iso


def _unmeasured() -> dict:
    return {"badge": BADGE_UNMEASURED, "measured": False, "line": None}


def _read_badge(verdicts) -> dict:
    """The SAME rule as news_overnight._served: the newest verdict doc at C.NO_PROMPT_VERSION by written_at_iso →
    C.verdict_view → badge / measured / line. Any failure → the unmeasured badge."""
    try:
        from . import news_overnight as NO
        vdoc = NO._newest(verdicts, {"prompt_version": C.NO_PROMPT_VERSION}, "written_at_iso")
        v = C.verdict_view(vdoc) if vdoc else None
    except Exception:                                           # noqa: BLE001
        v = None
    if not v:
        return _unmeasured()
    return {"badge": v.get("badge") or BADGE_UNMEASURED,
            "measured": v.get("verdict") != "too_small",
            "line": v.get("line") if isinstance(v.get("line"), str) and v.get("line").strip() else None}


def served_badge(verdicts=None, *, now=None) -> dict:
    """{"badge", "measured", "line"}. `verdicts` injected → read on every call. None → C.coll(C.VERDICTS) through a
    module memo valid for C.NO_REFRESH_SEC (steady state: zero verdict reads per board). Never raises."""
    try:
        if verdicts is not None:
            return _read_badge(verdicts)
        now = _utcnow() if now is None else now
        t = now.timestamp()
        with _BADGE_LOCK:
            at, val = _BADGE_MEMO["at"], _BADGE_MEMO["val"]
            if at is not None and val is not None and 0 <= t - at < C.NO_REFRESH_SEC:
                return dict(val)
        coll = C.coll(C.VERDICTS)
        if coll is None:                                        # store down: unmeasured, not memoised
            return _unmeasured()
        val = _read_badge(coll)
        with _BADGE_LOCK:
            _BADGE_MEMO["at"], _BADGE_MEMO["val"] = t, dict(val)
        return val
    except Exception:                                           # noqa: BLE001
        return _unmeasured()


def _fmt_score(x) -> str:
    """"+1.00" / "\u22120.50" / "0.00" (U+2212, as the view's noFmtScore); non-finite → ""."""
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        return ""
    v = round(float(x), 2)
    if v > 0:
        return "+%.2f" % v
    if v < 0:
        return "\u2212%.2f" % -v
    return "0.00"


def feed_counts(row) -> dict:
    """Headlines per feed, C.NO_FEEDS order, from each headline's `feed` (missing / unknown = the news feed)."""
    out = {f: 0 for f in C.NO_FEEDS}
    for h in (row.get("headlines") or []) if isinstance(row, dict) else ():
        if isinstance(h, dict):
            out[C.feed_of(h)] += 1
    return out


def from_line(feeds: dict) -> str:
    """'From: news feed 1 · StockTwits-linked 2' — only the feeds with n > 0, original feed first."""
    return "From: " + " \u00b7 ".join("%s %d" % (C.NO_FEED_LABEL[f], int(feeds.get(f) or 0))
                                      for f in C.NO_FEEDS if int(feeds.get(f) or 0) > 0)


def chip_block(row: dict, side: str, *, session_iso: str, window: Optional[str], badge: dict,
               track_line: Optional[str]) -> Optional[dict]:
    """One ticker's chip, or None (n not an int ≥ 1, a blank symbol, an unknown side)."""
    if not isinstance(row, dict) or side not in SIDE_WORD:
        return None
    n = row.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        return None
    sym = row.get("symbol")
    if not isinstance(sym, str) or not sym.strip():
        return None
    words = [h.get("label") for h in (row.get("headlines") or []) if isinstance(h, dict)]
    yes, no, unk = words.count("YES"), words.count("NO"), words.count("UNKNOWN")
    raw = row.get("score")
    finite = not isinstance(raw, bool) and isinstance(raw, (int, float)) and math.isfinite(float(raw))
    score = round(float(raw), 2) if finite else None
    b = badge if isinstance(badge, dict) else _unmeasured()
    word = b.get("badge") if isinstance(b.get("badge"), str) and b.get("badge") else BADGE_UNMEASURED
    l1 = "Overnight news \u00b7 session %s" % session_iso
    if isinstance(window, str) and window.strip():
        l1 += " \u00b7 " + window
    fs = _fmt_score(raw)
    l2 = "%d headline%s: %d good, %d bad, %d unknown \u2192 %s" % (n, "" if n == 1 else "s", yes, no, unk,
                                                                SIDE_WORD[side])
    if fs:
        l2 += " (score %s)" % fs
    feeds = feed_counts(row)
    line = b.get("line")
    l3 = line if isinstance(line, str) and line.strip() else UNMEASURED_LINE
    lines = [l1, l2] + ([from_line(feeds)] if any(feeds.values()) else []) + [l3]
    if isinstance(track_line, str) and track_line.strip():
        lines.append(track_line)
    lines.append(TAIL_LINE)
    return {"side": side, "n": n, "score": score, "yes": yes, "no": no, "unknown": unk,
            "session": session_iso, "badge": word, "measured": bool(b.get("measured")), "feeds": feeds,
            "text": "%s %s%s \u00b7 n %d \u00b7 %s" % (CHIP_GLYPH, SIDE_DOT[side], SIDE_WORD[side], n, word),
            "title": "\n".join(lines),
            "href": href_for(session_iso)}


def _track_line(track_line, now, feed=None):
    """One feed's track-record line (`feed` None = the news feed): `_UNSET` → news_overnight_track.cached_line(now,
    feed=…) through a lazy import (missing / raising → None); a dict → its entry for the feed, then as below; a
    callable → its result (raising → None); a str / None → as given. A non-dict injected value is the news feed's
    line only. Never invents a sentence."""
    feed = C.NO_FEED_MASSIVE if feed is None else feed
    try:
        if track_line is _UNSET:
            mod = importlib.import_module("%s.%s" % (__package__ or "chart_maps", _TRACK_MOD))
            val = mod.cached_line(now, feed=feed)
        else:
            val = track_line.get(feed) if isinstance(track_line, dict) else (
                track_line if feed == C.NO_FEED_MASSIVE else None)
            if callable(val):
                val = val()
    except Exception:                                           # noqa: BLE001
        return None
    return val if isinstance(val, str) and val.strip() else None


class _Lines:
    """The track lines, read once per feed and only when a row needs that feed (the news feed's always: it is the
    payload's own `track_line`)."""

    def __init__(self, track_line, now):
        self._src, self._now, self._got = track_line, now, {}

    def get(self, feed) -> Optional[str]:
        if feed not in self._got:
            self._got[feed] = _track_line(self._src, self._now, feed)
        return self._got[feed]

    def for_row(self, feeds: dict) -> Optional[str]:
        """The lines of the row's OWN feeds, original feed first, joined with a newline; none → None."""
        got = [self.get(f) for f in C.NO_FEEDS if int(feeds.get(f) or 0) > 0]
        got = [x for x in got if x]
        return "\n".join(got) if got else None


def _down(s_iso: Optional[str]) -> dict:
    try:
        from . import news_overnight as NO
        reason = NO.STATE_STORE_DOWN
    except Exception:                                           # noqa: BLE001
        reason = None
    return {"ok": False, "reason": reason, "session": s_iso, "window": None, "badge": BADGE_UNMEASURED,
            "measured": False, "href": href_for(s_iso) if s_iso else None, "track_line": None, "refresh_sec": C.NO_REFRESH_SEC,
            "counts": {SIDE_BULL: 0, SIDE_BEAR: 0, SIDE_NONE: 0}, "by_symbol": {}}


def chip_map(now=None, *, labels=None, verdicts=None, track_line=_UNSET) -> dict:
    """The chips of the session the view serves by default. ONE labels find + C.aggregate. Never raises."""
    s_iso = None
    try:
        now = _utcnow() if now is None else now
        s = C.current_session(now)
        s_iso = s.isoformat()
        labels = C.coll(C.LABELS) if labels is None else labels
        if labels is None:
            return _down(s_iso)
        docs = list(labels.find({"session": s_iso, "prompt_version": C.NO_PROMPT_VERSION}))     # THE ONE READ
        agg = C.aggregate(docs)
        badge = served_badge(verdicts, now=now)
        try:
            window = C.window_label(s)
        except Exception:                                       # noqa: BLE001
            window = None
        lines = _Lines(track_line, now)
        tline = lines.get(C.NO_FEED_MASSIVE)
        from sepa import symbols as SY
        by = {}
        for side, rows in ((SIDE_BULL, agg["bullish"]), (SIDE_BEAR, agg["bearish"]), (SIDE_NONE, agg["no_read"])):
            if side not in SIDES_SHOWN:
                continue
            for row in rows:
                feeds = feed_counts(row)
                # The served verdict is the NEWS FEED's measure: a row with ANY StockTwits-linked headline (linked-only
                # or mixed) keeps the unmeasured badge (spec 2026-12-21 §3.6, HIS CALL 14).
                rb = badge if all(feeds[f] == 0 for f in C.NO_FEEDS if f != C.NO_FEED_MASSIVE) else _unmeasured()
                blk = chip_block(row, side, session_iso=s_iso, window=window, badge=rb,
                                 track_line=lines.for_row(feeds))
                if blk is None:
                    continue
                sym = row["symbol"].strip().upper()
                for key in (SY.for_massive(sym), SY.for_yahoo(sym)):
                    if key:
                        by.setdefault(key.upper(), blk)
        return {"ok": True, "reason": None, "session": s_iso, "window": window,
                "badge": badge["badge"], "measured": bool(badge["measured"]), "href": href_for(s_iso),
                "track_line": tline, "refresh_sec": C.NO_REFRESH_SEC,
                "counts": {SIDE_BULL: len(agg["bullish"]), SIDE_BEAR: len(agg["bearish"]),
                           SIDE_NONE: len(agg["no_read"])},
                "by_symbol": by}
    except Exception as exc:                                    # noqa: BLE001
        log.debug("news_overnight_chip: chip_map down: %s", exc)
        return _down(s_iso)


def with_chips(out, *, now=None, cmap=None) -> tuple:
    """(out2, n). NEVER mutates `out`, its `tiles` list or any tile [fixed: C5]: a matched tile becomes a NEW dict
    `{**tile, "news_overnight": <block copy>}`, every other tile is the SAME object; a NEW top-level dict only when a
    tile matched. No tiles → (out, 0) with no store call. Any exception → (out, 0), nothing half-applied."""
    try:
        if not isinstance(out, dict):
            return out, 0
        tiles = out.get("tiles")
        if not isinstance(tiles, list) or not tiles:
            return out, 0
        cmap = chip_map(now) if cmap is None else cmap
        by = (cmap.get("by_symbol") if isinstance(cmap, dict) else None) or {}
        if not isinstance(by, dict) or not by:
            return out, 0
        from sepa import symbols as SY
        new_tiles, n = [], 0
        for tile in tiles:
            blk = None
            if isinstance(tile, dict) and isinstance(tile.get("symbol"), str):
                key = tile["symbol"].strip().upper()
                if key:
                    blk = by.get(key) or by.get(SY.for_massive(key))
            if isinstance(blk, dict):
                new_tiles.append({**tile, "news_overnight": dict(blk)})
                n += 1
            else:
                new_tiles.append(tile)
        if not n:
            return out, 0
        return {**out, "tiles": new_tiles}, n
    except Exception as exc:                                    # noqa: BLE001
        log.debug("news_overnight_chip: with_chips skipped: %s", exc)
        return out, 0
