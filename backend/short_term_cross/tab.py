"""Short-Term Cross: the served payload of GET /chart-maps/short-term-cross (2026-12-30, spec st_cross rev 2 §3.9, WP-3).

SHIPS OFF: with `ST_CROSS_ON` False, or for anyone but the owner, the answer is {"status": "off"}, nothing is read and no
child is started. Research only, not measured, outside Gajjala's method; Ajay asked for it by name.

On, the list of the last closed session is built once by one short child process (`build.py`) and held in memory: "building"
meanwhile, and an older list stays on screen under its own date. The pattern is `sector_undercuts_view.cached_or_start`. A
list built before the session rolled (20:00 ET) may predate the evening save of the bars, so it is read again once it is
`MEMO_TTL_SEC` old. A child that fails is tried again after `FAIL_RETRY_SEC`.

THE BANNER says the list is not measured until `measured.json` is here AND names the sha256 of the very files that run:
vendor.py, engine.py, groups.json, cutpoints.json. Then its `line`, written by the study's code, takes the banner's place.
"""
from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import sys
import threading
from datetime import date, datetime
from typing import Optional

from chart_maps import ema_reads as ER
from chart_maps import golden_cross_tab as GCT
from chart_maps.luk import constants as LC

from . import build as B

log = logging.getLogger("short_term_cross.tab")

TAB_KEY = "short_term_cross"
TAB_LABEL = "✂️ Short-Term Cross"
ST_CROSS_ON = False                         # HIS CALL 8: ships off, and nothing turns it on but his word
API_PATH = "/chart-maps/short-term-cross"
OFF = {"status": "off"}
READY, BUILDING, ERROR = "ready", "building", "error"
BANNER = "Research. Not measured yet. Being on this list says nothing about what the price will do."
MEASURED = B.HERE / "measured.json"
MEASURED_FILES = ("vendor.py", "engine.py", "groups.json", "cutpoints.json")
_BACKEND_DIR = str(B.HERE.parent)
_MODULE = "short_term_cross.build"


def measured() -> Optional[dict]:
    """{"line": the study's own sentence}, or None: no file, one that cannot be read, or one written for other files."""
    try:
        doc = json.loads(MEASURED.read_text(encoding="utf-8"))
        running = {n: hashlib.sha256((B.HERE / n).read_bytes()).hexdigest() for n in MEASURED_FILES}
        line = doc["line"]
        if doc["shas"] != running or not isinstance(line, str) or not line.strip():
            log.warning("measured.json is not of the running files")
            return None
        return {"line": line}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("measured.json not read: %s", type(exc).__name__)
        return None


# ── the child and its memory ───────────────────────────────────────────────────────────────────────────────────
class _Job:
    def __init__(self, started: float):
        self.started, self.done = started, threading.Event()


_LOCK = threading.Lock()                                        # bookkeeping only: never held during a read
_HELD: dict = {"entry": None, "at": None, "bad": None, "job": None}      # bad = (time, as_of) of the last failed build


def _build(as_of: date, runner) -> Optional[dict]:
    """The child's list, or None with its reason in the log."""
    try:
        got = (runner or subprocess.run)([sys.executable, "-m", _MODULE, "--as-of", as_of.isoformat()], cwd=_BACKEND_DIR,
                                         capture_output=True, text=True, timeout=LC.LUK_PASS_BUDGET_SEC)
        if got.returncode != 0:
            raise RuntimeError(f"exit {got.returncode}")
        entry = json.loads(got.stdout.strip().splitlines()[-1])
        if entry.get("error"):
            raise RuntimeError(entry["error"])
        if entry["as_of"] != as_of.isoformat() or any(k not in entry for k in ("built_at", "index_ok", "params", "counts", "rows")):
            raise RuntimeError("not the list that was asked for")
        return entry
    except Exception as exc:                                    # noqa: BLE001
        log.warning("short-term cross: the child gave no list: %s: %s", type(exc).__name__, exc)
        return None


def _work(job: _Job, as_of: date, runner) -> None:
    entry = None
    try:
        entry = _build(as_of, runner)
    finally:
        with _LOCK:
            if entry is not None:
                _HELD.update(entry=entry, at=job.started, bad=None)
            else:
                _HELD["bad"] = (job.started, as_of.isoformat())
            _HELD["job"] = None
        job.done.set()


def _incomplete(entry: dict) -> bool:
    """Built before its bars were surely all in: the session had not rolled yet, or the index had no bar of that day."""
    return not entry["index_ok"] or GCT.session_for(datetime.fromisoformat(entry["built_at"])) <= date.fromisoformat(entry["as_of"])


def cached_or_start(now: datetime, *, runner=None) -> tuple:
    """("ready" | "building" | "error", entry or None). Never waits: the list in memory, else one child is started. While a
    newer list is being read, or failed, the older one is served."""
    as_of, ts = ER.expected_session(now), now.timestamp()
    with _LOCK:
        entry, bad = _HELD["entry"], _HELD["bad"]
        if entry and entry["as_of"] == as_of.isoformat() and not (ts - _HELD["at"] >= GCT.MEMO_TTL_SEC and _incomplete(entry)):
            return READY, entry
        if bad and bad[1] == as_of.isoformat() and ts - bad[0] < GCT.FAIL_RETRY_SEC:
            return READY if entry else ERROR, entry
        if _HELD["job"] is None:
            job = _HELD["job"] = _Job(ts)
            threading.Thread(target=_work, args=(job, as_of, runner), name="short-term-cross", daemon=True).start()
    return READY if entry else BUILDING, entry


def served(now: Optional[datetime] = None, *, runner=None) -> dict:
    """The payload of the owner's GET."""
    if not ST_CROSS_ON:
        return dict(OFF)
    now = now or datetime.now(ER.ET)
    state, entry = cached_or_start(now, runner=runner)
    told, held = measured(), entry or {}
    return {"status": state, "key": TAB_KEY, "label": TAB_LABEL, "as_of": held.get("as_of"),
            "expected_as_of": ER.expected_session(now).isoformat(), "built_at": held.get("built_at"),
            "banner": told["line"] if told else BANNER, "params": held.get("params") or B.params(B.cuts()),
            "counts": held.get("counts"), "measured": told, "rows": held.get("rows") or []}
