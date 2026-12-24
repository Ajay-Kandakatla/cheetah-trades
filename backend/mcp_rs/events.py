"""🔌 `list_signal_events` — the stored signal events, replayable after a card rolls forward (SPEC v2 mcp-ctx
2026-12-24 §2.2, WP-3).

A pure reader: `read(rdb, now, args)` → {status, data, coverage, freshness, source, notes, null_reasons, error}. It
never builds an envelope, takes the call lock or logs (§2.0 rule 1). It reads ONLY through the `ReadDb` it is handed
(`rdb[name]`, `find` / `find_one` / `distinct` — never `db.name`, never a cursor chain, never `aggregate`).

WHAT AN EVENT IS (one per stored row or path entry; the table of §2.2, tested top to bottom):
  gajjala_alerts `GG:` / `SHADOW:GG:` (no `#`)    → aplus            `gg:alert:{_id}`
  gajjala_alerts `…#{state}`                      → aplus_not_rung   `gg:alert:{_id}`
  gajjala_potentials `first_*`                    → potential        `gg:pot:{_id}:first`
  `state_path[i]`, i ≥ 1: stopped → stopped · invalid → setup_invalid · aplus with no alert row of that card at the
      same pass clock (within SAME_PASS_SEC) → aplus_again · a kind set where the entry before had none, state not aplus
      → potential_again · anything else → state_change                  `gg:pot:{_id}:{state}:{at}`
  luk_alerts `LUK:` / `SHADOW:LUK:` (no `#`) / `…#{state}` → aplus / aplus_not_rung   `luk:alert:{_id}`
  luk_short_alerts                                → aplus            `luk:short:{_id}`
  luk_ledger with `walk.exit` (current grade only) → stopped (`stop`) / exit (`ema9_close`)   `luk:exit:{_id}`
  stockfessor_days `.ring`                        → aplus            `sf:ring:{key}`
Every other id prefix (`GGD:` volume dried, `GGX:` / `GGS:` EMA crosses, `GG1:` the retired 1-minute page, the audited
copies) is never served: the prefixes are an allow list built from the variants (`V.GG5`, `LUK`), never typed.

Ids never use a list position (`track` / `mark_graveyard` rewrite the whole path from an earlier read): `{at}` is the
stored string. An entry lost in such an overlap is lost in the store too.

THE PLAN OF A STOP (§2.2 cycles, C2). A card's path runs in cycles: one starts at entry 0 or right after a `stopped` /
`invalid` entry and ends with the next one. Inside the cycle, the latest alert row of that card detected in it gives
the plan (`aplus_alert`); else, in the first cycle only, the `first_*` fields (`first_sighting`); else no plan
("a later cycle of this card; its plan is not stored").

ORDER AND CURSOR (§2.2, C12). Sort by (K, event_id), K = published_at, else detected_at. The cursor body is
{k: [K, id] the floor, s: [10-hex hashes of the events already returned above the floor]}; H = now − OVERLAP_SEC is
taken before the reads. Rows are selected by `date ≥` the ET date of the floor (plus potentials with `graveyard_on ≥`
it, plus `luk_ledger` whole), then parsed and filtered here: the stored clocks are strings with mixed offsets, so they
are never range-filtered in Mongo.
"""
from __future__ import annotations

import hashlib
import math
import re
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

TOOL = "list_signal_events"
ET = ZoneInfo("America/New_York")
UTC = timezone.utc

OVERLAP_SEC = 900                       # MINE (spec §2.2 / §7 #7) — how far behind `now` a late write is still caught
MAX_SEEN = 400                          # MINE (spec §2.2 / §7 #7) — the most event hashes one cursor remembers
SAME_PASS_SEC = 2                       # spec §2.2 — an alert row and a path entry this close are the same pass
LIMIT_DEFAULT = 20                      # spec §2.2
LIMIT_MAX = 100                         # spec §2.2
HASH_LEN = 10                           # spec §2.2 — "10-hex hash"
CURSOR_HASH_BYTES = 18                  # the reserve per remembered hash when sizing a page (base64 of '"0123456789",')
CURSOR_BASE_BYTES = 240                 # the reserve for the rest of the cursor when sizing a page

ARG_KEYS = ("since", "strategy", "types", "symbol", "limit", "cursor")
STRATEGIES = ("all", "gajjala", "luk", "luk_long", "luk_short", "stockfessor")
SOURCES = ("gajjala", "luk_long", "luk_short", "stockfessor")        # the strategy of each served event
GROUPS = {"all": SOURCES, "gajjala": ("gajjala",), "luk": ("luk_long", "luk_short"), "luk_long": ("luk_long",),
          "luk_short": ("luk_short",), "stockfessor": ("stockfessor",)}
TYPES = ("aplus", "aplus_again", "aplus_not_rung", "potential", "potential_again", "stopped", "exit", "setup_invalid",
         "state_change")
OPT_IN_TYPES = ("setup_invalid", "state_change")                     # spec §2.2 (C3, C15): asked for by name only
DEFAULT_TYPES = tuple(t for t in TYPES if t not in OPT_IN_TYPES)
STORED_TYPES = {"gajjala": ("aplus", "aplus_not_rung", "potential", "aplus_again", "potential_again", "stopped",
                            "setup_invalid", "state_change"),
                "luk_long": ("aplus", "aplus_not_rung", "stopped", "exit"),
                "luk_short": ("aplus", "stopped", "exit"),
                "stockfessor": ("aplus",)}

# the served words (plain; "reversal", never the b-word)
NO_DATA_NOTE = "nothing stored — this is not a no-signal"
PASS_CLOCK_ONLY = "only the pass clock is stored"
NOT_RUNG = "found but not rung; never published"
NO_PASS_CLOCK = "this alert row stores no pass clock; it is ordered by its publication clock"
LUK_EXIT_NOTE = "Luk exits are published when graded, not live"
ONLY_FIRST_PLAN = "only the first plan of the day is stored"
LATER_CYCLE = "a later cycle of this card; its plan is not stored"
STATE_NO_PLAN = "a state change stores no plan"
SF_NO_PLAN = "Stock Fessor stores an entry price and level, not a trigger / stop plan"
NO_BAR = "this row stores no entry bar"
EXIT_NO_BAR = "a Luk exit is graded from 1-minute bars; only its time is stored (invalidation.at)"
NO_PRICE = "not stored for this event"
EXIT_NOT_ENTRY = "an exit is not an entry"
NO_DELIVERY = "a state change is not delivered"
NO_PUSH = "no push on file for this card"
NO_PRIOR = "no alert row on file for this exit"
NO_STOP_PX = "the stop-out price is not stored"
DEDUPE_NOTE = "dedupe by event_id: a re-graded Luk exit can come again with the same id"
SINCE_NOTE = "since / the cursor filter on when we published an event, else when we detected it — not on the bar time"
SINCE_IGNORED = "since is ignored when a cursor is given; the cursor carries the window"
UNORDERED_NOTE = "{n} stored row(s) carry no clock at all and cannot be ordered; not served"
OLD_GRADE_NOTE = "{n} Luk exit(s) are from an older grade version and wait for a re-grade; not served"
FAILED_NOTE = "{name} could not be read; the other sources are served"
ALERTS_UNREAD = "the alert rows could not be read"
HELD_NOTE = ("a source could not be read, so the cursor stays at its floor: call again with next_cursor and what "
             "this read missed arrives once the source reads; what was served here is not served again")
