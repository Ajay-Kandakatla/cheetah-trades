"""🔬 Research Watch List: the reads beside a pin (build spec 2026-12-28 §3.4).

FINDS AND ONE COUNT ONLY, through the handle the caller passes. No provider, no file, no memo. A read that fails raises
`R.StoreDown`; it is never turned into "nothing on file".

The scan comes from the archive in Mongo (`scan_runs` + `candidate_snapshots`), not from the scan file, so the tab and a reader
without that file give the same answer. Easy to get wrong, pinned by the tests:
  - A run is written before its rows (`sepa/history.py`), so a run counts only when its rows are as many as its `analyzed`. Of the
    last RUNS_TRIED runs the newest complete one is used; with none, the answer is `{}`: "no scan", never a part of one.
  - A run stamped after `now` is not read at all, so the older complete one is used. #42's sales leg does not check that day itself.
  - The archive keeps no buy verdict. The sales mark is worked out by the function that wrote the original one,
    `sepa.buyable_verdict._bonde_pillar`, on the archived fundamentals.
  - The archive does not say how a row's ADR was worked out. `from_cache` True makes `overlap.stored_adr` date it by the research
    read, and only when that read holds the same figure; else its day is unknown.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Callable, Iterable, Optional

from analyst_targets import read as R
from sepa import buyable_verdict as BV

log = logging.getLogger("research_watch.read")

RUNS_COLL, SNAPSHOTS_COLL = "scan_runs", "candidate_snapshots"       # `sepa/history.py`
ETF_COLL, COMPANIES_COLL = "etf_info_cache", "companies"             # `sepa/etf_info.py`, `companies/store.py`
RUNS_TRIED = 2

RUN_PROJ = {"generated_at": 1, "analyzed": 1}
ROW_PROJ = {"symbol": 1, "adr_pct": 1, "fundamentals": 1, "stage": 1, "stage_label": 1, "rs_rank": 1}
ETF_PROJ = {"payload.is_etf": 1, "cached_at": 1}
COMPANY_PROJ = {"symbol": 1, "name": 1, "sector": 1, "exchange": 1}


def _ask(db, coll: str, read: Callable) -> Any:
    try:
        return read(db[coll])
    except Exception as exc:                                    # noqa: BLE001 — the class name only: a message can hold a host
        log.warning("research watch: %s read failed: %s", coll, type(exc).__name__)
        raise R.StoreDown(R.STORE_DOWN_TEXT) from None


def _pillar(row: dict) -> Optional[dict]:
    """The canonical sales mark; None for archived fundamentals the function cannot read, which is never a mark."""
    try:
        return BV._bonde_pillar(row)
    except Exception:                                           # noqa: BLE001
        return None


def _complete(db, run: Any) -> bool:
    """Whether every row of this run is in the archive. A run that does not say how many it has cannot be checked."""
    n = run.get("analyzed") if isinstance(run, dict) else None
    if isinstance(n, bool) or not isinstance(n, int) or n < 1 or R._et_day(run.get("generated_at")) is None:
        return False
    return _ask(db, SNAPSHOTS_COLL, lambda c: c.count_documents({"scan_run_id": run["_id"]})) == n


def scan_of(db, symbols: Iterable[str], *, now: datetime) -> dict:
    """{"generated_at", "all_results"} of the newest complete archived run, with the rows of `symbols` only, in the shape
    `analyst_targets.read.blocks_for(scan=…)` takes. `{}` = no complete run up to `now`."""
    past = {"generated_at": {"$lte": now.timestamp()}}
    runs = _ask(db, RUNS_COLL, lambda c: list(c.find(past, RUN_PROJ, sort=[("generated_at", -1)], limit=RUNS_TRIED)))
    run = next((r for r in runs if _complete(db, r)), None)
    if run is None:
        return {}
    want = {"scan_run_id": run["_id"], "symbol": {"$in": list(symbols)}}
    rows = []
    for d in _ask(db, SNAPSHOTS_COLL, lambda c: list(c.find(want, ROW_PROJ))):
        row = {k: d.get(k) for k in ROW_PROJ}
        rows.append(dict(row, from_cache=True, buy_verdict={"bonde": _pillar(row)}))
    return {"generated_at": run["generated_at"], "all_results": rows}


def etf_records(db, symbols: Iterable[str]) -> dict:
    """{SYM: {"payload": {"is_etf"}, "cached_at"}} as stored. `qualify.etf_class` says what a record is worth."""
    return {str(d.get("_id")): d for d in R._find(db, ETF_COLL, {"_id": {"$in": list(symbols)}}, ETF_PROJ)}


def companies(db, symbols: Iterable[str]) -> dict:
    """{SYM: {"name", "sector", "exchange"}} as stored."""
    return {str(d.get("symbol")): d for d in R._find(db, COMPANIES_COLL, {"symbol": {"$in": list(symbols)}}, COMPANY_PROJ)}
