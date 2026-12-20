"""📅 Long Term — Pankaj's CURRENT zones, read from his own app ZonesTrader (2026-12-20).

Ajay 2026-12-20, verbatim: "match pankaj's new zones please from his app" · "this is his website"
(https://zonestrader.com).

The ONE reader of his current zones (spec pankaj_zones §3.2). Pure: no network, no Mongo. The 2026-11-12 seed
(`seed.py`) stays FROZEN — it is the saved list and the forward study's cohort; this module reads it only for the
cohort, the Agg pair and the saved order. The zones file `data/seed_2026_12_20_zonestrader.json` is written only by
`import_zonestrader` through `dumps(build_seed(...))` and pinned by sha256 (`C.ZT_SEED_SHA256`).

Agg: ZonesTrader publishes C1, C2, C3 only. The 11-12 sheet's Agg pair is carried at read time per
`C.PANKAJ_AGG_MODE` ("keep_unchanged" | "keep_cohort" | "drop") — HIS CALL.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Optional

from . import constants as C
from . import seed as SD


class ZtSeedChanged(SD.SeedChanged):
    """The ZonesTrader zones file (or the capture / mode it was built from) is not usable."""


ZONE_KEYS = ("C1", "C2", "C3")                      # what ZonesTrader publishes (CL1–CU1 …). Agg is NOT one of them.
INPUT_ZONE_KEYS = {"c1": "C1", "c2": "C2", "c3": "C3"}
ASSETS = ("stock", "etf")
AGG_MODES = ("keep_unchanged", "keep_cohort", "drop")
PUSH_SCOPES = ("cohort", "all")
SCHEMA = 1
AGG_KEY = "Agg"

_SHAPE = re.compile(r"^[A-Z][A-Z0-9\-]{0,9}$")
_PRICE_KEY = re.compile(r"^price(_\d+)?$")
_REQUIRED = ("symbol", "tier", "zt_score", "c1", "c2", "c3", "asset")
_OPTIONAL = ("status_his", "changed", "ytd_high")
_KNOWN_TIERS = ("A", "B", "C")
_ZT_RANGE = (0.0, 10.0)
_SEED_ROW_KEYS = ("sym", "sheet_symbol", "asset", "tier", "zt", "zones", "at_capture")
_TOP_KEYS = ("schema", "source", "source_url", "read_on", "prices_as_of", "etf_zones_updated", "label",
             "capture_source", "capture_sha256", "zone_keys", "counts", "order_reports", "notes", "rows")


# ── small checks ──
def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def house_symbol(his) -> str:
    """strip, upper, "." -> "-"; must match ^[A-Z][A-Z0-9\\-]{0,9}$ else ValueError."""
    if not isinstance(his, str) or not his.strip():
        raise ValueError(f"symbol {his!r} is not a non-empty string")
    sym = his.strip().upper().replace(".", "-")
    if not _SHAPE.match(sym):
        raise ValueError(f"symbol {his!r} -> {sym!r} is not a house symbol")
    return sym


def _zone_error(name, zk, pair) -> Optional[str]:
    """None when `pair` is None or a valid (lo, hi); else the error text."""
    if pair is None:
        return None
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        return f"{name}: {zk} {pair!r} is not a 2-item list"
    for v in pair:
        if not _is_num(v) or float(v) <= 0:
            return f"{name}: {zk} {list(pair)!r} is not two finite numbers > 0"
    if float(pair[0]) >= float(pair[1]):
        return f"{name}: {zk} low {pair[0]:g} is not under high {pair[1]:g}"
    return None


def _tier_error(name, tier) -> Optional[str]:
    if tier is None:
        return None
    if not isinstance(tier, str) or not (1 <= len(tier) <= 3):
        return f"{name}: tier {tier!r} is not a 1–3 character string"
    return None


def _zt_error(name, zt) -> Optional[str]:
    if zt is None:
        return None
    if not _is_num(zt):
        return f"{name}: ZT {zt!r} is not a finite number"
    return None


def _label_error(doc) -> Optional[str]:
    if "label" not in doc:
        return None
    lab = doc["label"]
    if not isinstance(lab, str) or not lab.strip():
        return f"label {lab!r} is not a non-empty string"
    return None


def _non_finite(o, path="") -> Optional[str]:
    if isinstance(o, float) and not math.isfinite(o):
        return f"a NaN / Infinity value at {path or '/'}"
    if isinstance(o, dict):
        for k, v in o.items():
            bad = _non_finite(v, f"{path}/{k}")
            if bad:
                return bad
    elif isinstance(o, (list, tuple)):
        for i, v in enumerate(o):
            bad = _non_finite(v, f"{path}/{i}")
            if bad:
                return bad
    return None


def _edge(v) -> float:
    return float(v)


def _pair_text(pair) -> str:
    return f"{float(pair[0]):g}–{float(pair[1]):g}"


# ── the step-down check (ONE function: validate_capture AND load) ──
def order_reports(rows) -> list:
    """Zones present in C1, C2, C3 order must step down without overlap: next.hi <= prev.lo.
    Over seed-form rows ({"sym", "zones": {"C1": [lo, hi] | None, …}}). REPORTED, never fixed."""
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        zones = row.get("zones") or {}
        prev_key, prev = None, None
        for zk in ZONE_KEYS:
            pair = zones.get(zk)
            if pair is None:
                continue
            if prev is not None and float(pair[1]) > float(prev[0]):
                out.append({"sym": row.get("sym"), "upper": prev_key, "lower": zk,
                            "text": (f"{row.get('sym')}: {zk} {_pair_text(pair)} is not below "
                                     f"{prev_key} {_pair_text(prev)}")})
            prev_key, prev = zk, pair
    return out


# ── capture -> seed-form rows ──
def validate_capture(doc) -> dict:
    """{"rows": [seed-form rows], "errors": [str], "order": [dict], "notes": [str], "label": str|None}.
    Input contract: {"source": str?, "label": str?, "rows": [...]}; each row symbol, tier, zt_score, c1, c2, c3,
    asset required; status_his, changed, ytd_high and one price key (price or price_<digits>) optional."""
    out = {"rows": [], "errors": [], "order": [], "notes": [], "label": None}
    errors, notes = out["errors"], out["notes"]
    if not isinstance(doc, dict):
        errors.append("the capture is not an object")
        return out
    bad = _non_finite(doc)
    if bad:
        errors.append(bad)
    lab_err = _label_error(doc)
    if lab_err:
        errors.append(lab_err)
    elif isinstance(doc.get("label"), str):
        out["label"] = doc["label"].strip()
    for k in doc:
        if k not in ("source", "label", "rows"):
            notes.append(f"unknown top-level key {k!r} dropped")
    rows_in = doc.get("rows")
    if not isinstance(rows_in, list) or not rows_in:
        errors.append("rows is not a non-empty list")
        return out
    seen = {}
    for i, r in enumerate(rows_in):
        where = f"row {i}"
        if not isinstance(r, dict):
            errors.append(f"{where} is not an object")
            continue
        missing = [k for k in _REQUIRED if k not in r]
        if missing:
            errors.append(f"{where} ({r.get('symbol')!r}) lacks {', '.join(missing)}")
            continue
        his = r["symbol"]
        try:
            sym = house_symbol(his)
        except ValueError as exc:
            errors.append(f"{where}: {exc}")
            continue
        if sym in seen:
            errors.append(f"{where}: duplicate symbol {sym} (also row {seen[sym]})")
            continue
        seen[sym] = i
        row_errs = []
        if r["asset"] not in ASSETS:
            row_errs.append(f"{sym}: asset {r['asset']!r} is not one of {', '.join(ASSETS)}")
        e = _tier_error(sym, r["tier"])
        if e:
            row_errs.append(e)
        e = _zt_error(sym, r["zt_score"])
        if e:
            row_errs.append(e)
        zones = {}
        for ik, zk in INPUT_ZONE_KEYS.items():
            e = _zone_error(sym, zk, r[ik])
            if e:
                row_errs.append(e)
                continue
            zones[zk] = None if r[ik] is None else [_edge(r[ik][0]), _edge(r[ik][1])]
        if row_errs:
            errors.extend(row_errs)
            continue
        at = {}
        price_key = None
        for k in r:
            if k in _REQUIRED:
                continue
            if _PRICE_KEY.match(k) and price_key is None:
                price_key = k
                at["price"] = r[k]
            elif k == "status_his":
                at["status"] = r[k]
            elif k in ("changed", "ytd_high"):
                at[k] = r[k]
            else:
                notes.append(f"{sym}: unknown key {k!r} dropped")
        tier, zt = r["tier"], r["zt_score"]
        if tier is not None and tier not in _KNOWN_TIERS:
            notes.append(f"{sym}: tier {tier!r} is outside {' / '.join(_KNOWN_TIERS)}")
        if (tier is None) != (zt is None):
            notes.append(f"{sym}: tier without ZT" if zt is None else f"{sym}: ZT without tier")
        if zt is not None and not (_ZT_RANGE[0] <= float(zt) <= _ZT_RANGE[1]):
            notes.append(f"{sym}: ZT {float(zt):g} is outside {_ZT_RANGE[0]:g}–{_ZT_RANGE[1]:g}")
        above = None
        for zk in ZONE_KEYS:
            if zones.get(zk) is not None:
                if above is not None and zones.get(above) is None:
                    notes.append(f"{sym}: {zk} listed without {above}")
                    break
            above = zk
        row = {"sym": sym}
        if his.strip() != sym:
            row["sheet_symbol"] = his.strip()
        row.update({"asset": r["asset"], "tier": tier, "zt": None if zt is None else float(zt),
                    "zones": {zk: zones[zk] for zk in ZONE_KEYS}, "at_capture": at})
        out["rows"].append(row)
    out["order"] = order_reports(out["rows"])
    return out


def _iso_date(v, what) -> str:
    try:
        return _dt.date.fromisoformat(str(v)).isoformat()
    except Exception as exc:                                        # noqa: BLE001
        raise ZtSeedChanged(f"{what} {v!r} is not an ISO date") from exc


def build_seed(doc, *, read_on, source_url=None, prices_as_of=None, etf_zones_updated=None,
               capture_sha256=None, accept_out_of_order=False) -> dict:
    """The zones-file document. Raises ZtSeedChanged on any validation error, and on an order report unless
    accept_out_of_order (then written exactly as published and listed in order_reports)."""
    v = validate_capture(doc)
    if v["errors"]:
        raise ZtSeedChanged("capture refused: " + "; ".join(v["errors"]))
    if v["order"] and not accept_out_of_order:
        raise ZtSeedChanged("out of order: " + "; ".join(o["text"] for o in v["order"]))
    rows_ = v["rows"]
    n_etf = sum(1 for r in rows_ if r["asset"] == "etf")
    n_with = sum(1 for r in rows_ if any(p is not None for p in r["zones"].values()))
    src = doc.get("source")
    return {
        "schema": SCHEMA,
        "source": f"{C.ZT_SOURCE_NAME} — Pankaj's app, Long Term page",
        "source_url": source_url if source_url is not None else C.ZT_SOURCE_URL,
        "read_on": _iso_date(read_on, "read_on"),
        "prices_as_of": prices_as_of,
        "etf_zones_updated": None if etf_zones_updated is None else _iso_date(etf_zones_updated, "etf_zones_updated"),
        "label": v["label"],
        "capture_source": src if isinstance(src, str) else None,
        "capture_sha256": capture_sha256,
        "zone_keys": list(ZONE_KEYS),
        "counts": {"rows": len(rows_), "stocks": len(rows_) - n_etf, "etfs": n_etf,
                   "with_zones": n_with, "no_zones": len(rows_) - n_with},
        "order_reports": v["order"],
        "notes": v["notes"],
        "rows": rows_,
    }


def dumps(seed_doc) -> bytes:
    return (json.dumps(seed_doc, indent=1, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


# ── load (strict, one exception type) ──
def _refuse_nan(token):
    raise ZtSeedChanged(f"zones file is not strict JSON: {token} literal")


def _check_seed_row(i, row, seen) -> None:
    if not isinstance(row, dict):
        raise ZtSeedChanged(f"zones file row {i} is not an object")
    for k in row:
        if k not in _SEED_ROW_KEYS:
            raise ZtSeedChanged(f"zones file row {i} carries an unknown key {k!r}")
    sym = row.get("sym")
    try:
        house = house_symbol(sym)
    except ValueError as exc:
        raise ZtSeedChanged(f"zones file row {i}: {exc}") from exc
    if house != sym:
        raise ZtSeedChanged(f"zones file row {i}: {sym!r} is not in house form")
    if sym in seen:
        raise ZtSeedChanged(f"zones file: duplicate sym {sym}")
    seen.add(sym)
    if "sheet_symbol" in row:
        his = row["sheet_symbol"]
        try:
            ok = house_symbol(his) == sym
        except ValueError:
            ok = False
        if not ok:
            raise ZtSeedChanged(f"zones file: {sym} sheet_symbol {his!r} is not the same name")
    if row.get("asset") not in ASSETS:
        raise ZtSeedChanged(f"zones file: {sym} asset {row.get('asset')!r} is not one of {', '.join(ASSETS)}")
    for e in (_tier_error(sym, row.get("tier")), _zt_error(sym, row.get("zt"))):
        if e:
            raise ZtSeedChanged(f"zones file: {e}")
    zones = row.get("zones")
    if not isinstance(zones, dict):
        raise ZtSeedChanged(f"zones file: {sym} zones is not an object")
    for zk, pair in zones.items():
        if zk not in ZONE_KEYS:
            raise ZtSeedChanged(f"zones file: {sym} carries zone {zk!r}, not one of {', '.join(ZONE_KEYS)}")
        e = _zone_error(sym, zk, pair)
        if e:
            raise ZtSeedChanged(f"zones file: {e}")
    if "at_capture" in row and not isinstance(row["at_capture"], dict):
        raise ZtSeedChanged(f"zones file: {sym} at_capture is not an object")


def load(path=None, *, sha: Optional[str] = "default") -> dict:
    """Parse the zones file strictly; sha256 must equal C.ZT_SEED_SHA256 (sha=None skips the sha check — tests of
    the strict parse only). EVERY fault raises ZtSeedChanged."""
    p = Path(path) if path is not None else C.ZT_SEED_FILE
    try:
        raw = p.read_bytes()
    except Exception as exc:                                        # noqa: BLE001
        raise ZtSeedChanged(f"zones file unreadable: {exc}") from exc
    want = C.ZT_SEED_SHA256 if sha == "default" else sha
    if want is not None:
        got = hashlib.sha256(raw).hexdigest()
        if got != want:
            raise ZtSeedChanged(f"zones file sha256 {got[:12]} is not the pinned {str(want)[:12]}")
    try:
        data = json.loads(raw.decode("utf-8"), parse_constant=_refuse_nan)
    except ZtSeedChanged:
        raise
    except Exception as exc:                                        # noqa: BLE001
        raise ZtSeedChanged(f"zones file unreadable: {exc}") from exc
    if not isinstance(data, dict):
        raise ZtSeedChanged("zones file is not an object")
    if data.get("schema") != SCHEMA or isinstance(data.get("schema"), bool):
        raise ZtSeedChanged(f"zones file schema {data.get('schema')!r} is not {SCHEMA}")
    lab = data.get("label")
    if lab is not None and (not isinstance(lab, str) or not lab.strip()):
        raise ZtSeedChanged(f"zones file label {lab!r} is not None or a non-empty string")
    rows_ = data.get("rows")
    if not isinstance(rows_, list) or not rows_:
        raise ZtSeedChanged("zones file has no rows")
    seen: set = set()
    for i, row in enumerate(rows_):
        _check_seed_row(i, row, seen)
    listed = data.get("order_reports")
    if not isinstance(listed, list) or listed != order_reports(rows_):
        raise ZtSeedChanged("zones file order_reports do not match its rows")
    return data


# ── readers ──
def rows(zt) -> list:
    """File order = his listing order at capture."""
    return list((zt or {}).get("rows") or [])


def _mode() -> str:
    m = C.PANKAJ_AGG_MODE
    if m not in AGG_MODES:
        raise ZtSeedChanged(f"PANKAJ_AGG_MODE {m!r} is not one of {', '.join(AGG_MODES)}")
    return m


def _scope() -> str:
    s = C.ZONE_PUSH_SCOPE
    if s not in PUSH_SCOPES:
        raise ZtSeedChanged(f"ZONE_PUSH_SCOPE {s!r} is not one of {', '.join(PUSH_SCOPES)}")
    return s


def _pair(p) -> tuple:
    if p is None:
        return (None, None)
    p = list(p) + [None, None]
    return (p[0], p[1])


def _agg_carried(mode, old, zones) -> tuple:
    """The 11-12 Agg pair carried for a cohort name, else (None, None)."""
    if old is None:
        return (None, None)
    agg = _pair(old["zones"].get(AGG_KEY))
    if mode == "keep_cohort":
        return agg
    same = all(_pair(old["zones"].get(zk)) == zones[zk] for zk in ZONE_KEYS)
    return agg if same else (None, None)


def zone_entries(zt=None, seed=None) -> dict:
    """SYM -> {"sym","sheet_symbol","tier","zt","asset","cohort","zones"} in DISPLAY order (a superset of
    seed.pankaj_entries' shape). zones = C1..C3 as ZonesTrader lists them, plus the 11-12 Agg per the mode
    (the key is absent under "drop"). at_capture is never returned."""
    mode = _mode()
    zt = zt if zt is not None else load()
    seed = seed if seed is not None else SD.load()
    cohort = SD.pankaj_entries(seed)
    seed_idx = {s: i for i, s in enumerate(cohort)}
    built = []
    for i, row in enumerate(rows(zt)):
        sym = row["sym"]
        zones_in = row.get("zones") or {}
        zones = {zk: (None, None) if zones_in.get(zk) is None
                 else (float(zones_in[zk][0]), float(zones_in[zk][1])) for zk in ZONE_KEYS}
        old = cohort.get(sym)
        out_zones = {} if mode == "drop" else {AGG_KEY: _agg_carried(mode, old, zones)}
        out_zones.update(zones)
        zt_v = row.get("zt")
        ent = {"sym": sym, "sheet_symbol": str(row.get("sheet_symbol") or sym), "tier": row.get("tier"),
               "zt": zt_v, "asset": row.get("asset"), "cohort": old is not None, "zones": out_zones}
        if row.get("asset") == "etf":
            group = 2
        elif _is_num(zt_v):
            group = 0
        else:
            group = 1
        key = (group, -float(zt_v) if _is_num(zt_v) else 0.0, 0 if old is not None else 1,
               seed_idx[sym] if old is not None else i)
        built.append((key, sym, ent))
    built.sort(key=lambda t: t[0])
    return {sym: ent for _, sym, ent in built}


def zone_order(seed=None) -> tuple:
    """seed.zone_order filtered: ("Agg","C1","C2","C3") | ("C1","C2","C3") under "drop"."""
    mode = _mode()
    seed = seed if seed is not None else SD.load()
    base = SD.zone_order(seed) or ((AGG_KEY,) + ZONE_KEYS)
    return tuple(k for k in base if k in ZONE_KEYS or (k == AGG_KEY and mode != "drop"))


def current(seed=None, zt=None) -> tuple:
    """(pk, order) — what every current-zone caller uses."""
    _mode()
    _scope()
    seed = seed if seed is not None else SD.load()
    return zone_entries(zt, seed), zone_order(seed)


def agg_dropped(seed=None, zt=None) -> list:
    """Saved 🧭 names (seed order) whose 11-12 Agg is NOT carried under the current mode (["NVDA"] today)."""
    seed = seed if seed is not None else SD.load()
    pk = zone_entries(zt, seed)
    out = []
    for sym, old in SD.pankaj_entries(seed).items():
        agg = _pair(old["zones"].get(AGG_KEY))
        if agg == (None, None):
            continue
        now = (pk.get(sym) or {}).get("zones", {}).get(AGG_KEY, (None, None))
        if tuple(now) != agg:
            out.append(sym)
    return out


def chips(seed, pk) -> dict:
    """seed.chips(seed) + PANKAJ_KEY appended on every listed name; a new name -> [PANKAJ_KEY], display order."""
    out = {s: list(v) for s, v in SD.chips(seed).items()}
    for sym in pk or {}:
        keys = out.setdefault(sym, [])
        if C.PANKAJ_KEY not in keys:
            keys.append(C.PANKAJ_KEY)
    return out


def row_names(seed, pk) -> list:
    """Every row the tab draws."""
    return list(chips(seed, pk))


def push_symbols(seed, pk) -> frozenset:
    """"cohort": the 🧭 names saved on SAVED_ON that he still lists · "all": every listed name."""
    scope = _scope()
    if scope == "all":
        return frozenset(pk or {})
    return frozenset(set(SD.pankaj_entries(seed)) & set(pk or {}))


def zones_id() -> str:
    return f"{C.ZT_SEED_FILE.name}:{C.ZT_SEED_SHA256[:12]}:{C.PANKAJ_AGG_MODE}"