DEGRADED_NOTE = ("{n} event(s) were served without their alert rows (plan / prior_event_id null); each comes again "
                 "with the same event_id once the alert rows read — keep the later copy")
WITHHELD_NOTE = ("{n} A+ path entr(ies) wait for the alert rows (without them an A+ again cannot be told from the "
                 "alert's own pass); they arrive once the alert rows read")
UNREAD_FULL = ("a source could not be read and too many events were served since this cursor to remember; call "
               "again with the same cursor once the source reads")
NOT_STORED = {
    "gajjala": ({"type": "aplus_again", "reason": "its plan is not stored: " + ONLY_FIRST_PLAN},
                {"type": "potential_again", "reason": "its plan is not stored: " + ONLY_FIRST_PLAN},
                {"type": "stopped", "reason": "the plan of a stop in a later cycle of a card is not stored"}),
    "luk_long": ({"type": "potential", "reason": "Luk potentials are not stored (one read per day, overwritten)"},
                 {"type": "stopped", "reason": "live Luk stop-outs are not stored; exits come when graded"}),
    "luk_short": ({"type": "potential", "reason": "Luk potentials are not stored (one read per day, overwritten)"},
                  {"type": "stopped", "reason": "live Luk stop-outs are not stored; exits come when graded"}),
    "stockfessor": (),
}
SF_NOTHING = {"type": "aplus", "reason": "nothing stored: no Stock Fessor ring is on file"}
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")                   # = tools.SYMBOL_RE (a test pins equality)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class _Bad(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


# ── the vocabularies, read from the house modules at call time (never typed twice) ───────────────────────────────
def _house():
    from catalysts.medical.reaction import rth_close_time
    from chart_maps.gajjala import alerts as GA
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import detectors as GD
    from chart_maps.gajjala import ledger as GL
    from chart_maps.gajjala import store as GS
    from chart_maps.gajjala import variant as GV
    from chart_maps.luk import constants as LC
    from chart_maps.luk import ledger as LL
    from chart_maps.luk import store as LS
    from chart_maps.luk.variant import LUK
    from chart_maps.stockfessor import rules as SFR
    from chart_maps.stockfessor import store as SFS
    from daytrading.data import ET_RTH_OPEN
    from supply_demand.timeframes import HALF_DAYS
    return {"rth_close_time": rth_close_time, "GA": GA, "GC": GC, "GD": GD, "GL": GL, "GS": GS, "GV": GV, "LC": LC,
            "LL": LL, "LS": LS, "LUK": LUK, "SFR": SFR, "SFS": SFS, "ET_RTH_OPEN": ET_RTH_OPEN,
            "HALF_DAYS": HALF_DAYS}


def _state(h: dict, word: str) -> str:
    """A detector state word, checked against detectors.STATES (KeyError if the house vocabulary moved)."""
    states = {s: s for s in h["GD"].STATES}
    return states[word]


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _utc(v) -> Optional[datetime]:
    """A stored clock → aware UTC: a datetime (naive = UTC, the live client's naive stamps) or an ISO string with any
    offset (naive = UTC, `Z` accepted). Anything else → None."""
    if isinstance(v, datetime):
        return v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)
    if isinstance(v, str) and v.strip():
        try:
            d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)
    return None


def _iso(d: Optional[datetime]) -> Optional[str]:
    return d.astimezone(UTC).isoformat() if isinstance(d, datetime) else None


