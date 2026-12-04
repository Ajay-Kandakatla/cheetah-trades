"""🧾 News FUD check reports — the store, the two read payloads and the stdin CLI (Ajay 2026-12-04).

Ajay 2026-12-04 03:30 ET, verbatim: "Push this to our app and share the link with me on the app.. I wanna check it
out the new time to time on the app".

One Mongo document per run in `news_fud_reports` (claims EMBEDDED), written ONLY by this module's CLI:

    python -m chart_maps.news_fud ingest --run-id <id> [--written-at <ISO-8601 with offset>] [--replace]   (bundle on stdin)
    python -m chart_maps.news_fud list

Read by the two GET routes in chart_maps/api.py (the primary owner's by default — `READERS`, HIS CALL). The report
is stored as the run wrote it: the app changes no word and no number, computes nothing, gates nothing, pushes
nothing, trades nothing. Every CLI outcome that reaches `main`'s own code prints exactly ONE JSON line on stdout.

Spec: scratchpad newsfud_app/spec.md §3.1. Docs: docs/chart_maps/news_fud_2026_12_04.md.
Module-top imports are stdlib only; Python 3.9 compatible (the host venv) — the written time is built BY HAND, never
through the version-dependent ISO parser of the datetime module.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import re
import sys
import time
from datetime import date as _date
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

log = logging.getLogger("chart_maps.news_fud")

COLLECTION = "news_fud_reports"
SCHEMA = 1
# Every pattern below is used with .fullmatch() ONLY — "$" lets a trailing newline through and "\d" takes
# full-width digits (critique C8).
RUN_ID_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-[a-z0-9]+)*")       # 2026-12-03 · 2026-12-04-preopen
RUN_ID_MAX_LEN = 48
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
CLAIM_ID_RE = re.compile(r"[a-z][a-z0-9_-]{0,15}")                           # c1 … c8
SYMBOL_RE = re.compile(r"[A-Z][A-Z0-9.\-]{0,9}")                             # == desk_doc.py:56
WRITTEN_AT_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})[T ]([0-9]{2}):([0-9]{2})"
                           r"(?::([0-9]{2})(?:\.[0-9]{1,9})?)?(Z|[+-][0-9]{2}:?[0-9]{2})")
UNLABELLED = "UNLABELLED"                                                    # == desk_doc.py:79
# ── STORE BOUNDS, NOT SIGNAL THRESHOLDS (MINE) ──
MAX_CLAIM_BYTES = 250_000            # == desk_doc.MAX_DOC (desk_doc.py:14)
MAX_REPORT_BYTES = 4 * 1024 * 1024   # a quarter of Mongo's 16 MiB document cap; a real report is ~0.2 MB
MAX_STDIN_BYTES = 2 * MAX_REPORT_BYTES
MAX_TITLE_CHARS = 300                # longer → cut with TRIM_MARK and noted, never refused (critique C6)
MAX_LABEL_CHARS = 60                 # label / verdict; same rule
MAX_DEPTH = 8                        # nesting bound for the two free-form parts (volume rows, gg)
TRIM_MARK = "…"
CUT_NOTE = "\n\n(cut: the full text is in the report file)"
DAY_MD_KEYS = ("preamble_md", "answer_md", "mstr_md", "dropped_md", "caveats_md")
BODY_MD_KEYS = ("answer_md", "mstr_md", "dropped_md", "caveats_md")
VOLUME_KEYS = ("asof", "last_bar_cutoff", "base_days", "prior3_days", "rows",
               "intro_md", "legend_md", "groups_md", "per_stock_md")
VOLUME_MD_KEYS = ("intro_md", "legend_md", "groups_md", "per_stock_md")
VOL_SCALAR_KEYS = ("symbol", "group", "word", "prev_chg_pct", "prev_rvol", "prev_last_hour_x", "prev_ah_x",
                   "ah_chg_pct", "today_pm_x", "today_so_far_x", "today_chg_pct")   # common to all three real shapes
CLAIM_KEYS = ("id", "order", "title", "label", "verdict", "md", "exposed", "cut")
EXPOSED_KEYS = ("symbol", "direction", "mechanism")
LIST_KEYS = ("run_id", "date", "title", "label_counts", "n_claims",
             "written_at_iso", "written_at_label", "ingested_at_iso", "ingested_at_label")
ET = ZoneInfo("America/New_York")
READERS_OWNER = "owner"              # the primary owner only — anyone else gets the stealth 404
READERS_TAB = "tab"                  # every signed-in user who has the 📰 News tab
READERS = READERS_OWNER              # HIS CALL (spec §7.1) — built to the narrow reading (critique C7)
EXIT_OK, EXIT_INVALID, EXIT_STORE, EXIT_EXISTS = 0, 2, 3, 4
STORE_DOWN = "report store unavailable"
NOT_FOUND = "report not found"
EMPTY_REPORT = "no claim and no section — the converter matched nothing"
EXISTS = "run id already loaded — pass --replace to overwrite it"
WRITTEN_AT_MISSING = "written_at is required (ISO-8601 with an offset): pass --written-at or put it in the bundle"
NOTE = ("Each report is one run of the News FUD check — a Claude workflow outside the app that checks market "
        "claims against primary sources and the big financial press. It is loaded here as it was written; the app "
        "changes no word and no number in it. The labels (FUD … REAL) are that check's own reading. The volume "
        "ratios are each stock's volume against its own average for the same window, from the run; the rising / "
        "declining word is the check's own rule. The written time is when the report file was last saved. Nothing "
        "here is measured to predict, and nothing here gates a scan, pushes a phone, sizes a position or enters a "
        "lane. Not advice.")

_SOURCE_MAX_CHARS = 40               # written_at_source is cut to this many characters (spec §3.1 ingest)
_DAY_KNOWN = ("date", "title", "volume", "gg", "report_path") + DAY_MD_KEYS
_DAY_UNTRUSTED = ("label_counts", "claim_index")      # recomputed from the claims, never read (rule 10)


# ── pure helpers ──────────────────────────────────────────────────────────────────────────────────────────────────
def _is_num(v) -> bool:
    """An int or a float that is not a bool."""
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _finite(v) -> bool:
    """A finite number; an int too large for a float (OverflowError in math.isfinite) is not finite."""
    if not _is_num(v):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


def _scrub(o):
    """NaN / inf → None, recursively — the rotation.api._scrub rule, kept local (no rotation import at module top)."""
    if isinstance(o, float):
        return None if (o != o or o in (float("inf"), float("-inf"))) else o
    if isinstance(o, dict):
        return {k: _scrub(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_scrub(v) for v in o]
    return o


def _size(obj) -> int:
    """The ONE byte measure (critique C11)."""
    return len(json.dumps(obj, ensure_ascii=False).encode("utf-8"))


def _iso(epoch) -> Optional[str]:
    """UTC "…Z" (news_tab.py style); None for a non-finite / missing / bool epoch."""
    if not _finite(epoch):
        return None
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))
    except (OverflowError, ValueError, OSError):
        return None


def et_label(epoch) -> Optional[str]:
    """ "2026-12-04 03:41 ET"; None for a non-finite / missing / bool epoch."""
    if not _finite(epoch):
        return None
    try:
        return datetime.fromtimestamp(epoch, ET).strftime("%Y-%m-%d %H:%M ET")
    except (OverflowError, ValueError, OSError):
        return None


def order_key(row: dict) -> tuple:
    """(str date, finite written_at_epoch or 0.0, str run_id) — newest first when sorted with reverse=True."""
    d = row.get("date") if isinstance(row, dict) else None
    w = row.get("written_at_epoch") if isinstance(row, dict) else None
    r = row.get("run_id") if isinstance(row, dict) else None
    return (d if isinstance(d, str) else "", float(w) if _finite(w) else 0.0, r if isinstance(r, str) else "")


def parse_written_at(raw) -> Optional[float]:
    """ISO-8601 WITH an offset → epoch seconds; None for anything else. The time is built by hand from the one
    pattern, so "Z", "-05:00" and "-0500" give the same epoch on 3.9 and 3.11; a fraction is accepted and dropped
    (critique C13)."""
    if not isinstance(raw, str):
        return None
    m = WRITTEN_AT_RE.fullmatch(raw.strip())
    if m is None:
        return None
    y, mo, d, h, mi, s, tz = m.groups()
    try:
        if tz == "Z":
            off = timedelta(0)
        else:
            digits = tz[1:].replace(":", "")
            hh, mm = int(digits[:2]), int(digits[2:4])
            if mm > 59:
                return None
            off = timedelta(hours=hh, minutes=mm)
            if tz[0] == "-":
                off = -off
        return datetime(int(y), int(mo), int(d), int(h), int(mi), int(s or 0),
                        tzinfo=timezone(off)).timestamp()
    except (ValueError, OverflowError):
        return None


def _run_id_ok(run_id) -> bool:
    if not isinstance(run_id, str) or len(run_id) > RUN_ID_MAX_LEN or RUN_ID_RE.fullmatch(run_id) is None:
        return False
    return _real_date(run_id[:10])


def _real_date(s: str) -> bool:
    try:
        _date(int(s[:4]), int(s[5:7]), int(s[8:10]))
        return True
    except (ValueError, TypeError):
        return False


def _cut(s: str, cap: int) -> str:
    return s if len(s) <= cap else s[: cap - 1] + TRIM_MARK


def _check_keys(obj, path: str, depth: int, errors: list) -> None:
    """Rule 12 — every dict key a non-empty str with no NUL, no "." and no leading "$"; depth ≤ MAX_DEPTH (the row /
    the gg dict itself is depth 1; each nested dict or list adds one)."""
    if depth > MAX_DEPTH:
        errors.append(f"{path}: nested deeper than {MAX_DEPTH}")
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str) or not k or "\x00" in k or "." in k or k.startswith("$"):
                errors.append(f"{path}: unsafe key {k!r}")
                continue
            if isinstance(v, (dict, list)):
                _check_keys(v, f"{path}.{k}", depth + 1, errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                _check_keys(v, f"{path}[{i}]", depth + 1, errors)


# ── validate (pure, never raises) ─────────────────────────────────────────────────────────────────────────────────
def validate_bundle(run_id, bundle) -> tuple:
    """(doc_without_times | None, errors, notes). Collects EVERY error, then returns; never raises."""
    errors: list = []
    notes: list = []
    try:
        doc = _validate(run_id, bundle, errors, notes)
    except Exception as exc:                                   # noqa: BLE001 — never raises (spec §3.1)
        errors.append(f"invalid bundle: {type(exc).__name__}")
        doc = None
    if errors:
        return None, errors, notes
    return doc, errors, notes


def _validate(run_id, bundle, errors: list, notes: list) -> Optional[dict]:
    # 1. run id
    if not _run_id_ok(run_id):
        errors.append(f"run_id {str(run_id)[:60]!r} is not a run id (YYYY-MM-DD[-suffix], a real date, "
                      f"≤ {RUN_ID_MAX_LEN} chars)")
    # 2. shape
    if not isinstance(bundle, dict):
        errors.append("the bundle is not a JSON object")
        return None
    day = bundle.get("day")
    claims_in = bundle.get("claims")
    if not isinstance(day, dict):
        errors.append("day is missing or not an object")
    if not isinstance(claims_in, list):
        errors.append("claims is missing or not a list")
    # 3. bundle.run_id
    if "run_id" in bundle and bundle.get("run_id") != run_id:
        errors.append(f"bundle run_id {str(bundle.get('run_id'))[:60]!r} differs from --run-id {str(run_id)[:60]!r}")
    # 4. expect_claims
    if "expect_claims" in bundle:
        ec = bundle.get("expect_claims")
        if not isinstance(ec, int) or isinstance(ec, bool):
            errors.append("expect_claims is not an integer")
        elif isinstance(claims_in, list) and ec != len(claims_in):
            errors.append(f"the report has {ec} claim headings, the bundle carries {len(claims_in)} claims")
    if not isinstance(day, dict) or not isinstance(claims_in, list):
        return None

    # 6. date + title
    dd = day.get("date")
    if not isinstance(dd, str) or DATE_RE.fullmatch(dd) is None or not _real_date(dd):
        errors.append(f"day.date {str(dd)[:40]!r} is not a real YYYY-MM-DD date")
    elif isinstance(run_id, str) and dd != run_id[:10]:
        errors.append(f"day.date {dd!r} differs from the run id's date {run_id[:10]!r}")
    title = day.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("day.title is missing or blank")
        title = ""
    elif len(title) > MAX_TITLE_CHARS:
        title = _cut(title, MAX_TITLE_CHARS)
        notes.append("trimmed: day.title")

    # 7. day markdown
    out_day: dict = {}
    for k in DAY_MD_KEYS:
        v = day.get(k)
        if v is None:
            out_day[k] = ""
        elif isinstance(v, str):
            out_day[k] = v
        else:
            errors.append(f"day.{k} is not text")
            out_day[k] = ""

    # 8. volume
    out_day["volume"] = _validate_volume(day.get("volume"), errors, notes)

    # 9. gg + report_file
    if "gg" in day and day.get("gg") is not None:
        gg = day.get("gg")
        if isinstance(gg, dict):
            _check_keys(gg, "day.gg", 1, errors)
            out_day["gg"] = gg
        else:
            errors.append("day.gg is not an object")
    rp = day.get("report_path")
    if isinstance(rp, str):
        out_day["report_file"] = os.path.basename(rp) or None
    else:
        out_day["report_file"] = None
        if rp is not None:
            notes.append("ignored: day.report_path")

    # 10. unknown day keys
    for k in day:
        if k in _DAY_KNOWN or k in _DAY_UNTRUSTED:
            continue
        notes.append(f"ignored: day.{k}")

    # 11. claims
    claims = _validate_claims(claims_in, errors, notes)

    # 5. empty report
    if not claims_in and all(not out_day[k].strip() for k in BODY_MD_KEYS):
        errors.append(EMPTY_REPORT)

    if errors:
        return None

    claims.sort(key=lambda c: (c["order"], c["id"]))
    counts: dict = {}
    for c in claims:
        lab = c["label"] if c["label"] is not None else UNLABELLED
        counts[lab] = counts.get(lab, 0) + 1

    doc = {
        "_id": run_id, "run_id": run_id, "schema": SCHEMA, "date": dd, "title": title,
        "label_counts": counts, "n_claims": len(claims),
        "day": out_day, "claims": claims,
    }
    # 13. NaN / inf → None BEFORE any size is measured
    doc = _scrub(doc)
    # 14. trim a claim over MAX_CLAIM_BYTES on CHARACTERS
    for c in doc["claims"]:
        if _size(c) <= MAX_CLAIM_BYTES:
            c["cut"] = False
            continue
        md = c["md"]
        lo, hi = 0, len(md)
        best = -1
        while lo <= hi:
            mid = (lo + hi) // 2
            if _size(dict(c, md=md[:mid] + CUT_NOTE, cut=True)) <= MAX_CLAIM_BYTES:
                best, lo = mid, mid + 1
            else:
                hi = mid - 1
        if best < 0:
            errors.append(f"claim {c['id']}: over {MAX_CLAIM_BYTES} bytes even with its text cut")
            continue
        c["md"] = md[:best] + CUT_NOTE
        c["cut"] = True
    if errors:
        return None
    # 15. the whole report
    doc["bytes"] = _size(doc)
    if doc["bytes"] > MAX_REPORT_BYTES:
        errors.append(f"the report is {doc['bytes']} bytes, over {MAX_REPORT_BYTES}")
        return None
    return doc


def _validate_volume(vol, errors: list, notes: list) -> dict:
    if vol is None:
        return {}
    if not isinstance(vol, dict):
        errors.append("day.volume is not an object")
        return {}
    out: dict = {}
    for k in vol:
        if k not in VOLUME_KEYS:
            notes.append(f"ignored: day.volume.{k}")
    rows = vol.get("rows")
    if rows is None:
        out["rows"] = []
    elif not isinstance(rows, list):
        errors.append("day.volume.rows is not a list")
        out["rows"] = []
    else:
        odd: dict = {}
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(f"day.volume.rows[{i}] is not an object")
                continue
            _check_keys(row, f"day.volume.rows[{i}]", 1, errors)
            for key in VOL_SCALAR_KEYS:
                if key not in row:
                    continue
                v = row[key]
                if v is None or isinstance(v, str) or _finite(v):
                    continue
                odd[key] = odd.get(key, 0) + 1
        for key in VOL_SCALAR_KEYS:
            if key in odd:
                notes.append(f"odd: day.volume.rows.{key} ×{odd[key]}")
        out["rows"] = rows                                        # VERBATIM, extra keys included
    for k in VOLUME_MD_KEYS:
        v = vol.get(k)
        if v is None:
            out[k] = ""
        elif isinstance(v, str):
            out[k] = v
        else:
            errors.append(f"day.volume.{k} is not text")
            out[k] = ""
    for k in ("asof", "last_bar_cutoff"):
        v = vol.get(k)
        if v is None or isinstance(v, str):
            out[k] = v
        else:
            out[k] = None
            notes.append(f"odd: day.volume.{k}")
    for k in ("base_days", "prior3_days"):
        v = vol.get(k)
        if v is None:
            out[k] = None
        elif isinstance(v, list) and all(isinstance(x, str) for x in v):
            out[k] = v
        else:
            out[k] = None
            notes.append(f"odd: day.volume.{k}")
    return {k: out.get(k) for k in VOLUME_KEYS}


def _validate_claims(claims_in: list, errors: list, notes: list) -> list:
    out: list = []
    seen: set = set()
    for i, c in enumerate(claims_in):
        if not isinstance(c, dict):
            errors.append(f"claims[{i}] is not an object")
            continue
        cid = c.get("id")
        if not isinstance(cid, str) or CLAIM_ID_RE.fullmatch(cid) is None:
            errors.append(f"claims[{i}].id {str(cid)[:30]!r} is not a claim id")
            cid = None
        elif cid in seen:
            errors.append(f"claims[{i}].id {cid!r} appears twice")
        else:
            seen.add(cid)
        tag = cid if cid is not None else f"claims[{i}]"
        title = c.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append(f"{tag}.title is missing or blank")
        elif len(title) > MAX_TITLE_CHARS:
            title = _cut(title, MAX_TITLE_CHARS)
            notes.append(f"trimmed: {tag}.title")
        md = c.get("md")
        if not isinstance(md, str):
            errors.append(f"{tag}.md is missing or not text")
        lv: dict = {}
        for k in ("label", "verdict"):
            v = c.get(k)
            if v is None:
                lv[k] = None
            elif not isinstance(v, str):
                errors.append(f"{tag}.{k} is not text")
                lv[k] = None
            elif not v.strip():
                lv[k] = None
            elif len(v) > MAX_LABEL_CHARS:
                lv[k] = _cut(v, MAX_LABEL_CHARS)
                notes.append(f"trimmed: {tag}.{k}")
            else:
                lv[k] = v
        order = c.get("order", None)
        if "order" not in c:
            order = i + 1
        elif not isinstance(order, int) or isinstance(order, bool):
            errors.append(f"{tag}.order is not an integer")
        exposed_in = c.get("exposed")
        exposed: list = []
        if exposed_in is None:
            exposed_in = []
        if not isinstance(exposed_in, list):
            errors.append(f"{tag}.exposed is not a list")
            exposed_in = []
        for j, e in enumerate(exposed_in):
            if not isinstance(e, dict):
                errors.append(f"{tag}.exposed[{j}] is not an object")
                continue
            sym = e.get("symbol")
            if not isinstance(sym, str) or SYMBOL_RE.fullmatch(sym) is None:
                errors.append(f"{tag}.exposed[{j}].symbol {str(sym)[:20]!r} is not a ticker")
            for k in ("direction", "mechanism"):
                if not isinstance(e.get(k), str):
                    errors.append(f"{tag}.exposed[{j}].{k} is not text")
            exposed.append({k: e.get(k) for k in EXPOSED_KEYS})
        out.append({"id": cid, "order": order, "title": title, "label": lv["label"], "verdict": lv["verdict"],
                    "md": md, "exposed": exposed, "cut": False})
    return out


# ── store ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _coll():
    """The news_fud_reports collection (news_model_read._coll shape); None when Mongo is unavailable."""
    try:
        from sepa.prices import _get_mongo
        pc = _get_mongo()
        return None if pc is None else pc.database[COLLECTION]
    except Exception as exc:                                   # noqa: BLE001
        log.warning("news fud: mongo unavailable: %s", exc)
        return None


def ingest(run_id, bundle, *, written_at=None, replace=False, now=None, coll=None) -> dict:
    """Validate → (refuse an id already loaded unless replace) → ONE upsert. Never raises."""
    errors: list = []
    source = None
    if written_at is not None:
        raw, source = written_at, "flag"
    elif isinstance(bundle, dict) and bundle.get("written_at") is not None:
        raw = bundle.get("written_at")
        s = bundle.get("written_at_source")
        source = s.strip()[:_SOURCE_MAX_CHARS] if isinstance(s, str) and s.strip() else "bundle"
    else:
        raw = None
    w_epoch = None
    if raw is None:
        errors.append(WRITTEN_AT_MISSING)
    else:
        w_epoch = parse_written_at(raw)
        if w_epoch is None:
            errors.append(f"written_at {str(raw)[:60]!r} is not ISO-8601 with an offset")
    doc, verrs, notes = validate_bundle(run_id, bundle)
    errors = verrs + errors
    if errors or doc is None:
        return {"ok": False, "errors": errors, "notes": notes}

    coll = _coll() if coll is None else coll
    if coll is None:
        return {"ok": False, "errors": [STORE_DOWN], "store": False}
    try:
        prev = coll.find_one({"_id": run_id}, {"created_at_epoch": 1})
    except Exception as exc:                                   # noqa: BLE001
        return {"ok": False, "errors": [f"read failed: {type(exc).__name__}"], "store": False}
    if prev is not None and not replace:
        return {"ok": False, "errors": [EXISTS], "exists": True, "run_id": run_id}

    now = time.time() if now is None else now
    prev_created = prev.get("created_at_epoch") if isinstance(prev, dict) else None
    created = float(prev_created) if _finite(prev_created) else now
    doc.update({
        "written_at_epoch": w_epoch, "written_at_iso": _iso(w_epoch), "written_at_source": source,
        "created_at_epoch": created, "created_at_iso": _iso(created),
        "ingested_at_epoch": now, "ingested_at_iso": _iso(now),
    })
    try:
        coll.replace_one({"_id": run_id}, doc, upsert=True)
    except Exception as exc:                                   # noqa: BLE001
        return {"ok": False, "errors": [f"write failed: {type(exc).__name__}"], "store": False}
    return {"ok": True, "run_id": run_id, "replaced": prev is not None, "n_claims": doc["n_claims"],
            "label_counts": doc["label_counts"], "bytes": doc["bytes"], "written_at_iso": doc["written_at_iso"],
            "cut": [c["id"] for c in doc["claims"] if c.get("cut")], "notes": notes}


def _down(gen: str) -> dict:
    return {"ok": False, "reason": STORE_DOWN, "reports": [], "count": 0, "note": NOTE, "measured": False,
            "generated_at_iso": gen}


def list_payload(*, coll=None, now=None) -> dict:
    """Every stored run, newest first by (date, written time, run id), reduced to LIST_KEYS. Never raises."""
    now = time.time() if now is None else now
    gen = _iso(now)
    coll = _coll() if coll is None else coll
    if coll is None:
        return _down(gen)
    try:
        rows = list(coll.find({}, {"day": 0, "claims": 0}))
    except Exception as exc:                                   # noqa: BLE001 — a find or a cursor that raises
        log.warning("news fud: list failed: %s", type(exc).__name__)
        return _down(gen)
    keep = [r for r in rows if isinstance(r, dict) and isinstance(r.get("run_id"), str)]
    keep = sorted(keep, key=order_key, reverse=True)
    out = []
    for r in keep:
        row = {k: r.get(k) for k in LIST_KEYS}
        row["written_at_label"] = et_label(r.get("written_at_epoch"))
        row["ingested_at_label"] = et_label(r.get("ingested_at_epoch"))
        out.append(row)
    return {"ok": True, "reports": out, "count": len(out), "note": NOTE, "measured": False,
            "generated_at_iso": gen}


def report_response(run_id, *, coll=None) -> tuple:
    """(status_code, body) for one run. A bad id (validate_bundle rule 1, real date included) is a 404 without a
    store call."""
    if not _run_id_ok(run_id):
        return 404, {"detail": NOT_FOUND}
    coll = _coll() if coll is None else coll
    if coll is None:
        return 503, {"detail": STORE_DOWN}
    try:
        doc = coll.find_one({"_id": run_id})
    except Exception as exc:                                   # noqa: BLE001
        log.warning("news fud: read failed: %s", type(exc).__name__)
        return 503, {"detail": STORE_DOWN}
    if not isinstance(doc, dict):
        return 404, {"detail": NOT_FOUND}
    body = {k: v for k, v in doc.items() if k != "_id"}
    body["written_at_label"] = et_label(doc.get("written_at_epoch"))
    body["ingested_at_label"] = et_label(doc.get("ingested_at_epoch"))
    body["created_at_label"] = et_label(doc.get("created_at_epoch"))
    body["measured"] = False
    return 200, body


# ── CLI ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def _emit(stdout, obj: Any) -> None:
    """The ONE JSON line on stdout (critique C6). ASCII-escaped so any pipe encoding carries it."""
    stdout.write(json.dumps(_scrub(obj)) + "\n")
    try:
        stdout.flush()
    except Exception:                                          # noqa: BLE001
        pass


def _read_stdin(stdin) -> tuple:
    """(text | None, error | None)."""
    buf = getattr(stdin, "buffer", None)
    if buf is not None:
        raw = buf.read(MAX_STDIN_BYTES + 1)
        if len(raw) > MAX_STDIN_BYTES:
            return None, f"stdin is over {MAX_STDIN_BYTES} bytes"
        try:
            return raw.decode("utf-8", errors="strict"), None
        except UnicodeDecodeError:
            return None, "stdin is not UTF-8"
    raw = stdin.read(MAX_STDIN_BYTES + 1)
    if isinstance(raw, bytes):
        if len(raw) > MAX_STDIN_BYTES:
            return None, f"stdin is over {MAX_STDIN_BYTES} bytes"
        try:
            return raw.decode("utf-8", errors="strict"), None
        except UnicodeDecodeError:
            return None, "stdin is not UTF-8"
    if len(raw) > MAX_STDIN_BYTES:
        return None, f"stdin is over {MAX_STDIN_BYTES} bytes"
    return raw, None


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m chart_maps.news_fud",
                                description="🧾 News FUD check reports — load one (bundle on stdin) or list them.")
    sp = p.add_subparsers(dest="cmd", required=True)
    pi = sp.add_parser("ingest", help="load ONE JSON bundle from stdin")
    pi.add_argument("--run-id", required=True)
    pi.add_argument("--written-at", default=None)
    pi.add_argument("--replace", action="store_true")
    sp.add_parser("list", help="the stored runs, newest first")
    return p


def main(argv=None, stdin=None, stdout=None, stderr=None) -> int:
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    args = _parser().parse_args(argv)                          # a missing --run-id = argparse's own exit 2 on stderr

    if args.cmd == "list":
        body = list_payload()
        out = {"ok": bool(body.get("ok")), "reports": body.get("reports", []), "count": body.get("count", 0)}
        if not body.get("ok"):
            out["reason"] = body.get("reason")
        _emit(stdout, out)
        return EXIT_OK if body.get("ok") else EXIT_STORE

    text, err = _read_stdin(stdin)
    if err is not None:
        _emit(stdout, {"ok": False, "errors": [err]})
        return EXIT_INVALID
    if not text.strip():
        _emit(stdout, {"ok": False, "errors": ["stdin is empty"]})
        return EXIT_INVALID
    try:
        bundle = json.loads(text)
    except (ValueError, RecursionError) as exc:
        _emit(stdout, {"ok": False, "errors": [f"stdin is not JSON: {type(exc).__name__}"]})
        return EXIT_INVALID

    res = ingest(args.run_id, bundle, written_at=args.written_at, replace=bool(args.replace))
    _emit(stdout, res)
    if res.get("ok"):
        return EXIT_OK
    if res.get("exists"):
        return EXIT_EXISTS
    if res.get("store") is False:
        return EXIT_STORE
    return EXIT_INVALID


if __name__ == "__main__":
    sys.exit(main())
