"""🔊 Loud Mac alerts — the delivery hint on the two GG5 pushes + the owner's "loud events" feed (2026-11-30).

Ajay 2026-11-30, verbatim: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like
Vesi for example.. I need special attention on such stocks... But the timing is very short for such stocks" ·
"I might be missing them focused on my list already". His picks: Bull flag, Kiss & fly, Intraday VCP
(GC.ATTENTION_SETUPS); the 🧠 heads-up (gajjala_potential) and the 🎯 A+ break (gajjala_setup); BOTH a sticky Chrome
card and a dialog that stays on screen + says the ticker on the host Mac (SPEC loudmac REV 2 §3.1).

  (a) `sticky(payload, …)` — the payload the GG5 sender is HANDED (alerts.run_pass / potential.run_pass, the send
      argument only) gains `requireInteraction: True` for his three setups; frontend/public/sw.js honours it only for
      the two kinds (STICKY_FLAG_KINDS). `compose`, every claim / settle / shadow `would_push` and every Mongo write
      stay byte-identical.
  (b) `feed(now)` — the claim records that SETTLED "pushed" in the last FEED_WINDOW_SEC for the three setups (GG5
      tracker `push.state == "pushed"`; GG5 `gajjala_alerts` claims in state "pushed" of kind gajjala_setup). Shadow,
      no_target, failed and claimed (in flight) are never served. Each event's title = the title that was PUSHED
      (push_history), else rebuilt. Served at GET FEED_PATH (loud_api.py, owner only) and polled by the host script
      ops/loud_alerts.py.

Delivery / display only — no gate, trigger, threshold, state rule, push eligibility or push mode reads anything here.
No edge claimed — UNMEASURED.

🕯 BODY-CLOSE WORDS (2026-12-01, Ajay: "For triggers Ineed the candle body to go over not the wick"): the A+ claim's
`break_on` / `break_close` ride the claim projection (FEED_CLAIM_FIELDS). An A+ event's text and spoken line follow
THAT claim's own stamp (break_rule.stamped): a stamped claim with its `break_close` → break_rule WORDS "loud_text" /
"loud_say" ("closed C above the trigger T …"); every other claim → APLUS_TEXT / SAY_TEXT, byte for byte. The 🧠 event
has no break and keeps its words. Nothing here moves which claim is served.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from . import break_rule as BR
from . import constants as GC
from . import variant as V

log = logging.getLogger("chart_maps.gajjala.loud")
ET = ZoneInfo("America/New_York")
UTC = timezone.utc

STICKY_ON = True                       # MINE — kill switch of (a): False → every sent payload byte-identical to 11-29
FEED_ON = True                         # MINE — kill switch of (b): False → {"state": "off", "events": []}
LOUD_KINDS = (GC.POTENTIAL_PUSH_KIND, GC.PUSH_KIND)      # 🧠 heads-up, 🎯 A+ — his two picks
MOMENTS = ("potential", "aplus")       # index-aligned with LOUD_KINDS
FEED_PATH = "/chart-maps/gajjala/loud" # GET, owner only (== ops/loud_alerts.FEED_PATH — a test pins)
FEED_WINDOW_SEC = 600                  # HIS CALL #7
POLL_SEC_IN_WINDOW = 1                 # served poll_sec while run.in_window(now)
POLL_SEC_OUT = 30
SAY_SETUP = {"bull_flag": "bull flag", "kiss_fly": "kiss and fly", "intraday_vcp": "intraday V C P"}   # HIS CALL #1
SAY_TEXT = {"potential": "{spelled}, {words} potential, trigger {trigger}",
            "aplus": "{spelled}, A plus, {words}, broke {trigger}"}                                     # HIS CALL #1
POT_TITLE = "🧠 {sym} · {emoji} {label} — {kind_word}"   # FALLBACK only — no pushed title found
POT_TEXT = "trigger {trigger} · stop {stop} · rang {at_et} ET · UNMEASURED"
APLUS_TEXT = "broke {trigger} on the {frame} bar closing {at_et} ET · stop {stop} · UNMEASURED"
TITLE_MATCH_LEAD_SEC = 60              # MINE — a history row's ts may sit this far before the event `at` (int-second ts, wall vs pass clock)
TITLE_ROWS_MAX = 50                    # MINE — list_recent limit, one call per feed, only when ≥1 event
TITLE_SRC = ("pushed", "rebuilt")
FEED_TRACKER_FIELDS = {"symbol": 1, "setup": 1, "date": 1, "push.state": 1, "push.at": 1, "push.at_et": 1,
                       "push.trigger": 1, "push.stop": 1, "push.kind_at_push": 1, "url": 1}
FEED_CLAIM_FIELDS = {"symbol": 1, "setup": 1, "date": 1, "state": 1, "kind": 1, "trigger": 1, "stop": 1,
                     "entry_bar_t": 1, "frame": 1, "claimed_at": 1,
                     BR.STAMP_KEY: 1, BR.CLOSE_KEY: 1}    # 🕯 2026-12-01 — the claim's own body-close stamp (words only)
FEED_STATES = ("ok", "off", "unreadable")
EVENT_KEYS = ("key", "moment", "kind", "symbol", "setup", "emoji", "label", "trigger", "stop", "at", "at_et", "title",
              "title_src", "text", "say", "voice", "url")
PUSHED = "pushed"
_HHMM = re.compile(r"\d\d:\d\d")


# ── (a) the send-time flag ────────────────────────────────────────────────────────────────────────────────────────
def is_loud(kind, setup, variant=None) -> bool:
    """GG5 × his two kinds × his three setups — nothing else."""
    return V.is_gg5(variant) and kind in LOUD_KINDS and setup in GC.ATTENTION_SETUPS


def sticky(payload: dict, *, kind, setup, variant=None) -> dict:
    """The payload the sender is HANDED: `dict(payload, requireInteraction=True)` (key last, the caller's dict never
    mutated) only when STICKY_ON and is_loud(...); otherwise the SAME object. NEVER raises: it is evaluated inside the
    send try of alerts.py / potential.py, so an error here would settle the push 'failed' and never send it — any
    exception hands back the caller's payload untouched (the push goes out plain, as on 11-29)."""
    try:
        if STICKY_ON and isinstance(payload, dict) and is_loud(kind, setup, variant):
            return dict(payload, requireInteraction=True)
    except Exception:
        log.warning("gajjala loud: sticky skipped for %s/%s", kind, setup, exc_info=True)
    return payload


