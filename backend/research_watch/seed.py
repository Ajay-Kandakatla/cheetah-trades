"""🔬 Research Watch List: the shape of a private seed (build spec 2026-12-28 §3.3). Pure: it opens no file and no store.

The seed itself lives outside git and names tickers; nothing here does. It carries symbols, groups, ranks, flags, reasons and
notes, and the counts of our own probe: no vendor figure has a place in it, and `check` says so for any number it finds elsewhere.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, List

from . import store

FLAGS = {"discount_20": "20% or more under the stored analyst target that day",       # that day = the day of the pin's `origin`
         "weak_base": "weak revenue base that day"}
KINDS = ("cohort", "named", "theme")

_COUNTS = ("analyzed", "under15_adr6", "after_etf", "sales_pass", "score100", "discount_20")
_TOP = ("seed_id", "made_at", "origin", "groups", "pins")
_ORIGIN = ("scan_run_id", "scan_at")
_VERIFIED = ("at", "by", "note") + _COUNTS
_GROUP = ("key", "label", "kind", "order")
_PIN = ("group", "symbol", "rank", "flags", "reason", "asked", "listing_note")
_PLANNED = ("rank", "flags", "reason", "asked", "listing_note", "origin")              # what `plan` compares

_SEED_ID_RE = re.compile(r"[a-z0-9_]{1,40}")
_KEY_RE = re.compile(r"[a-z][a-z0-9_]{0,39}")
_SCAN_ID_RE = re.compile(r"[0-9a-f]{24}")
_DAY_RE = re.compile(r"\d{4}-\d\d-\d\d")
_MOMENT_RE = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?)Z")


# ───────────────────────────────────────────── small checks
def _whole(v: Any, least: int) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= least


def _words(v: Any, most: int) -> bool:
    return isinstance(v, str) and bool(v.strip()) and len(v) <= most


def _fits(rx, v: Any) -> bool:
    return isinstance(v, str) and rx.fullmatch(v) is not None


def _day(v: Any) -> bool:
    try:
        return _fits(_DAY_RE, v) and bool(date.fromisoformat(v))
    except ValueError:
        return False


def _moment(v: Any) -> bool:
    m = _MOMENT_RE.fullmatch(v) if isinstance(v, str) else None
    try:
        return bool(m and datetime.fromisoformat(m.group(1)))
    except ValueError:
        return False


def _keys(where: str, v: Any, want: tuple, bad: List[str], maybe: tuple = ()) -> bool:
    """True when `v` is an object. A missing key and an extra key are each one problem."""
    if not isinstance(v, dict):
        bad.append(f"{where}: not an object")
        return False
    bad += [f"{where}: missing key {k}" for k in want if k not in v]
    bad += [f"{where}: unknown key {k}" for k in sorted(map(str, set(v) - set(want) - set(maybe)))]
    return True


def _need(ok: bool, where: str, what: str, bad: List[str]) -> None:
    if not ok:
        bad.append(f"{where}: {what}")


# ───────────────────────────────────────────── check
def check(seed: Any) -> List[str]:
    """Every problem of a seed, each with its place; [] when it can be used. Never raises on a wrong shape."""
    bad: List[str] = []
    if not _keys("seed", seed, _TOP, bad, maybe=("verified",)):
        return bad
    if "seed_id" in seed:
        _need(_fits(_SEED_ID_RE, seed["seed_id"]), "seed_id", "not 1 to 40 of a-z, 0-9 and _", bad)
    if "made_at" in seed:
        _need(_day(seed["made_at"]), "made_at", "not a day like 2026-12-28", bad)
    if "origin" in seed and _keys("origin", seed["origin"], _ORIGIN, bad):
        o = seed["origin"]
        if "scan_run_id" in o:
            _need(_fits(_SCAN_ID_RE, o["scan_run_id"]), "origin.scan_run_id", "not 24 hex characters", bad)
        if "scan_at" in o:
            _need(_moment(o["scan_at"]), "origin.scan_at", "not a UTC time like 2026-12-28T16:45:00Z", bad)
    kinds = _check_groups(seed["groups"], bad) if "groups" in seed else {}
    if "pins" in seed:
        _check_pins(seed["pins"], kinds, bad)
    if "verified" in seed:
        _check_verified(seed, bad)
    return bad


def _check_groups(groups: Any, bad: List[str]) -> dict:
    """{key: kind} of the groups that can be used."""
    kinds: dict = {}
    if not isinstance(groups, list):
        bad.append("groups: not a list")
        return kinds
    orders: list = []
    for i, g in enumerate(groups):
        at = f"groups[{i}]"
        if not _keys(at, g, _GROUP, bad):
            continue
        key, order = g.get("key"), g.get("order")
        if "key" in g:
            _need(_fits(_KEY_RE, key), f"{at}.key", "not a lower-case key of up to 40 characters", bad)
        if "label" in g:
            _need(_words(g["label"], store.LABEL_MAX), f"{at}.label", f"not 1 to {store.LABEL_MAX} characters", bad)
        if "kind" in g:
            _need(g["kind"] in KINDS, f"{at}.kind", f"not one of {', '.join(KINDS)}", bad)
        if "order" in g:
            _need(_whole(order, 1), f"{at}.order", "not a whole number from 1", bad)
            _need(not _whole(order, 1) or order not in orders, f"{at}.order", "used twice", bad)
            orders.append(order)
        if _fits(_KEY_RE, key):
            _need(key not in kinds, f"{at}.key", "used twice", bad)
            kinds.setdefault(key, g.get("kind"))
    return kinds


def _check_pins(pins: Any, kinds: dict, bad: List[str]) -> None:
    if not isinstance(pins, list):
        bad.append("pins: not a list")
        return
    seen: set = set()
    for i, p in enumerate(pins):
        at = f"pins[{i}]"
        if not _keys(at, p, _PIN, bad):
            continue
        group, symbol = p.get("group"), p.get("symbol")
        known = isinstance(group, str) and group in kinds
        named = isinstance(symbol, str) and store.normalize(symbol) == symbol
        if "group" in p:
            _need(known, f"{at}.group", "not a group of this seed", bad)
        if "symbol" in p:
            _need(named, f"{at}.symbol", "not a ticker in its stored spelling", bad)
        if known and named:
            _need((group, symbol) not in seen, at, "the same name twice in one group", bad)
            seen.add((group, symbol))
        if "rank" in p:
            _need(p["rank"] is None or _whole(p["rank"], 1), f"{at}.rank", "not a whole number from 1, or null", bad)
        if "reason" in p:
            _need(_words(p["reason"], store.REASON_MAX), f"{at}.reason", f"not 1 to {store.REASON_MAX} characters", bad)
        for k, most in (("asked", store.LABEL_MAX), ("listing_note", store.NOTE_MAX)):
            if k in p:
                _need(p[k] is None or _words(p[k], most), f"{at}.{k}", f"not 1 to {most} characters, or null", bad)
        if "flags" in p:
            _check_flags(p["flags"], f"{at}.flags", known and kinds[group] == "cohort", bad)


def _check_flags(flags: Any, at: str, cohort: bool, bad: List[str]) -> None:
    if not isinstance(flags, list):
        bad.append(f"{at}: not a list")
        return
    good = [f for f in flags if isinstance(f, str) and f in FLAGS]
    _need(len(good) == len(flags), at, f"holds something other than {', '.join(FLAGS)}", bad)
    _need(len(set(good)) == len(good), at, "a flag twice", bad)
    _need(cohort or not flags, at, "only a pin of a cohort group can carry a flag", bad)


def _check_verified(seed: dict, bad: List[str]) -> None:
    v = seed["verified"]
    if not _keys("verified", v, _VERIFIED, bad):
        return
    if "at" in v:
        _need(_moment(v["at"]), "verified.at", "not a UTC time like 2026-12-28T16:45Z", bad)
    for k in ("by", "note"):
        if k in v:
            _need(_words(v[k], store.NOTE_MAX), f"verified.{k}", f"not 1 to {store.NOTE_MAX} characters", bad)
    for k in _COUNTS:
        if k in v:
            _need(_whole(v[k], 0), f"verified.{k}", "not a whole number from 0", bad)
    if bad:                                                     # the counts are held against the pins only when both can be read
        return
    chain = _COUNTS[:5]
    for a, b in zip(chain, chain[1:]):
        _need(v[a] >= v[b], f"verified.{b}", f"more than {a}", bad)
    cohort = {g["key"]: g["order"] for g in seed["groups"] if g["kind"] == "cohort"}
    first = min(cohort, key=cohort.get, default=None)
    pins = seed["pins"]
    found = {"sales_pass": len({p["symbol"] for p in pins if p["group"] in cohort}),
             "score100": sum(p["group"] == first for p in pins),
             "discount_20": sum("discount_20" in p["flags"] for p in pins)}
    for k, n in found.items():
        _need(v[k] == n, f"verified.{k}", f"says {v[k]}, the pins hold {n}", bad)


# ───────────────────────────────────────────── docs and plan
def docs(seed: dict, now: datetime) -> dict:
    """{"groups", "pins"}: the whole documents of a clean seed. `origin` is on the pins of cohort groups only: the other two
    kinds did not come from that scan. `verified` stays out of the store."""
    bad = check(seed)
    if bad:
        raise ValueError(f"the seed has {len(bad)} problems, the first: {bad[0]}")
    at, by = store.as_utc(now), f"import:{seed['seed_id']}"
    cohort = {g["key"] for g in seed["groups"] if g["kind"] == "cohort"}
    origin = dict(seed["origin"], seed_id=seed["seed_id"])
    return {"groups": [store.new_group(g["key"], g["label"], kind=g["kind"], order=g["order"], now=at, by=by) for g in seed["groups"]],
            "pins": [store.new_pin(p["group"], p["symbol"], reason=p["reason"], now=at, by=by, rank=p["rank"], asked=p["asked"],
                                   listing_note=p["listing_note"], flags=p["flags"],
                                   origin=dict(origin) if p["group"] in cohort else None) for p in seed["pins"]]}


def undo_by(seed_id: str) -> str:
    """The `by` that an undo of this seed's import leaves in a pin's `history`."""
    return f"import-undo:{seed_id}"


def plan(seed: dict, existing: dict) -> dict:
    """What an import of this seed would find, as lists of `_id`: nothing is changed here. `existing` = {"groups", "pins"} as
    whole documents, `history` included. An archived pin is `restorable` only when its last `history` entry is by the undo of
    this very seed; every other archived pin is the owner's to bring back."""
    want = docs(seed, datetime.min)                             # the times are not compared
    have = {p["_id"]: p for p in existing["pins"]}
    out: dict = {k: [] for k in ("add", "same", "differs", "restorable", "archived_by_owner")}
    for pin in want["pins"]:
        old = have.get(pin["_id"])
        if old is None:
            state = "add"
        elif old["status"] != "active":
            last = (old.get("history") or [{}])[-1]
            state = "restorable" if last.get("by") == undo_by(seed["seed_id"]) else "archived_by_owner"
        else:
            state = "same" if all(old.get(k) == pin[k] for k in _PLANNED) else "differs"
        out[state].append(pin["_id"])
    groups = {g["_id"] for g in existing["groups"]}
    out["groups_add"] = [g["_id"] for g in want["groups"] if g["_id"] not in groups]
    return out