def _num(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _hash(event_id: str) -> str:
    return hashlib.sha256(event_id.encode("utf-8")).hexdigest()[:HASH_LEN]


def _key(ev: dict) -> tuple:
    return ev["_k"], ev["event_id"]


def _as_int(v) -> Optional[int]:
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and math.isfinite(v) and v.is_integer():
        return int(v)
    return None


# ── the arguments ─────────────────────────────────────────────────────────────────────────────────────────────────
def parse_since(v, now: datetime) -> datetime:
    """ISO-8601 with an offset, or YYYY-MM-DD (= 00:00 ET). A time without an offset → naive_time; later than now →
    out_of_range."""
    if not isinstance(v, str) or not v.strip():
        raise _Bad("bad_type", "since must be an ISO-8601 time with an offset, or YYYY-MM-DD")
    s = v.strip()
    if _DATE_RE.match(s):
        try:
            d = datetime.combine(date.fromisoformat(s), dtime(0, 0), tzinfo=ET)
        except ValueError:
            raise _Bad("bad_time", "since is not a real date") from None
    else:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            raise _Bad("bad_time", "since must be an ISO-8601 time with an offset, or YYYY-MM-DD") from None
        if d.tzinfo is None:
            raise _Bad("naive_time", "since has no offset; add one (e.g. -05:00) or pass a YYYY-MM-DD date")
    d = d.astimezone(UTC)
    if d > now:
        raise _Bad("out_of_range", "since is in the future")
    return d


def parse_args(args: dict, now: datetime) -> dict:
    """The validated arguments: {since, strategy, sources, types, symbol, limit, cursor, filters}. No DB call."""
    args = args if isinstance(args, dict) else {}
    extra = sorted(str(k)[:40] for k in args if k not in ARG_KEYS)
    if extra:
        raise _Bad("unknown_key", f"{TOOL} takes only {', '.join(ARG_KEYS)}; unknown: {', '.join(extra)}")
    strategy = args.get("strategy", "all")
    if not isinstance(strategy, str):
        raise _Bad("bad_type", "strategy must be a string")
    strategy = strategy.strip() or "all"
    if strategy not in STRATEGIES:
        raise _Bad("unknown_strategy", f"strategy must be one of {', '.join(STRATEGIES)}")
    types_raw = args.get("types", "")
    if not isinstance(types_raw, str):
        raise _Bad("bad_type", "types must be a comma list in one string")
    words = [t.strip() for t in types_raw.split(",") if t.strip()]
    bad = [t for t in words if t not in TYPES]
    if bad:
        raise _Bad("unknown_type", f"types must be from {', '.join(TYPES)}")         # never echoed
    types = tuple(t for t in TYPES if t in set(words)) if words else DEFAULT_TYPES
    symbol = args.get("symbol", "")
    if not isinstance(symbol, str):
        raise _Bad("bad_type", "symbol must be a string")
    symbol = symbol.strip().upper()
    if symbol and not SYMBOL_RE.match(symbol):
        raise _Bad("bad_symbol", "symbol must be a ticker: one letter then up to 9 letters, digits, . or -")
    limit = args.get("limit", LIMIT_DEFAULT)
    n = _as_int(limit)
    if n is None:
        raise _Bad("bad_type", "limit must be a whole number")
    if not 1 <= n <= LIMIT_MAX:
        raise _Bad("out_of_range", f"limit must be 1..{LIMIT_MAX}")
    cursor = args.get("cursor", "")
    if not isinstance(cursor, str):
        raise _Bad("bad_type", "cursor must be a string")
    cursor = cursor.strip()
    since = None
    if not cursor:
        if "since" not in args or args.get("since") in (None, ""):
            raise _Bad("missing_argument", "since is required unless a cursor is given")
        since = parse_since(args.get("since"), now)
    filters = {"strategy": strategy, "types": list(types), "symbol": symbol}
    return {"since": since, "strategy": strategy, "sources": GROUPS[strategy], "types": types, "symbol": symbol,
            "limit": n, "cursor": cursor, "filters": filters, "since_given": "since" in args and bool(args.get("since"))}


def _decode_cursor(cursor: str, filters: dict) -> tuple:
    """→ ((K, id) floor, [hashes], [degraded hashes]). paging.decode checks the version, tool, filters and size; the
    body is checked here, strictly. `d` (optional, a subset of `s`): the events served without their alert rows."""
    from . import paging as P
    try:
        body = P.decode(TOOL, filters, cursor)
    except P.CursorError as exc:
        raise _Bad(str(getattr(exc, "code", None) or "bad_cursor"),
                   str(getattr(exc, "message", "") or "the cursor is not valid; start again without a cursor")) from None
    if not isinstance(body, dict):
        raise _Bad("bad_cursor", "the cursor is not valid; start again without a cursor")
    k, s, dg = body.get("k"), body.get("s"), body.get("d", [])
    hx = re.compile(r"[0-9a-f]{%d}" % HASH_LEN)
    if (not isinstance(k, list) or len(k) != 2 or not all(isinstance(x, str) for x in k)
            or not isinstance(s, list) or len(s) > MAX_SEEN
            or not all(isinstance(x, str) and hx.fullmatch(x) for x in s)
            or not isinstance(dg, list) or not all(isinstance(x, str) and x in s for x in dg)):
        raise _Bad("bad_cursor", "the cursor is not valid; start again without a cursor")
    kt = _utc(k[0])
    if kt is None or not k[0].strip() or "+" not in k[0] and not k[0].endswith("Z"):
        raise _Bad("bad_cursor", "the cursor is not valid; start again without a cursor")
    return (kt, k[1]), list(dict.fromkeys(s)), list(dict.fromkeys(dg))


# ── the session block ─────────────────────────────────────────────────────────────────────────────────────────────
def _window(h: dict, strategy: str, day: date) -> Optional[tuple]:
    """(from, to) ET times of the strategy's own entry window on `day` — fresh._trade_clock, the ONE engine
    market_session's trade_window uses (the ledgers' fill_window; Stock Fessor's SF_WINDOW_* cut at the close)."""
    from . import fresh as F
    try:
        lo, hi, _rule = F._trade_clock(strategy, day)
    except Exception:                                           # noqa: BLE001 — an unknown strategy → no window
        return None
    return lo, hi


def _session(h: dict, strategy: str, date_iso, open_utc: Optional[datetime], ref_utc: Optional[datetime],
             entry: bool = True) -> dict:
    """{date, bucket: pre|rth|ah, half_day, in_trade_window}. The bucket is judged by the bar's OPEN (else the
    reference clock); the trade window by the reference clock (the entry bar's close, else the detection clock) —
    the first moment a fill could start."""
    iso = str(date_iso)[:10] if date_iso else None
    try:
        day = date.fromisoformat(iso) if iso else None
    except ValueError:
        day = None
    out = {"date": iso, "bucket": None, "half_day": (iso in h["HALF_DAYS"]) if iso else None, "in_trade_window": None}
    if day is None:
        return out
    at = open_utc or ref_utc
    if at is not None:
        t = at.astimezone(ET)
        close = datetime.combine(t.date(), h["rth_close_time"](t.date()), tzinfo=ET)
        opn = datetime.combine(t.date(), h["ET_RTH_OPEN"], tzinfo=ET)
        out["bucket"] = "pre" if t < opn else ("rth" if t < close else "ah")
    if entry and ref_utc is not None:
        win = _window(h, strategy, day)
        if win is not None:
            t = ref_utc.astimezone(ET)
            lo = datetime.combine(day, win[0], tzinfo=ET)
            hi = datetime.combine(day, win[1], tzinfo=ET)
            out["in_trade_window"] = bool(lo <= t < hi)
    return out


def _bar(stamp, frame: Optional[str]) -> Optional[dict]:
    from . import fresh as F
    if not isinstance(stamp, str) or not stamp.strip():
        return None
    b = F.bar_times(stamp, frame or "5m")
    return b if isinstance(b, dict) and (b.get("open_utc") or b.get("close_utc")) else None


def _plan(trigger, stop, side: str) -> dict:
    from . import fresh as F
    return F.plan(trigger, stop, side)


# ── the event rows ────────────────────────────────────────────────────────────────────────────────────────────────
def _event(h, *, event_id, typ, strategy, symbol, setup, direction, frame, plan, plan_basis, plan_reason, bar,
           detected, published, date_iso, invalidation, delivery, price, coll, src_id, reasons, extra=None,
           entry=True, ref=None) -> dict:
    """One event row + its internal sort key `_k` and the field reasons `_r` (dotted path → reason)."""
    open_u = _utc((bar or {}).get("open_utc")) if bar else None
    close_u = _utc((bar or {}).get("close_utc")) if bar else None
    ref_u = ref if ref is not None else (close_u or detected)
    ev = {"event_id": event_id, "type": typ, "strategy": strategy, "symbol": symbol, "setup": setup,
          "direction": direction, "frame": frame, "plan": plan, "plan_basis": plan_basis, "plan_reason": plan_reason,
          "bar": bar, "detected_at": _iso(detected), "published_at": _iso(published),
          "session": _session(h, strategy, date_iso, open_u, ref_u, entry=entry),
          "invalidation": invalidation, "delivery": delivery, "price_at_detection": price,
          "source": {"collection": coll, "id": src_id}}
    if extra:
        ev.update(extra)
    ev["_k"] = published or detected
    ev["_r"] = dict(reasons)
    return ev


def _inval(level=None, reason=None, price=None, at=None, prior=None, **more) -> dict:
    out = {"level": level, "reason": reason, "price": price, "at": at, "prior_event_id": prior}
    out.update(more)
    return out


def _split_id(_id: str, prefixes: tuple) -> Optional[tuple]:
    """(base key without the shadow prefix, '#state' suffix or '', shadow?) when `_id` starts with an allowed prefix."""
    if not isinstance(_id, str):
        return None
    for pre, shadow in prefixes:
        if _id.startswith(pre):
            base, _sep, suffix = _id.partition("#")
            return base, suffix, shadow
    return None


def alert_events(h: dict, docs: list, *, coll: str, strategy_of, id_prefix: str, prefixes: tuple,
                 primary: str) -> list:
    """aplus / aplus_not_rung events of one alerts collection. `prefixes` = ((prefix, shadow?), …) — the allow list."""
    out = []
    for d in docs or []:
        if not isinstance(d, dict):
            continue
        parts = _split_id(d.get("_id"), prefixes)
        if parts is None:
            continue
        _base, suffix, _shadow = parts
        sym, setup = str(d.get("symbol") or "").upper(), d.get("setup")
        strategy = strategy_of(setup)
        short = strategy == "luk_short"
        side = "short" if short else "long"
        frame = d.get("frame") or primary
        reasons = {}
        detected = _utc(d.get("at"))
        if detected is None:
            reasons["detected_at"] = NO_PASS_CLOCK
        published = _utc(d.get("claimed_at")) if not suffix else None
        if published is None:
            reasons["published_at"] = NOT_RUNG if suffix else PASS_CLOCK_ONLY
        bar = _bar(d.get("entry_bar_t"), frame)
        if bar is None:
            reasons["bar"] = NO_BAR
        plan = _plan(d.get("trigger"), d.get("stop"), side)
        price = _num(d.get("price"))
        if price is None:
            reasons["price_at_detection"] = NO_PRICE
        ev = _event(h, event_id=f"{id_prefix}{d['_id']}", typ="aplus_not_rung" if suffix else "aplus",
                    strategy=strategy, symbol=sym, setup=setup, direction=side, frame=frame, plan=plan,
                    plan_basis="aplus_alert", plan_reason=None, bar=bar, detected=detected, published=published,
                    date_iso=d.get("date"), invalidation=_inval(level=_num(d.get("stop")), reason="stop"),
                    delivery={"state": suffix or d.get("state"), "mutable": True}, price=price, coll=coll,
                    src_id=d["_id"], reasons=reasons)
        ev["_det"] = detected or published
        ev["_card"] = (str(d.get("date") or "")[:10], sym, setup)
        out.append(ev)
    return out


def potential_events(h: dict, docs: list, alerts_by_card: dict, *, coll: str, alerts_unread: bool = False,
                     withheld: Optional[list] = None) -> list:
    """potential (entry 0 / first_*) and the path events of every gajjala_potentials doc.

    `alerts_unread` (the gajjala_alerts read failed): a stop / invalid is served with `plan: null`, no prior and the
    reason ALERTS_UNREAD (never `first_sighting`), marked `_degraded`; an `aplus` path entry is withheld (its id goes
    to `withheld`), because an A+ again cannot be told from the alert's own pass without the alert rows."""
    GC = h["GC"]
    stopped, invalid, aplus = _state(h, "stopped"), _state(h, "invalid"), _state(h, "aplus")
    primary = h["GV"].GG5.primary
    out = []
    for d in docs or []:
        if not isinstance(d, dict) or not d.get("_id"):
            continue
        pid, sym, setup = d["_id"], str(d.get("symbol") or "").upper(), d.get("setup")
        date_iso = str(d.get("date") or "")[:10]
        frame = d.get("frame") or primary
        path = [e for e in (d.get("state_path") or []) if isinstance(e, dict)]
        first_id = f"gg:pot:{pid}:first"
        cards = alerts_by_card.get((date_iso, sym, setup), [])
        # entry 0 / first_* → potential
        det0 = _utc(d.get("first_seen")) or (_utc(path[0].get("at")) if path else None)
        reasons = {"published_at": PASS_CLOCK_ONLY}
        bar0 = _bar(d.get("first_bar_t"), frame)
        if bar0 is None:
            reasons["bar"] = NO_BAR
        px0 = _num(d.get("first_px"))
        if px0 is None:
            reasons["price_at_detection"] = NO_PRICE
        push = d.get("push") if isinstance(d.get("push"), dict) else None
        if push is None or push.get("state") is None:
            reasons["delivery.state"] = NO_PUSH
        first_plan = _plan(d.get("first_trigger"), d.get("first_stop"), "long")
        out.append(_event(h, event_id=first_id, typ="potential", strategy="gajjala", symbol=sym, setup=setup,
                          direction="long", frame=frame, plan=first_plan, plan_basis="first_sighting",
                          plan_reason=None, bar=bar0, detected=det0, published=None, date_iso=date_iso,
                          invalidation=_inval(level=_num(d.get("first_stop")), reason="stop"),
                          delivery={"state": (push or {}).get("state"), "mutable": True}, price=px0, coll=coll,
                          src_id=pid, reasons=reasons, extra={"kind": d.get("first_kind")}))
        # the path, i ≥ 1, in cycles
        cycle, cycle_start = 0, (_utc(path[0].get("at")) if path else det0)
        seen_ids = set()
        for i in range(1, len(path)):
            e, prev = path[i], path[i - 1]
            st, kind, at_s = e.get("state"), e.get("kind"), e.get("at")
            at = _utc(at_s)
            eid = f"gg:pot:{pid}:{st}:{at_s}"
            ends_cycle = st in (stopped, invalid)
            reasons = {"published_at": PASS_CLOCK_ONLY, "price_at_detection": NO_PRICE}
            extra = {"state": st, "kind": kind}
            plan, basis, preason, inval = None, None, None, _inval()
            same_pass = [a for a in cards if at is not None and a.get("_det") is not None
                         and abs((a["_det"] - at).total_seconds()) <= SAME_PASS_SEC]
            degraded = False
            if ends_cycle and alerts_unread:
                typ = "stopped" if st == stopped else "setup_invalid"
                preason, degraded = ALERTS_UNREAD, True
                reasons["invalidation.prior_event_id"] = ALERTS_UNREAD
                reasons["invalidation.level"] = ALERTS_UNREAD
                reasons["invalidation.price"] = NO_STOP_PX
                inval = _inval(level=None, reason=typ, at=at_s, prior=None)
                cycle += 1
                cycle_start = at
            elif ends_cycle:
                typ = "stopped" if st == stopped else "setup_invalid"
                lo = (cycle_start - timedelta(seconds=SAME_PASS_SEC)) if cycle_start is not None else None
                inside = [a for a in cards if a.get("_det") is not None and at is not None
                          and (lo is None or a["_det"] >= lo) and a["_det"] <= at]
                prior = None
                if inside:
                    a = max(inside, key=lambda x: (x["_det"], x["event_id"]))
                    plan, basis, prior = a["plan"], "aplus_alert", a["event_id"]
                elif cycle == 0:
                    plan, basis, prior = first_plan, "first_sighting", first_id
                else:
                    preason = LATER_CYCLE
                    reasons["invalidation.prior_event_id"] = LATER_CYCLE
                stop_level = (plan or {}).get("stop") if isinstance(plan, dict) else None
                if stop_level is None:
                    reasons["invalidation.level"] = LATER_CYCLE if preason else "the plan carries no stop"
                inval = _inval(level=stop_level, reason=typ, at=at_s, prior=prior)
                reasons["invalidation.price"] = NO_STOP_PX
                cycle += 1
                cycle_start = at
            elif st == aplus and alerts_unread:
                if withheld is not None and eid not in withheld:
                    withheld.append(eid)
                continue
            elif st == aplus and not same_pass:
                typ, preason = "aplus_again", ONLY_FIRST_PLAN
            elif kind is not None and prev.get("kind") is None and st != aplus:
                typ, preason = "potential_again", ONLY_FIRST_PLAN
                extra["after_state"] = prev.get("state")
            else:
                typ, preason = "state_change", STATE_NO_PLAN
            if plan is None:
                reasons["plan"] = preason
            if eid in seen_ids:                                  # a duplicated entry (same state, same clock)
                continue
            seen_ids.add(eid)
            bar = _bar(e.get("bar_t"), frame)
            if bar is None:
                reasons["bar"] = NO_BAR
            reasons["delivery.state"] = NO_DELIVERY
            ev = _event(h, event_id=eid, typ=typ, strategy="gajjala", symbol=sym, setup=setup,
                        direction="long", frame=frame, plan=plan, plan_basis=basis, plan_reason=preason,
                        bar=bar, detected=at, published=None, date_iso=date_iso, invalidation=inval,
                        delivery={"state": None, "mutable": True}, price=None, coll=coll, src_id=pid,
                        reasons=reasons, extra=extra)
            if degraded:
                ev["_degraded"] = True
            out.append(ev)
    return out


def exit_events(h: dict, docs: list, long_ids: set, short_ids: set, *, coll: str, long_unread: bool = False,
                short_unread: bool = False) -> tuple:
    """(stopped / exit events of the current-grade luk_ledger rows with `walk.exit`, older-grade count).

    `long_unread` / `short_unread` (that side's alert read failed): no prior is looked up; `prior_event_id` null with
    the reason ALERTS_UNREAD (never NO_PRIOR), marked `_degraded`."""
    LC, LL, GA, LUK = h["LC"], h["LL"], h["GA"], h["LUK"]
    out, old = [], 0
    for d in docs or []:
        if not isinstance(d, dict) or not d.get("_id"):
            continue
        w = d.get("walk") if isinstance(d.get("walk"), dict) else None
        if w is None or w.get("exit") not in LL.EXITS:
            continue
        if d.get("version") != LL.GRADE_VERSION:
            old += 1
            continue
        sym, setup = str(d.get("symbol") or "").upper(), d.get("setup")
        date_iso = str(d.get("date") or "")[:10]
        short = setup in LC.LUK_SHORT_SETUPS
        strategy, side = ("luk_short", "short") if short else ("luk_long", "long")
        alert = d.get("alert") if isinstance(d.get("alert"), dict) else {}
        graded = _utc(d.get("graded_at"))
        reasons = {"bar": EXIT_NO_BAR, "session.in_trade_window": EXIT_NOT_ENTRY,
                   "price_at_detection": NO_PRICE, "delivery.state": "an exit is graded, not delivered"}
        prior, rung = None, None
        try:
            claim = GA.claim_key(date_iso, sym, setup, LUK)
            shadow = GA.shadow_key(date_iso, sym, setup, LUK)
        except Exception:                                       # noqa: BLE001
            claim = shadow = None
        unread = short_unread if short else long_unread
        if unread:
            prior, rung = None, None
        elif short:
            if shadow in short_ids:
                prior, rung = f"luk:short:{shadow}", True
        elif claim in long_ids:
            prior, rung = f"luk:alert:{claim}", True
        elif shadow in long_ids:
            prior, rung = f"luk:alert:{shadow}", True
        else:
            late = sorted(i for i in long_ids if claim and shadow and (i.startswith(claim + "#")
                                                                     or i.startswith(shadow + "#")))
            if late:
                prior, rung = f"luk:alert:{late[0]}", False
        if unread:
            reasons["invalidation.prior_event_id"] = ALERTS_UNREAD
        elif prior is None:
            reasons["invalidation.prior_event_id"] = NO_PRIOR
        exit_at = _utc(w.get("exit_t"))
        if exit_at is None:
            reasons["invalidation.at"] = "the exit was taken at a session close; only its date is stored"
        typ = "stopped" if w.get("exit") == LL.EXITS[0] else "exit"
        ev = _event(h, event_id=f"luk:exit:{d['_id']}", typ=typ, strategy=strategy, symbol=sym, setup=setup,
                    direction=side, frame=alert.get("frame") or LUK.primary,
                    plan=_plan(alert.get("trigger"), alert.get("stop"), side), plan_basis="aplus_alert",
                    plan_reason=None, bar=None, detected=graded, published=graded,
                    date_iso=w.get("exit_date") or date_iso,
                    invalidation=_inval(level=_num(alert.get("stop")), reason=w.get("exit"),
                                        price=_num(w.get("exit_px")), at=_iso(exit_at), prior=prior,
                                        prior_rung=rung),
                    delivery={"state": None, "mutable": True}, price=None, coll=coll, src_id=d["_id"],
                    reasons=reasons, entry=False, ref=exit_at)
        ev["_exit"] = True
        if unread:
            ev["_degraded"] = True
        out.append(ev)
    return out, old


def ring_events(h: dict, docs: list, *, coll: str) -> list:
    """Stock Fessor shadow rings (stockfessor_days.ring)."""
    SFR = h["SFR"]
    out = []
    for d in docs or []:
        ring = d.get("ring") if isinstance(d, dict) and isinstance(d.get("ring"), dict) else None
        if ring is None or not isinstance(ring.get("key"), str):
            continue
        key = ring["key"]
        sym = str(d.get("symbol") or "").upper()
        setup = key.rsplit("|", 1)[-1] if "|" in key else None
        det = _utc(ring.get("at_utc"))
        reasons = {"published_at": "shadow only; " + PASS_CLOCK_ONLY, "plan": SF_NO_PLAN, "bar": NO_BAR,
                   "delivery.state": "shadow only; never sent"}
        px = _num(ring.get("entry_px"))
        if px is None:
            reasons["price_at_detection"] = NO_PRICE
        out.append(_event(h, event_id=f"sf:ring:{key}", typ="aplus", strategy="stockfessor", symbol=sym, setup=setup,
                          direction="long", frame=SFR.SF_FRAME, plan=None, plan_basis=None, plan_reason=SF_NO_PLAN,
                          bar=None, detected=det, published=None, date_iso=d.get("session"),
                          invalidation=_inval(), delivery={"state": "shadow", "mutable": True}, price=px, coll=coll,
                          src_id=d.get("_id"), reasons=reasons, extra={"level": _num(ring.get("level"))}))
    return out


# ── the reads ─────────────────────────────────────────────────────────────────────────────────────────────────────
GG_ALERT_FIELDS = {k: 1 for k in ("_id", "date", "symbol", "setup", "frame", "trigger", "stop", "entry_bar_t", "at",
                                  "claimed_at", "state", "price")}
POT_FIELDS = {k: 1 for k in ("_id", "date", "symbol", "setup", "frame", "first_seen", "first_kind", "first_px",
                             "first_trigger", "first_stop", "first_bar_t", "state_path", "graveyard_on", "push.state")}
LEDGER_FIELDS = {k: 1 for k in ("_id", "date", "symbol", "setup", "alert", "walk.exit", "walk.exit_t", "walk.exit_px",
                                "walk.exit_date", "graded_at", "version")}
SF_FIELDS = {k: 1 for k in ("_id", "session", "symbol", "ring")}


class _Reads:
    """One reader's reads: each `find` / `find_one` / `distinct` is soft — a raise records the collection as failed
    (the ReadLog has the fault) and answers None."""

    def __init__(self, rdb):
        self.rdb, self.failed, self.read = rdb, [], []

    def _run(self, name, fn):
        if name not in self.read:
            self.read.append(name)
        try:
            return fn(self.rdb[name])
        except Exception:                                       # noqa: BLE001 — ReadColl recorded the fault
            if name not in self.failed:
                self.failed.append(name)
            return None

    def find(self, name, q, fields):
        return self._run(name, lambda c: list(c.find(q, fields)))

    def find_one(self, name, q, fields=None):
        return self._run(name, lambda c: c.find_one(q, fields) if fields else c.find_one(q))

    def distinct(self, name, field):
        return self._run(name, lambda c: list(c.distinct(field)))


def _q(base: dict, symbol: str) -> dict:
    return dict(base, symbol=symbol) if symbol else base


def _min_date(values) -> Optional[str]:
    ds = sorted(str(v)[:10] for v in values or [] if isinstance(v, str) and _DATE_RE.match(str(v)[:10]))
    return ds[0] if ds else None


def _min_id_date(ids, prefixes: tuple) -> Optional[str]:
    out = []
    for i in ids or []:
        p = _split_id(i, prefixes)
        if p is None:
            continue
        rest = p[0].split(":")[-1]
        out.append(rest.split("|", 1)[0])
    return _min_date(out)


def _pass_at(doc) -> Optional[str]:
    if not isinstance(doc, dict):
        return None
    return _iso(_utc(doc.get("finished_at")) or _utc(doc.get("at")))


def collect(h: dict, rd: _Reads, sources: tuple, symbol: str, floor_day: str) -> tuple:
    """(events, coverage rows, counts) of the selected sources."""
    GS, GV, LS, LC, LUK, GA, SFS = h["GS"], h["GV"], h["LS"], h["LC"], h["LUK"], h["GA"], h["SFS"]
    shadow_pre = GA.SHADOW_CLAIM_PREFIX
    probe = GS.GajjalaStore(colls={}, variant=GV.GG5)               # physical() only — touches no Mongo
    gg_alerts, gg_pots, gg_passes = probe.physical(GS.ALERTS), probe.physical(GS.POTENTIALS), probe.physical(GS.PASSES)
    gg_pref = ((f"{shadow_pre}{GV.GG5.claim_prefix}:", True), (f"{GV.GG5.claim_prefix}:", False))
    luk_pref = ((f"{shadow_pre}{LUK.claim_prefix}:", True), (f"{LUK.claim_prefix}:", False))
    events, cov, counts = [], [], {"old_grade_n": 0}
    want = set(sources)

    def luk_strategy(setup):
        return "luk_short" if setup in LC.LUK_SHORT_SETUPS else "luk_long"

    if "gajjala" in want:
        pots = rd.find(gg_pots, _q({"$or": [{"date": {"$gte": floor_day}}, {"graveyard_on": {"$gte": floor_day}}]},
                                   symbol), POT_FIELDS)
        a_day = _min_date([floor_day] + [p.get("date") for p in pots or [] if isinstance(p, dict)]) or floor_day
        alerts = rd.find(gg_alerts, _q({"date": {"$gte": a_day}}, symbol), GG_ALERT_FIELDS)
        alerts_unread = alerts is None                              # None = the read failed; [] = nothing stored
        a_ev = alert_events(h, alerts, coll=gg_alerts, strategy_of=lambda s: "gajjala", id_prefix="gg:alert:",
                            prefixes=gg_pref, primary=GV.GG5.primary)
        by_card: dict = {}
        for a in a_ev:
            by_card.setdefault(a["_card"], []).append(a)
        events += a_ev
        withheld: list = []
        events += potential_events(h, pots or [], by_card, coll=gg_pots, alerts_unread=alerts_unread,
                                   withheld=withheld)
        counts["withheld_n"] = len(withheld)
        rf = [_min_id_date(rd.distinct(gg_alerts, "_id"), gg_pref), _min_date(rd.distinct(gg_pots, "date"))]
        cov.append({"strategy": "gajjala", "stored_types": list(STORED_TYPES["gajjala"]),
                    "not_stored": list(NOT_STORED["gajjala"]), "records_from": _min_date([x for x in rf if x]),
                    "last_pass_at": _pass_at(rd.find_one(gg_passes, {"_id": GS.LATEST_ID}))})
    if want & {"luk_long", "luk_short"}:
        led = rd.find(LS.LEDGER, _q({}, symbol), LEDGER_FIELDS) or []
        a_day = _min_date([floor_day] + [d.get("date") for d in led if isinstance(d, dict)]) or floor_day
        luk_ev = []
        long_ids, short_ids = set(), set()
        long_unread = short_unread = False
        if "luk_long" in want:                                  # the exits' own alert rows can be older than the floor
            la = rd.find(LS.ALERTS, _q({"date": {"$gte": a_day}}, symbol), GG_ALERT_FIELDS)
            long_unread, la = la is None, la or []
            long_ids = {d.get("_id") for d in la if isinstance(d, dict)}
            luk_ev += alert_events(h, la, coll=LS.ALERTS, strategy_of=luk_strategy, id_prefix="luk:alert:",
                                   prefixes=luk_pref, primary=LUK.primary)
        if "luk_short" in want:
            ls_ = rd.find(LS.SHORT_ALERTS, _q({"date": {"$gte": a_day}}, symbol), GG_ALERT_FIELDS)
            short_unread, ls_ = ls_ is None, ls_ or []
            short_ids = {d.get("_id") for d in ls_ if isinstance(d, dict)}
            luk_ev += alert_events(h, ls_, coll=LS.SHORT_ALERTS, strategy_of=lambda s: "luk_short",
                                   id_prefix="luk:short:", prefixes=(luk_pref[0],), primary=LUK.primary)
        x_ev, old = exit_events(h, led, long_ids, short_ids, coll=LS.LEDGER, long_unread=long_unread,
                                short_unread=short_unread)
        counts["old_grade_n"] = old
        luk_ev += [e for e in x_ev if e["strategy"] in want]
        events += luk_ev
        lp = _pass_at(rd.find_one(LS.PASSES, {"_id": GS.LATEST_ID}))
        if "luk_long" in want:
            cov.append({"strategy": "luk_long", "stored_types": list(STORED_TYPES["luk_long"]),
                        "not_stored": list(NOT_STORED["luk_long"]),
                        "records_from": _min_id_date(rd.distinct(LS.ALERTS, "_id"), luk_pref), "last_pass_at": lp})
        if "luk_short" in want:
            cov.append({"strategy": "luk_short", "stored_types": list(STORED_TYPES["luk_short"]),
                        "not_stored": list(NOT_STORED["luk_short"]),
                        "records_from": _min_date(rd.distinct(LS.SHORT_ALERTS, "date")), "last_pass_at": lp})
    if "stockfessor" in want:
        days = rd.find(SFS.COLL_DAYS, _q({"ring": {"$exists": True}}, symbol), SF_FIELDS) or []
        r_ev = ring_events(h, days, coll=SFS.COLL_DAYS)
        counts["sf_rings_n"] = len(r_ev)
        events += r_ev
        pass_ats = [_utc(x) for x in (rd.distinct(SFS.COLL_PASS, "at") or [])]
        pass_ats = [x for x in pass_ats if x is not None]
        cov.append({"strategy": "stockfessor", "stored_types": list(STORED_TYPES["stockfessor"]),
                    "not_stored": [] if r_ev else [dict(SF_NOTHING)],
                    "records_from": _min_date([d.get("session") for d in days if isinstance(d, dict)]),
                    "last_pass_at": _iso(max(pass_ats)) if pass_ats else None})
    return events, cov, counts


# ── null reasons (one entry per field, never per row — §2.0 rule 3) ──────────────────────────────────────────────
def null_reasons_of(rows: list) -> dict:
    acc: dict = {}
    for ev in rows:
        for path, why in (ev.get("_r") or {}).items():
            acc.setdefault(f"events[].{path}", {}).setdefault(why, 0)
            acc[f"events[].{path}"][why] += 1
    out = {}
    for path, by in sorted(acc.items()):
        out[path] = next(iter(by)) if len(by) == 1 else [{"reason": r, "n": n} for r, n in sorted(by.items())]
    return out


def public(ev: dict) -> dict:
    return {k: v for k, v in ev.items() if not k.startswith("_")}


# ── the page ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _retry_after(keys: list, now: datetime) -> int:
    """Seconds until the oldest remembered key falls strictly below the next call's horizon (now − OVERLAP_SEC)."""
    first = min(k[0] for k in keys)
    return max(1, int(math.floor((first + timedelta(seconds=OVERLAP_SEC) - now).total_seconds())) + 1)


def page(events: list, floor: tuple, seen: list, horizon: tuple, limit: int, now: datetime, keep_unknown: bool,
         make_data, degraded: tuple = ()) -> dict:
    """The page cut of §2.2: {rows, has_more, total_n, floor, seen, degraded} or {error: (code, message, extra),
    status}.

    `keep_unknown` = this read is partial (a source failed): the floor is HELD where it was (never moved to the
    horizon or the last row — the failed source may hold events below either), and every served hash is remembered,
    so nothing is served twice and what the failed read missed arrives on a later call once it reads.
    `degraded` = the remembered hashes served without their alert rows: such an event is served again (same id) once
    it comes without `_degraded`."""
    from . import paging as P
    by_hash = {}
    for ev in events:
        by_hash.setdefault(_hash(ev["event_id"]), ev)
    seen_set, d_old = set(seen), set(degraded)
    known_old = {h_: _key(by_hash[h_]) for h_ in seen if h_ in by_hash}
    unknown_old = [h_ for h_ in seen if h_ not in by_hash] if keep_unknown else []

    def _skip(ev) -> bool:
        hh = _hash(ev["event_id"])
        return hh in seen_set and not (hh in d_old and not ev.get("_degraded"))

    cand = sorted((ev for ev in events if _key(ev) > floor and not _skip(ev)), key=_key)
    dedup, ids = [], set()
    for ev in cand:
        if ev["event_id"] in ids:
            continue
        ids.add(ev["event_id"])
        dedup.append(ev)
    cand = dedup
    n = P.fit(cand, make_data, limit) if cand else 0
    n = max(0, min(int(n), limit, len(cand)))
    if cand and n == 0:
        n = 1
    while True:
        rows = cand[:n]
        has_more = n < len(cand)
        last = _key(rows[-1]) if rows else None
        if keep_unknown:
            new_floor = floor
        elif has_more and last is not None and last < horizon:
            new_floor = last
        else:
            new_floor = max(floor, horizon)
        returned = dict(known_old)
        bad = {h_ for h_ in d_old if h_ in seen_set}
        for ev in rows:
            hh = _hash(ev["event_id"])
            returned[hh] = _key(ev)
            if ev.get("_degraded"):
                bad.add(hh)
            else:
                bad.discard(hh)
        new_seen = sorted(h_ for h_, k in returned.items() if k > new_floor) + [u for u in unknown_old]
        if len(new_seen) <= MAX_SEEN:
            break
        if n <= 1 and keep_unknown:
            return {"error": ("source_unread", UNREAD_FULL, {}), "status": "unavailable"}
        if n <= 1:
            keys = [k for h_, k in returned.items() if k > new_floor] or [new_floor]
            return {"error": ("overlap_too_large", "too many events within the overlap window to remember; call "
                              "again with the same cursor after retry_after_sec",
                              {"retry_after_sec": _retry_after(keys, now)})}
        n -= 1
    new_seen = list(dict.fromkeys(new_seen))
    return {"rows": rows, "has_more": has_more, "total_n": len(cand), "floor": new_floor, "seen": new_seen,
            "degraded": [h_ for h_ in new_seen if h_ in bad]}


def _result(status: str, *, data=None, coverage=None, freshness=None, source=None, notes=None, null_reasons=None,
            error=None) -> dict:
    return {"status": status, "data": data, "coverage": coverage, "freshness": freshness, "source": source,
            "notes": list(notes or []), "null_reasons": dict(null_reasons or {}), "error": error}


def _bad_result(exc: _Bad, status: str = "bad_argument") -> dict:
    err = {"code": exc.code, "message": exc.message}
    err.update(exc.extra or {})
    return _result(status, error=err, source={"tool": TOOL})


# ── the reader ────────────────────────────────────────────────────────────────────────────────────────────────────
def read(rdb, now: datetime, args: dict) -> dict:
    """The `list_signal_events` reader (frozen interface §6)."""
    now = now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)
    horizon = (now - timedelta(seconds=OVERLAP_SEC), "")                # H, taken before the reads
    notes = []
    try:
        a = parse_args(args, now)
        if a["cursor"]:
            floor, seen, dseen = _decode_cursor(a["cursor"], a["filters"])
            if a["since_given"]:
                notes.append(SINCE_IGNORED)
        else:
            floor, seen, dseen = (a["since"], ""), [], []
    except _Bad as exc:
        return _bad_result(exc)
    from . import paging as P
    h = _house()
    rd = _Reads(rdb)
    floor_day = floor[0].astimezone(ET).date().isoformat()
    events, cov, counts = collect(h, rd, a["sources"], a["symbol"], floor_day)
    types = set(a["types"])
    unordered = [e for e in events if e["_k"] is None]
    events = [e for e in events if e["_k"] is not None and e["type"] in types and e["strategy"] in a["sources"]
              and (not a["symbol"] or e["symbol"] == a["symbol"])]
    partial = bool(rd.failed)

    def body_of(rows, more, total, nxt):
        return {"events": [public(e) for e in rows],
                "page": {"limit": a["limit"], "returned_n": len(rows), "total_n": total, "has_more": more,
                         "next_cursor": nxt}}

    def make_data(rows):
        n_hash = len(seen) + len(rows) + ((len(dseen) + len(rows)) if (partial or dseen) else 0)
        reserve = "x" * (CURSOR_BASE_BYTES + CURSOR_HASH_BYTES * n_hash)
        return body_of(rows, True, len(rows), reserve)

    cut = page(events, floor, seen, horizon, a["limit"], now, partial, make_data, degraded=tuple(dseen))
    if "error" in cut:
        code, msg, extra = cut["error"]
        return _bad_result(_Bad(code, msg, **extra), cut.get("status", "bad_argument"))
    rows = cut["rows"]
    body = {"k": [_iso(cut["floor"][0]), cut["floor"][1]], "s": cut["seen"]}
    if cut["degraded"]:
        body["d"] = cut["degraded"]
    nxt = P.encode(TOOL, a["filters"], body)
    data = body_of(rows, cut["has_more"], cut["total_n"], nxt)
    sf_only = tuple(a["sources"]) == ("stockfessor",)
    if unordered:
        notes.append(UNORDERED_NOTE.format(n=len(unordered)))
    if counts.get("old_grade_n"):
        notes.append(OLD_GRADE_NOTE.format(n=counts["old_grade_n"]))
    if any(e.get("_exit") for e in rows):
        notes += [LUK_EXIT_NOTE, DEDUPE_NOTE]
    notes.append(SINCE_NOTE)
    for name in rd.failed:
        notes.append(FAILED_NOTE.format(name=name))
    if partial:
        notes.append(HELD_NOTE)
    n_deg = sum(1 for e in rows if e.get("_degraded"))
    if n_deg:
        notes.append(DEGRADED_NOTE.format(n=n_deg))
    if counts.get("withheld_n"):
        notes.append(WITHHELD_NOTE.format(n=counts["withheld_n"]))
    if partial:
        status = "partial"
    elif sf_only and not counts.get("sf_rings_n"):
        status = "no_data"
        notes.insert(0, NO_DATA_NOTE)
    else:
        status = "ok" if rows else "empty"
    coverage = {"by_strategy": cov, "types": list(a["types"]), "default_types": list(DEFAULT_TYPES),
                "opt_in_types": list(OPT_IN_TYPES), "unordered_n": len(unordered),
                "old_grade_n": counts.get("old_grade_n", 0), "failed": list(rd.failed)}
    freshness = {"read_at": _iso(now), "floor_at": _iso(cut["floor"][0]), "overlap_sec": OVERLAP_SEC,
                 "horizon_at": _iso(horizon[0])}
    return _result(status, data=data, coverage=coverage, freshness=freshness,
                   source={"tool": TOOL, "strategy": a["strategy"], "collections": list(rd.read)},
                   notes=notes, null_reasons=null_reasons_of(rows))


__all__ = ["TOOL", "OVERLAP_SEC", "MAX_SEEN", "SAME_PASS_SEC", "LIMIT_DEFAULT", "LIMIT_MAX", "STRATEGIES", "TYPES",
           "DEFAULT_TYPES", "OPT_IN_TYPES", "read", "parse_args", "parse_since", "alert_events", "potential_events",
           "exit_events", "ring_events", "page", "null_reasons_of"]