# ── words ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def spell(sym) -> str:
    """"VESI" → "V E S I"; "." → "dot"; every other character dropped."""
    out = []
    for ch in str(sym or ""):
        if ch == ".":
            out.append("dot")
        elif ch.isascii() and ch.isalpha():
            out.append(ch.upper())
    return " ".join(out)


def _num(x) -> Optional[float]:
    from .ledger import _num as ledger_num                      # every number through ledger._num
    return ledger_num(x)


def _px(x) -> str:
    from .tab import _px as tab_px                              # the ONE price formatter
    return tab_px(x)


def say_text(moment, sym, setup, trigger, *, body=False) -> str:
    """The spoken line; "" for an unknown moment / setup or a non-finite trigger. Never raises. `body` (2026-12-01): an
    A+ claim stamped body-close says break_rule WORDS "loud_say" ("… closed above T"); False → SAY_TEXT, byte for byte."""
    try:
        t = SAY_TEXT.get(moment) if isinstance(moment, str) else None
        if body and moment == MOMENTS[1] and t is not None:
            t = BR.WORDS["loud_say"]
        words = SAY_SETUP.get(setup) if isinstance(setup, str) else None
        trig = _num(trigger)
        spelled = spell(sym)
        if t is None or words is None or trig is None or not spelled:
            return ""
        return t.format(spelled=spelled, words=words, trigger=_px(trig))
    except Exception:                                           # noqa: BLE001
        return ""


def voice_window() -> tuple:
    """(DTD.ET_RTH_OPEN, DTD.ET_AFTERHOURS_CLOSE) — the house window constants, never a typed clock (HIS CALL #2)."""
    from daytrading import data as DTD
    return (DTD.ET_RTH_OPEN, DTD.ET_AFTERHOURS_CLOSE)


def voice_on(at_et) -> bool:
    """A "HH:MM" ET clock inside voice_window() (both ends inclusive); malformed → False."""
    if not isinstance(at_et, str) or not _HHMM.fullmatch(at_et):
        return False
    try:
        t = datetime.strptime(at_et, "%H:%M").time()
    except ValueError:
        return False
    lo, hi = voice_window()
    return lo <= t <= hi


# ── clocks ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _parse(stamp) -> Optional[datetime]:
    """An ISO string or datetime → an aware datetime (a naive stamp is UTC, the store's rule); None when unparseable."""
    if isinstance(stamp, datetime):
        d = stamp
    elif isinstance(stamp, str) and stamp:
        try:
            d = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d


def _aware(now) -> datetime:
    if now is None:
        return datetime.now(ET)
    return now.replace(tzinfo=UTC) if now.tzinfo is None else now


def _meta(setup) -> tuple:
    from .alerts import SETUP_META
    return SETUP_META.get(setup, ("🚩", str(setup)))


