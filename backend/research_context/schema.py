"""Research context field shape (spec 2026-12-24 §2.1, §2.7). PURE: no I/O.

Every field is ONE object, never a bare number:
    {value, state: ok|null, kind, reason, source, as_of, inputs, def: "<field>@rc1"}

  * `value` None → `state: "null"` and a `reason` from `C.NULL_REASONS` (any other word raises).
  * NaN / infinity never reach a row: a non-finite top-level value becomes null with the caller's listed reason (no
    reason → raises; this module never invents one). A non-finite number nested in a dict / list value or in `inputs`
    becomes None.
  * A yes/no flag is `value: True | False | None`. None = unknown, NEVER false.
  * `kind: "subjective"` → value always None, reason `subjective_not_measured`.
  * A valued field may carry a free-text `reason` (why a flag is true / false), but never a null reason.

`check_row` refuses anything that could turn the research context into a score (§2.7): a cut, a kept / dropped word, a
verdict word or a count of true flags, at any depth. `field` runs it on every object it builds.
"""
from __future__ import annotations

import math
import re
from datetime import date, datetime
from typing import Any, Optional

from research_context import constants as C

_DEF_RE = re.compile(r"^rc[0-9]+$")

# §2.7 — keys a row may never carry, at any depth (a cut value, a verdict, a count of true flags, a score).
FORBIDDEN_KEYS = frozenset({
    "cut", "cut_value", "cutoff", "kept", "keep", "verdict", "verdict_word", "score", "grade",
    "rank_score", "n_true", "true_count", "count_true", "flags_true", "n_flags_true", "good_flags", "n_good",
})
# Strings under these keys are identities (a ticker such as PAYS or EDGE is real), never study words.
IDENTITY_KEYS = frozenset({
    "symbol", "sym", "ticker", "etf", "bench", "benchmark", "peers", "members", "names", "event_id", "id", "_id",
    "feed_candidate_id", "sector", "industry", "group",
})
_KEEP_DROP = frozenset(w.lower() for w in C.KEEP_DROP_WORDS)
_VERDICTS = frozenset(C.VERDICT_WORDS) | frozenset(w.replace(" ", "_") for w in C.VERDICT_WORDS)


class SchemaError(ValueError):
    """A field or row that breaks the rc1 shape."""


class ScoreLeak(SchemaError):
    """A row that carries a cut, a kept / dropped word, a verdict word or a true-flag count (§2.7)."""


def _finite(x: Any) -> bool:
    return not (isinstance(x, float) and not math.isfinite(x))


def clean(x: Any) -> Any:
    """JSON-safe copy: numpy scalars → Python, non-finite floats → None, tuples → lists, nested."""
    if x is None or isinstance(x, (bool, str)):
        return x
    if type(x).__module__.startswith("numpy") and hasattr(x, "tolist"):
        return clean(x.tolist())                  # scalar → Python scalar, array → list
    if isinstance(x, datetime) and x != x:       # pandas NaT
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, datetime):
        return x.isoformat()
    if isinstance(x, date):
        return x.isoformat()
    raise SchemaError(f"value of type {type(x).__name__} is not storable")


def _as_of(v: Any) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, bool):
        raise SchemaError("as_of cannot be a bool")
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, str) and v.strip():
        return v.strip()
    raise SchemaError(f"as_of must be None, an ISO string, a date or a datetime, not {v!r}")


def check_reason(reason: Optional[str]) -> str:
    """The reason itself if it is one of `C.NULL_REASONS`; else raises."""
    if reason not in C.NULL_REASONS:
        raise SchemaError(f"unlisted null reason {reason!r}")
    return reason


def _key_forbidden(key: str) -> bool:
    k = key.strip().lower()
    return k in FORBIDDEN_KEYS or k.rsplit(".", 1)[-1] in FORBIDDEN_KEYS


