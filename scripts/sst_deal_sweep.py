#!/usr/bin/env python3
"""List new deal forms for review — run BY HAND; changes nothing (spec sepa_short_term v2.1 §2.2, WP-4).

    backend/.venv/bin/python scripts/sst_deal_sweep.py --symbols BRZE,BMBL,NEWCO
    backend/.venv/bin/python scripts/sst_deal_sweep.py --symbols-file names.txt --since 2026-11-01

For each symbol it reads SEC's public submissions listing (data.sec.gov) and prints the deal forms on file since
`--since` (a target's own merger proxy / information statement / 14D-9 / 13E-3, a tender offer, an 8-K item 1.01
with a DEFA14A the same day), marking which names are ALREADY in `backend/sepa/short_term/deals_reviewed.json`.

It NEVER writes that file, or any file: a person opens the filings, reads the terms and edits the reviewed file by
hand. It reads listings only, never filing text. A scheduled sweep is HIS CALL (§9 #6). The client name it declares
is generic (`--user-agent` to change it); it sends no personal detail.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

REPO = Path(__file__).resolve().parents[1]
DEALS = REPO / "backend" / "sepa" / "short_term" / "deals_reviewed.json"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
DEFAULT_UA = "sst-deal-sweep/1.0 (research client)"
PAUSE_SEC = 0.25          # politeness between SEC reads (their fair-access limit is 10 a second)

# Forms that put a deal on file for the FILER as target (INV 2026-12-24, §"Suspect"). /A amendments count.
TARGET_FORMS = ("PREM14A", "DEFM14A", "PREM14C", "DEFM14C", "SC 14D9", "SC 13E3", "SC TO-T", "SC TO-C")
ITEM_101 = "1.01"


def _get_json(url: str, ua: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:                    # noqa: S310 — fixed SEC hosts only
        return json.loads(r.read().decode("utf-8"))


def reviewed_symbols(path: Path = DEALS) -> Dict[str, str]:
    """{SYM: status} from the reviewed file (read only)."""
    doc = json.loads(Path(path).read_text())
    return {str(r["symbol"]).upper(): r.get("status") for r in doc.get("records") or []}


def deal_forms(recent: dict, since: str) -> List[dict]:
    """The deal forms in one submissions `filings.recent` block, filed on or after `since` (YYYY-MM-DD). Pure."""
    forms = recent.get("form") or []
    out = []
    for i, form in enumerate(forms):
        fd = (recent.get("filingDate") or [""] * len(forms))[i]
        if not fd or fd < since:
            continue
        base = str(form).replace("/A", "").strip()
        items = (recent.get("items") or [""] * len(forms))[i] or ""
        acc = (recent.get("accessionNumber") or [""] * len(forms))[i]
        at = (recent.get("acceptanceDateTime") or [""] * len(forms))[i]
        if base in TARGET_FORMS:
            out.append({"form": form, "filed": fd, "accepted_at": at, "accession": acc, "why": "deal form"})
        elif base == "8-K" and ITEM_101 in str(items).split(","):
            same_day = any(str(f).startswith("DEFA14A") and (recent.get("filingDate") or [])[j] == fd
                           for j, f in enumerate(forms))
            if same_day:
                out.append({"form": form, "filed": fd, "accepted_at": at, "accession": acc,
                            "why": "8-K item 1.01 with a DEFA14A the same day"})
    return out


def sweep(symbols: Iterable[str], *, since: str, fetch: Callable[[str], dict], reviewed: Dict[str, str],
          cik_map: Optional[Dict[str, str]] = None, pause: float = PAUSE_SEC) -> List[dict]:
    """One line per symbol with deal forms: {symbol, cik, reviewed_status, forms}. Reads only."""
    if cik_map is None:
        raw = fetch(TICKERS_URL)
        cik_map = {str(v.get("ticker", "")).upper(): str(v.get("cik_str")).zfill(10) for v in raw.values()}
    out = []
    for sym in symbols:
        sym = str(sym or "").strip().upper()
        if not sym:
            continue
        cik = cik_map.get(sym)
        if not cik:
            out.append({"symbol": sym, "cik": None, "reviewed_status": reviewed.get(sym), "forms": [],
                        "note": "no CIK in SEC's ticker map"})
            continue
        try:
            sub = fetch(SUBMISSIONS_URL.format(cik=cik))
        except Exception as exc:                                         # noqa: BLE001 — print and go on
            out.append({"symbol": sym, "cik": cik, "reviewed_status": reviewed.get(sym), "forms": [],
                        "note": f"read failed: {type(exc).__name__}"})
            continue
        forms = deal_forms(((sub or {}).get("filings") or {}).get("recent") or {}, since)
        if forms:
            out.append({"symbol": sym, "cik": cik, "reviewed_status": reviewed.get(sym), "forms": forms})
        if pause:
            time.sleep(pause)
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--symbols", default="", help="comma-separated tickers")
    ap.add_argument("--symbols-file", default=None, help="one ticker per line")
    ap.add_argument("--since", required=True, help="YYYY-MM-DD: only forms filed on or after this day")
    ap.add_argument("--user-agent", default=DEFAULT_UA)
    a = ap.parse_args(argv)
    syms = [s for s in a.symbols.split(",") if s.strip()]
    if a.symbols_file:
        syms += [ln.strip() for ln in Path(a.symbols_file).read_text().splitlines() if ln.strip()]
    if not syms:
        ap.error("give --symbols or --symbols-file")
    rows = sweep(syms, since=a.since, fetch=lambda u: _get_json(u, a.user_agent), reviewed=reviewed_symbols())
    for r in rows:
        tag = f"already reviewed: {r['reviewed_status']}" if r["reviewed_status"] else "NEW: needs review"
        print(f"{r['symbol']:<6} CIK {r['cik'] or '-':<10} {tag}" + (f"  ({r['note']})" if r.get("note") else ""))
        for f in r["forms"]:
            print(f"        {f['filed']}  {f['form']:<9} {f['accession']}  {f['why']}")
    print(f"{len(rows)} name(s) with deal forms or notes. Nothing was written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