# ── reads ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def read_potentials(store, iso: str) -> Optional[list]:
    """The session's GG5 🧠 tracker docs (the ONE projected tracker reader); None on a fault."""
    from chart_maps.gajjala_watch import auto
    try:
        return auto._tracker_docs(store, iso, fields=FEED_TRACKER_FIELDS)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala loud: tracker read failed: %s", type(exc).__name__)
        return None


def read_aplus(store, now, window_sec) -> Optional[list]:
    """The GG5 A+ claims stamped since a COARSE string bound (now − window − 60 s, ET ISO); the exact cut is on parsed
    datetimes (aplus_events). None on no handle or a raise."""
    try:
        coll = store.alerts_coll() if store is not None else None
        if coll is None:
            return None
        bound = (_aware(now).astimezone(ET) - timedelta(seconds=int(window_sec) + 60)).isoformat()
        return list(coll.find({"claimed_at": {"$gte": bound}}, FEED_CLAIM_FIELDS))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala loud: claim read failed: %s", type(exc).__name__)
        return None


def read_titles(since_ts: int) -> list:
    """What the pushes actually said (push_history, his own rows + broadcasts, his two kinds, ts ≥ since_ts). A raise →
    [] (display only: [] = fall back to the rebuilt title)."""
    try:
        from push import history
        from .alerts import _owner
        rows = history.list_recent(user_email=_owner(), kinds=list(LOUD_KINDS), since_ts=int(since_ts),
                                   limit=TITLE_ROWS_MAX)
        return rows if isinstance(rows, list) else []
    except Exception as exc:                                    # noqa: BLE001
        log.warning("gajjala loud: push history read failed: %s", type(exc).__name__)
        return []


# ── events (pure) ─────────────────────────────────────────────────────────────────────────────────────────────────
def pushed_title(ev: dict, rows) -> Optional[str]:
    """The EARLIEST history row of the event's kind and ticker whose title carries the setup's "{emoji} {label}" and
    whose ts sits in [at − TITLE_MATCH_LEAD_SEC, at + FEED_WINDOW_SEC] → its title verbatim; else None."""
    at = _parse(ev.get("at")) if isinstance(ev, dict) else None
    if at is None or not isinstance(rows, list):
        return None
    at_epoch = at.timestamp()
    words = f"{ev.get('emoji')} {ev.get('label')}"
    best = None
    for r in rows:
        if not isinstance(r, dict):
            continue
        title, ts = r.get("title"), r.get("ts")
        if r.get("kind") != ev.get("kind") or r.get("ticker") != ev.get("symbol"):
            continue
        if not isinstance(title, str) or words not in title:
            continue
        if isinstance(ts, bool) or not isinstance(ts, (int, float)):
            continue
        if not (at_epoch - TITLE_MATCH_LEAD_SEC <= ts <= at_epoch + FEED_WINDOW_SEC):
            continue
        if best is None or ts < best[0]:
            best = (ts, title)
    return best[1] if best else None


def _event(*, key, moment, sym, setup, trigger, stop, at: datetime, at_et, title, text, url, body=False) -> dict:
    emoji, label = _meta(setup)
    kind = LOUD_KINDS[MOMENTS.index(moment)]
    return {"key": key, "moment": moment, "kind": kind, "symbol": sym, "setup": setup, "emoji": emoji, "label": label,
            "trigger": trigger, "stop": stop, "at": at.astimezone(UTC).isoformat(), "at_et": at_et, "title": title,
            "title_src": TITLE_SRC[1], "text": text, "say": say_text(moment, sym, setup, trigger, body=body),
            "voice": voice_on(at_et), "url": url}


def potential_events(docs, now, window_sec) -> list:
    """The 🧠 pushes of his three setups that RANG (the alerts.potential_rang_at rule: push.state "pushed" and a
    "HH:MM" push.at_et) within window_sec of `now`. A graveyard doc still counts — the push happened."""
    from .potential import KIND_LABEL, deep_link
    now = _aware(now)
    out = []
    for d in docs or []:
        if not isinstance(d, dict):
            continue
        setup = d.get("setup")
        push = d.get("push")
        if setup not in GC.ATTENTION_SETUPS or not isinstance(push, dict) or push.get("state") != PUSHED:
            continue
        at_et = push.get("at_et")
        if not (isinstance(at_et, str) and _HHMM.fullmatch(at_et)):
            continue
        at = _parse(push.get("at"))
        if at is None or (now - at).total_seconds() > window_sec:
            continue
        sym = str(d.get("symbol") or "").upper()
        if not sym or not isinstance(d.get("_id"), str):
            continue
        trig, stop = _num(push.get("trigger")), _num(push.get("stop"))
        emoji, label = _meta(setup)
        k = push.get("kind_at_push")
        kind_word = KIND_LABEL.get(k, k) if isinstance(k, str) else ""
        title = POT_TITLE.format(sym=sym, emoji=emoji, label=label, kind_word=kind_word or "").rstrip(" —")
        url = d.get("url") if isinstance(d.get("url"), str) and d.get("url") else deep_link(sym, setup)
        out.append(_event(key="pot|" + d["_id"], moment=MOMENTS[0], sym=sym, setup=setup, trigger=trig, stop=stop,
                          at=at, at_et=at_et, title=title,
                          text=POT_TEXT.format(trigger=_px(trig), stop=_px(stop), at_et=at_et), url=url))
    return out