def check_row(obj: Any, _path: str = "", _key: str = "") -> Any:
    """Raises `ScoreLeak` when `obj` (a field, a block or a whole row) carries a cut, a kept / dropped word, a verdict
    word or a count of true flags, at any depth (§2.7). A key is refused whole or by its last dotted part
    (`x.score`); strings under `IDENTITY_KEYS` (tickers) are not word-checked. Returns `obj` unchanged."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            ks = str(k)
            if _key_forbidden(ks):
                raise ScoreLeak(f"forbidden key {ks!r} at {_path or '<root>'}")
            check_row(v, f"{_path}.{ks}" if _path else ks, ks)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            check_row(v, f"{_path}[{i}]", _key)
    elif isinstance(obj, str) and _key.strip().lower() not in IDENTITY_KEYS:
        s = obj.strip()
        if s.lower() in _KEEP_DROP:
            raise ScoreLeak(f"kept / dropped word {s!r} at {_path or '<root>'}")
        if s.upper() == s and s in _VERDICTS:
            raise ScoreLeak(f"verdict word {s!r} at {_path or '<root>'}")
    return obj


def field(name: str, value: Any, *, kind: str, source: str, as_of: Any, inputs: Optional[dict] = None,
          reason: Optional[str] = None, def_version: str = C.RC_VERSION) -> dict:
    """One rc1 field object (§2.1). Raises `SchemaError` on an unlisted null reason, an unknown kind, an empty source
    or name, a subjective field with a value, a valued field with a null reason, or a non-finite value without a
    reason. `def_version` bumps this field's own definition only (§2: "a changed definition bumps that field only")."""
    if not isinstance(name, str) or not name.strip():
        raise SchemaError("field name must be a non-empty string")
    if _key_forbidden(name):
        raise ScoreLeak(f"forbidden field name {name!r}")
    if kind not in C.KINDS:
        raise SchemaError(f"unknown kind {kind!r}")
    if not isinstance(source, str) or not source.strip():
        raise SchemaError(f"{name}: source must be a non-empty string")
    if not isinstance(def_version, str) or not _DEF_RE.match(def_version):
        raise SchemaError(f"{name}: def_version must look like 'rc1', not {def_version!r}")
    if inputs is not None and not isinstance(inputs, dict):
        raise SchemaError(f"{name}: inputs must be a dict")

    if kind == "subjective":
        if value is not None:
            raise SchemaError(f"{name}: a subjective field never carries a value")
        if reason not in (None, "subjective_not_measured"):
            raise SchemaError(f"{name}: a subjective field's reason is subjective_not_measured")
        reason = "subjective_not_measured"

    v = clean(value)
    if value is not None and v is None:          # a non-finite number (or a numpy NaN) at the top level
        if reason is None:
            raise SchemaError(f"{name}: non-finite value needs a listed null reason")
    if v is None:
        state = "null"
        check_reason(reason)
    else:
        state = "ok"
        if reason is not None:
            if not isinstance(reason, str) or not reason.strip():
                raise SchemaError(f"{name}: reason must be a non-empty string or None")
            if reason in C.NULL_REASONS:
                raise SchemaError(f"{name}: a valued field cannot carry the null reason {reason!r}")
    out = {
        "value": v,
        "state": state,
        "kind": kind,
        "reason": reason,
        "source": source.strip(),
        "as_of": _as_of(as_of),
        "inputs": clean(inputs or {}),
        "def": f"{name.strip()}@{def_version}",
    }
    return check_row(out)


def is_field(obj: Any) -> bool:
    """True for an object `field` could have built (the eight keys, a known state and kind, a `def` string)."""
    return (isinstance(obj, dict)
            and set(obj) == {"value", "state", "kind", "reason", "source", "as_of", "inputs", "def"}
            and obj["state"] in C.STATES and obj["kind"] in C.KINDS and isinstance(obj["def"], str)
            and (obj["state"] == "ok") == (obj["value"] is not None)
            and (obj["state"] == "ok" or obj["reason"] in C.NULL_REASONS))
