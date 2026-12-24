"""Research context — the signal-time snapshot row (spec 2026-12-24 §3.1, §3.2, §2.6, §2.7; WP-5).

RESEARCH ONLY. PURE: no I/O. A row is frozen research numbers for ONE stored signal; it is never a gate, a filter, a
score or a second A+ rule, and it never feeds an order.

  * Mode `rebuilt` only: after the session, from closed bars and the stored alert row. `live` (a Mongo collection,
    HIS CALL #1) is NOT approved (his 2026-12-24 message): `row(mode="live")` raises `NotApproved`.
  * Alert rows are read through a KEY ALLOW-LIST (`signal_of`). `state` and `result` are never read: both change after
    the send (MCP §1.1). The claim's `gg_like` stamp keeps only its `ema_hold` check (C28).
  * Signals: Gajjala `GG:` / `SHADOW:GG:` claims without `#` (never `GGD:` / `GGX:` / `GGS:`), Luk `luk_alerts` without
    `#`, every `luk_short_alerts` row. Event ids = the MCP join key (`C.EVENT_ID_FORMATS`).
  * Lane, order, fill and push-receipt fields are written after the signal: they go to `latency.jsonl`, and a snapshot
    row carrying one raises (§4.4a).
  * `rule_segment` (§2.6) = a hash of the strategy's constants BY VALUE plus the source bytes of its detector and
    break-rule files, read from the RUNNING app at capture (`scripts/research_context_probe.py` re-implements
    `segment_hash`; a test pins equality). A GAJJALA row without `break_on` is `C.SEGMENT_PRE_BODY_CLOSE` (the
    body-close switch is Gajjala's, `gajjala/constants.py:554`); Luk never writes `break_on`, so a Luk row always
    carries its own strategy's captured hash — a Luk rule change opens a new segment and two rules never pool.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from typing import Any, Dict, Optional

from catalysts.medical.alerts import SHADOW_CLAIM_PREFIX
from chart_maps.gajjala import break_rule as _BR
from chart_maps.luk.variant import LUK as _LUK
from research_context import constants as C
from research_context import schema as S
from research_context import sessions as SS

STRATEGIES = ("gajjala", "luk_long", "luk_short")
COLLECTIONS = {"gajjala": "gajjala_alerts", "luk_long": "luk_alerts", "luk_short": "luk_short_alerts"}
LUK_SIGNAL_PREFIX = _LUK.claim_prefix + ":"
REFUSAL_MARK = "#"

ALLOWED_ALERT_KEYS = ("_id", "date", "symbol", "setup", "side", "frame", "entry_bar_t", "trigger", "stop", "price",
                      "risk_pct", "at", "claimed_at", "mode", _BR.STAMP_KEY, _BR.CLOSE_KEY, "gg_like")
NEVER_READ_KEYS = ("state", "result", "would_push", "note")
GG_LIKE_KEYS = ("entry_bar_t", "as_of")
GG_LIKE_CHECK_KEYS = ("key", "ok", "value", "bars", "need")
EMA_HOLD_KEY = "ema_hold"

# §4.4a: written after the signal — never in a snapshot row (any depth)
LANE_RECEIPT_KEYS = frozenset({"ordered_at", "fill_t", "fill_px", "notional", "order_source", "receipts",
                               "push_history", "gajjala_lane", "lane", "receipt", "received_t", "order_submitted_t",
                               "filled_t", "shown_at"})
VOLATILE_PATHS = (("times", "captured_t"),)         # excluded from the idempotence compare (store.py)

SEGMENT_SPECS = {                                   # §2.6, per strategy: (constants module, detector + break files)
    "gajjala": ("chart_maps.gajjala.constants", ("chart_maps/gajjala/detectors.py", "chart_maps/gajjala/break_rule.py")),
    "luk_long": ("chart_maps.luk.constants", ("chart_maps/luk/detectors.py",)),
    "luk_short": ("chart_maps.luk.constants", ("chart_maps/luk/shorts.py", "chart_maps/luk/short_gate.py")),
}


class NotApproved(PermissionError):
    """A step his 2026-12-24 message did not approve (the live writer, HIS CALL #1)."""


class SnapshotError(ValueError):
    """A row that breaks the snapshot rules."""


# ── rule segment (§2.6) ───────────────────────────────────────────────────────────────────────────────────────────
def _canon(v: Any):
    """A deterministic JSON form of a constant's value; `None` marker for a value that has none (skipped)."""
    if v is None or isinstance(v, (bool, str)):
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return repr(v) if not math.isfinite(v) else v
    if isinstance(v, (list, tuple)):
        out = [_canon(x) for x in v]
        return _SKIP if any(x is _SKIP for x in out) else out
    if isinstance(v, (set, frozenset)):
        out = [_canon(x) for x in v]
        if any(x is _SKIP for x in out):
            return _SKIP
        return sorted(out, key=lambda x: json.dumps(x, sort_keys=True))
    if isinstance(v, dict):
        out = {str(k): _canon(x) for k, x in v.items()}
        return _SKIP if any(x is _SKIP for x in out.values()) else out
    return _SKIP


_SKIP = object()


def constants_by_value(module: Any) -> Dict[str, Any]:
    """Every public UPPERCASE attribute of `module` whose value has a plain JSON form (functions, classes and modules
    are skipped). Over-splitting a segment is safer than pooling two rules."""
    out = {}
    for name in sorted(dir(module)):
        if name.startswith("_") or not name.isupper():
            continue
        v = _canon(getattr(module, name))
        if v is _SKIP:
            continue
        out[name] = v
    return out


def segment_hash(consts: Dict[str, Any], sources: Dict[str, bytes]) -> str:
    """sha256 over the constants by value and the named files' bytes (sorted by name). = the probe's copy."""
    h = hashlib.sha256()
    h.update(json.dumps(consts, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8"))
    for name in sorted(sources):
        h.update(b"\0" + name.encode("utf-8") + b"\0")
        h.update(hashlib.sha256(sources[name]).hexdigest().encode("ascii"))
    return h.hexdigest()


# ── signals (key allow-list) ──────────────────────────────────────────────────────────────────────────────────────
def is_signal(_id: Any, strategy: str) -> bool:
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}")
    if not isinstance(_id, str) or not _id or REFUSAL_MARK in _id:
        return False
    bare = _id[len(SHADOW_CLAIM_PREFIX):] if _id.startswith(SHADOW_CLAIM_PREFIX) else _id
    if strategy == "gajjala":
        if any(bare.startswith(p) for p in C.GG_NON_SIGNAL_PREFIXES):
            return False
        return bare.startswith(C.GG_SIGNAL_PREFIX)
    if strategy == "luk_long":
        return bare.startswith(LUK_SIGNAL_PREFIX)
    return True


def event_id(_id: str, strategy: str) -> str:
    key = {"gajjala": "gajjala", "luk_long": "luk_long", "luk_short": "luk_short"}[strategy]
    return C.EVENT_ID_FORMATS[key].format(_id=_id)


def _gg_like(blk: Any) -> Optional[dict]:
    if not isinstance(blk, dict):
        return None
    out = {k: blk.get(k) for k in GG_LIKE_KEYS if k in blk}
    checks = blk.get("checks")
    if isinstance(checks, list):
        out["checks"] = [{k: c.get(k) for k in GG_LIKE_CHECK_KEYS if k in c}
                         for c in checks if isinstance(c, dict) and c.get("key") == EMA_HOLD_KEY]
    return out


def _num(x: Any) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def bar_close_utc(entry_bar_t: Any) -> Optional[datetime]:
    """`entry_bar_t` is a NAIVE ET 'YYYY-MM-DD HH:MM' = the bar's CLOSE (chart_maps/gajjala/latency.py C4). Reading it
    as UTC would add 4–5 hours; it is read as ET, never UTC."""
    if isinstance(entry_bar_t, datetime):
        return SS.parse_ts(entry_bar_t if entry_bar_t.tzinfo else entry_bar_t.replace(tzinfo=SS.ET))
    if not isinstance(entry_bar_t, str) or len(entry_bar_t.strip()) < 16:
        return None
    try:
        d = datetime.fromisoformat(entry_bar_t.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=SS.ET)
    return SS.parse_ts(d)


def signal_of(doc: dict, strategy: str) -> Optional[dict]:
    """The allow-listed, normalised signal of one stored alert row; None when the row is not a signal. `state`,
    `result` and every key outside `ALLOWED_ALERT_KEYS` are never read."""
    if not isinstance(doc, dict):
        return None
    _id = doc.get("_id")
    if not is_signal(_id, strategy):
        return None
    a = {k: doc.get(k) for k in ALLOWED_ALERT_KEYS if k in doc}
    if "gg_like" in a:
        a["gg_like"] = _gg_like(a["gg_like"])
    side = "short" if strategy == "luk_short" else "long"
    if strategy == "luk_short" and a.get("side") not in (None, "short"):
        return None
    T = bar_close_utc(a.get("entry_bar_t"))
    P = SS.parse_ts(a.get("claimed_at"))
    D = None
    try:
        D = SS.as_day(a.get("date")).isoformat() if a.get("date") else None
    except SS.CalendarError:
        D = None
    out = {
        "_id": _id, "event_id": event_id(_id, strategy), "strategy": strategy, "side": side,
        "symbol": str(a.get("symbol") or "").upper() or None, "setup": a.get("setup"), "frame": a.get("frame"),
        "D": D, "entry_bar_t": a.get("entry_bar_t"), "bar_close_t": T, "published_t": P,
        "observed_t": SS.parse_ts(a.get("at")), "trigger": _num(a.get("trigger")), "stop": _num(a.get("stop")),
        "price_at_detection": _num(a.get("price")), "break_on": a.get(_BR.STAMP_KEY),
        "entry_bar_close": _num(a.get(_BR.CLOSE_KEY)), "push_mode": a.get("mode"),
        "shadow": isinstance(_id, str) and _id.startswith(SHADOW_CLAIM_PREFIX),
    }
    if "gg_like" in a:
        out["gg_like"] = a["gg_like"]
    return out


# ── the row ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _scan_forbidden(obj: Any, path: str = "") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            ks = str(k)
            if ks in LANE_RECEIPT_KEYS:
                raise SnapshotError(f"lane / order / receipt field {ks!r} at {path or '<root>'} never enters a "
                                    f"snapshot row (§4.4a: latency.jsonl only)")
            _scan_forbidden(v, f"{path}.{ks}" if path else ks)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            _scan_forbidden(v, f"{path}[{i}]")


def _check_block(name: str, block: Any) -> dict:
    if not isinstance(block, dict):
        raise SnapshotError(f"block {name!r} must be a dict of rc1 fields")
    for k, f in block.items():
        if not S.is_field(f):
            raise SnapshotError(f"{name}.{k} is not an rc1 field")
    return block


def row(alert: dict, blocks: Dict[str, dict], mode: str, rule_segment: Optional[str], *,
        captured_t: Any = None, times: Optional[dict] = None) -> dict:
    """One snapshot row. `alert` = `signal_of(...)`; `blocks` = {name: {field: rc1 field}} (market, gg, luk, execution,
    …); `rule_segment` = the hash read at capture. `mode="live"` raises `NotApproved`."""
    if mode == "live":
        raise NotApproved("live capture (signal_research_snapshots, HIS CALL #1) is not approved (2026-12-24)")
    if mode not in C.CAPTURE_MODES or mode != C.CAPTURE_MODE_BUILT:
        raise SnapshotError(f"unknown capture mode {mode!r}")
    if not isinstance(alert, dict) or not alert.get("event_id"):
        raise SnapshotError("alert must be a signal from signal_of")
    for k in NEVER_READ_KEYS:
        if k in alert:
            raise SnapshotError(f"alert key {k!r} is never read into a row")
    _scan_forbidden(alert)
    _scan_forbidden(blocks)
    for k, f in (blocks or {}).items():
        _check_block(k, f)
    if alert["strategy"] == "gajjala" and alert.get("break_on") is None:
        seg = C.SEGMENT_PRE_BODY_CLOSE                # §2.6: a GAJJALA row without `break_on` (Luk never writes it)
    else:
        if not isinstance(rule_segment, str) or not rule_segment:
            raise SnapshotError(f"a {alert['strategy']} row needs the rule_segment read at capture")
        seg = rule_segment
    t = {"bar_close_t": alert.get("bar_close_t"), "observed_t": alert.get("observed_t"),
         "published_t": alert.get("published_t"), "latest_closed_bar_t": None, "quote_t": None,
         "captured_t": SS.parse_ts(captured_t) if captured_t is not None else None}
    for k, v in (times or {}).items():
        if k not in t or k == "captured_t":
            raise SnapshotError(f"unknown time {k!r}")
        t[k] = SS.parse_ts(v) if v is not None else None
    P = alert.get("published_t")
    if P is not None:
        for k in ("latest_closed_bar_t", "quote_t"):
            if t[k] is not None and t[k] > SS.parse_ts(P):
                raise SnapshotError(f"times.{k} is after P: nothing later is a feature")
    src = COLLECTIONS[alert["strategy"]]

    def copied(name, v, as_of, why):
        return S.field(name, v, kind="copied", source=src, as_of=as_of, reason=None if v is not None else why)

    entry = {
        "trigger": copied("trigger", alert.get("trigger"), P, "invalid_stop"),
        "stop": copied("stop", alert.get("stop"), P, "invalid_stop"),
        "price_at_detection": copied("price_at_detection", alert.get("price_at_detection"), alert.get("observed_t"),
                                     "not_covered"),
    }
    out = {
        "_id": f"{C.RC_VERSION}|{alert['event_id']}|{mode}",
        "rc_version": C.RC_VERSION, "mode": mode, "event_id": alert["event_id"],
        "feed_candidate_id": S.field("feed_candidate_id", None, kind="copied", source="entry_feed", as_of=None,
                                     reason="feed_not_landed"),
        "source": {"collection": COLLECTIONS[alert["strategy"]], "id": alert["_id"]},
        "strategy": alert["strategy"], "symbol": alert.get("symbol"), "setup": alert.get("setup"),
        "side": alert.get("side"), "frame": alert.get("frame"), "D": alert.get("D"),
        "rule_segment": seg, "rule_segment_basis": "at_capture" if seg != C.SEGMENT_PRE_BODY_CLOSE else None,
        "break_on": alert.get("break_on"), "shadow": bool(alert.get("shadow")),
        "times": t, "entry": entry, "blocks": blocks or {},
    }
    out = S.clean(out)
    _scan_forbidden(out)
    return S.check_row(out)


__all__ = ["row", "signal_of", "is_signal", "event_id", "segment_hash", "constants_by_value", "bar_close_utc",
           "NotApproved", "SnapshotError", "ALLOWED_ALERT_KEYS", "LANE_RECEIPT_KEYS", "SEGMENT_SPECS", "STRATEGIES",
           "COLLECTIONS", "VOLATILE_PATHS"]