def aplus_events(claims, iso, now, window_sec) -> list:
    """The GG5 A+ claims that SETTLED "pushed" (kind gajjala_setup, the session `iso`, his three setups) within
    window_sec of `now`. Never a shadow (SHADOW:), refusal (#state), 💧 (GGD) or 🔀 (GGX) record — none is "pushed"
    of kind gajjala_setup."""
    from . import alerts as AL
    from chart_maps.gajjala_watch import constants as WC
    now = _aware(now)
    out = []
    for c in claims or []:
        if not isinstance(c, dict) or not isinstance(c.get("_id"), str):
            continue
        setup = c.get("setup")
        if (c.get("state") != PUSHED or c.get("kind") != GC.PUSH_KIND or str(c.get("date")) != str(iso)
                or setup not in GC.ATTENTION_SETUPS):
            continue
        at = _parse(c.get("claimed_at"))
        if at is None or (now - at).total_seconds() > window_sec:
            continue
        sym = str(c.get("symbol") or "").upper()
        if not sym:
            continue
        close = AL.bar_close_et(c.get("entry_bar_t"))
        at_et = (close or at.astimezone(ET)).strftime("%H:%M")
        trig, stop = _num(c.get("trigger")), _num(c.get("stop"))
        emoji, label = _meta(setup)
        frame = c.get("frame") if isinstance(c.get("frame"), str) and c.get("frame") else "5m"
        bclose = _num(c.get(BR.CLOSE_KEY))
        body = BR.stamped(c) and bclose is not None             # 🕯 2026-12-01 — THIS claim's own stamp, never the live mode
        text = (BR.word("loud_text", close=_px(bclose), trigger=_px(trig), frame=frame, at_et=at_et, stop=_px(stop))
                if body else APLUS_TEXT.format(trigger=_px(trig), frame=frame, at_et=at_et, stop=_px(stop)))
        out.append(_event(key="aplus|" + c["_id"], moment=MOMENTS[1], sym=sym, setup=setup, trigger=trig, stop=stop,
                          at=at, at_et=at_et,
                          title=AL.TITLE_TEXT.format(lead=AL.APLUS_TITLE_LEAD, sym=sym, emoji=emoji, label=label),
                          text=text, url=AL.ENTRY_URL.format(tab=WC.TAB, sym=sym), body=body))
    return out


# ── (b) the feed ──────────────────────────────────────────────────────────────────────────────────────────────────
def _poll_sec(now) -> int:
    try:
        from . import run
        return POLL_SEC_IN_WINDOW if run.in_window(now) else POLL_SEC_OUT
    except Exception:                                           # noqa: BLE001
        return POLL_SEC_OUT


def feed(now=None, *, store=None, titles=None) -> dict:
    """The loud events of the session (state "ok"), "off" (FEED_ON False) or "unreadable" (a Mongo read faulted —
    unknown is never "nothing"). A push_history fault is NOT unreadable: the titles fall back to the rebuilt ones.
    push_history is read ONCE, and only when there is at least one event."""
    now = _aware(now)
    if not FEED_ON:
        return {"state": "off", "events": [], "poll_sec": POLL_SEC_OUT}
    poll = _poll_sec(now)
    from . import tab
    iso = tab.session_for(now)[0].isoformat()
    if store is None:
        from . import store as ST
        store = ST.default()
    docs = read_potentials(store, iso)
    claims = read_aplus(store, now, FEED_WINDOW_SEC)
    if docs is None or claims is None:
        return {"state": "unreadable", "events": [], "poll_sec": poll}
    events = sorted(potential_events(docs, now, FEED_WINDOW_SEC) + aplus_events(claims, iso, now, FEED_WINDOW_SEC),
                    key=lambda e: (e["at"], e["key"]))
    if events:
        first = min(_parse(e["at"]).timestamp() for e in events)
        rows = titles if titles is not None else read_titles(int(first) - TITLE_MATCH_LEAD_SEC)
        for ev in events:
            t = pushed_title(ev, rows)
            if t:
                ev["title"], ev["title_src"] = t, TITLE_SRC[0]
    return {"state": "ok", "session": iso, "server_ts": _num(now.timestamp()), "poll_sec": poll,
            "window_sec": FEED_WINDOW_SEC, "events": events}
