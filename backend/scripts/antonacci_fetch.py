#!/usr/bin/env python
"""Antonacci data jobs (spec v2 §2.3, PR 2 WP-F) — DRY RUN BY DEFAULT.

HIS ANSWER 2 (2026-12-24, verbatim part): "do not start a new paid/bulk fetch, daily shared-cache writes or cron
before Ajay confirms the budget/approval. No full stock dividend-history fetch. Unknown stays unknown, not eligible."

What this script does
  Default (no flags): prints, per job, the exact outside calls it WOULD make and the stores it WOULD fill, then exits 0.
  It reads no key, opens no socket, touches no Mongo and no price cache.

  --approved --out DIR: makes the reads and writes JSON files under DIR only (a study folder outside the repo).
  It never writes Mongo, the shared `price_cache`, `antonacci_inputs` or any daily cache: those wait for HC-11 and
  WP-B's stored bill shape. No cron line calls this script.

The three jobs (docs/antonacci/data_sources.md has the sources, licences and field meanings)
  bill     D2  FRED series observations, one series, one call (then one a day). A YIELD in percent per year, NOT a
               return; WP-B (`sepa/bills.py`) owns the accrual into a bill return.
  etf_div  D3  Massive dividends by ticker for SPY + the paper's 31 ETFs + the map's 10 other funds = 42 reads.
  corp     D4  Massive dividends AND splits by date over the 12-1 window, through the house engine
               `short_interest.ssr_corp.fetch_day` (2 reads a day, paged): 253 sessions less the days already stored.
  D6 (stock dividends for the whole study span) is refused here by design: "No full stock dividend-history fetch."

Safety
  * The FRED read never goes through `sepa.fred._fetch`: one HTTP 400 there disables FRED for the whole process
    (Market Gauge included, fred.py:110-116). This script runs in its own process, allows only the documented bill
    series ids, and an error here is an error row, never a process-wide switch.
  * Keys are read only on the approved path and never printed: every error text passes `_scrub` (both `apiKey=` and
    `api_key=` forms, and the literal key).
  * A file already in DIR is kept and its call is skipped, so a rerun adds nothing and spends nothing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

_ROOT = str(Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path[:0] = [_ROOT]

_REPO = Path(_ROOT).parent
_ET = ZoneInfo("America/New_York")

# ───────────────────────────────────────────── sources (documented, see data_sources.md)
FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"
FRED_LIMIT_MAX = 100000                      # FRED docs: limit 1..100000 (one page = the whole daily series)
# Bill series the FRED docs describe (H.15). DGS1MO = spec's proposal (1-month, investment basis, the paper's
# maturity, p5). Which one is used is HIS CALL; anything else is refused before any call.
BILL_SERIES = {
    "DGS1MO": "1-month constant maturity, investment basis, percent per year",
    "DTB4WK": "4-week bill secondary market, discount basis, percent per year",
    "DTB3": "3-month bill secondary market, discount basis, percent per year",
}
DEFAULT_BILL_SERIES = "DGS1MO"

MASSIVE_BASE = "https://api.massive.com"
MASSIVE_DIVIDENDS_PATH = "/v3/reference/dividends"

# D3 tickers. PAPER p23-24: the 31 State Street ETFs, as listed in the paper notes (inv_paper.md).
PAPER_ETFS = (
    "XLF", "XLK", "XLE", "XLV", "XLI", "XBI", "XLU", "XLP", "XLY", "KRE", "XLB", "XLC", "XRT", "XOP", "XLRE", "XHB",
    "KBE", "XME", "KIE", "XSD", "XAR", "XES", "KCE", "XNTK", "XHE", "XSW", "XPH", "XTN", "XHS", "XITK", "XTL",
)
# Spec §2.3 D3: the proposed map's other funds (HC-2 still open, so this list follows the spec as written).
MAP_OTHER_ETFS = ("IGV", "IHI", "IHF", "ITA", "OIH", "ITB", "JETS", "IYZ", "MLPX", "GDX")
BENCHMARK = "SPY"

JOBS = ("bill", "etf_div", "corp")
REFUSED_JOBS = {"stock_div_history": "D6 refused: HIS ANSWER 2, 'No full stock dividend-history fetch.'"}

# Where each job's rows would live once HC-11 is approved. This script writes NONE of them.
LIVE_STORES = {
    "bill": "antonacci_inputs `bill|DATE` (shape owned by WP-B sepa/bills.py) — NOT written here, HC-11",
    "etf_div": "antonacci_inputs (live rows) — NOT written here, HC-11",
    "corp": "antonacci_inputs `corp|DATE`, never the short-interest store — NOT written here, HC-11",
}


# ───────────────────────────────────────────── pure helpers
def d3_tickers() -> List[str]:
    """SPY + 31 paper ETFs + 10 map funds, unique, in that order (42)."""
    out: List[str] = []
    for t in (BENCHMARK,) + PAPER_ETFS + MAP_OTHER_ETFS:
        if t not in out:
            out.append(t)
    return out


def window_sessions() -> int:
    """Closes needed for one 12-month return: the house 252-bar lookback + 1 (= 253, spec §2.3 D4)."""
    from sepa.dual_momentum import LOOKBACKS          # lazy: the house constant, never retyped
    return int(LOOKBACKS["return_12m"]) + 1


def _holidays() -> set:
    from market_hours.reminder import ALL_HOLIDAYS    # lazy: house NYSE full-closure calendar
    return set(ALL_HOLIDAYS)


def sessions_back(n: int, as_of: date, holidays: Optional[set] = None) -> List[date]:
    """The last `n` NYSE sessions on or before `as_of`, oldest first. Weekends and house holidays skipped."""
    hol = _holidays() if holidays is None else holidays
    out: List[date] = []
    cur = as_of
    while len(out) < n:
        if cur.weekday() < 5 and cur.isoformat() not in hol:
            out.append(cur)
        cur -= timedelta(days=1)
    return list(reversed(out))


def calendar_covered(days: Sequence[date], holidays: Optional[set] = None) -> bool:
    """True when every year in `days` has a house holiday list (else holidays may be counted as sessions)."""
    hol = _holidays() if holidays is None else holidays
    years = {h[:4] for h in hol}
    return all(str(d.year) in years for d in days)


def corp_days(as_of: date, stored_since: Optional[date], holidays: Optional[set] = None) -> Dict[str, list]:
    """Sessions of the 12-1 window split into `to_read` and `stored` (sessions >= stored_since are already in the
    house corp store, read by ssr_corp each session; spec §2.3 D5)."""
    days = sessions_back(window_sessions(), as_of, holidays)
    stored = [d for d in days if stored_since is not None and d >= stored_since]
    to_read = [d for d in days if not (stored_since is not None and d >= stored_since)]
    return {"window": days, "stored": stored, "to_read": to_read}


def plan(as_of: date, stored_since: Optional[date], jobs: Sequence[str], bill_series: str,
         holidays: Optional[set] = None) -> List[dict]:
    """PURE: the call count and target store of every job. No key, no socket, no Mongo."""
    rows = []
    for job in jobs:
        if job == "bill":
            rows.append({"job": "bill", "spec": "D2", "source": "FRED %s (%s)" % (bill_series, BILL_SERIES[bill_series]),
                         "endpoint": FRED_OBS_URL, "one_off_calls": 1, "daily_calls": 1,
                         "pages_note": "one page: FRED limit %d covers the whole daily series" % FRED_LIMIT_MAX,
                         "field_meaning": "yield (percent per year), NOT a return",
                         "study_file": "bill_%s.json" % bill_series, "live_store": LIVE_STORES["bill"]})
        elif job == "etf_div":
            t = d3_tickers()
            rows.append({"job": "etf_div", "spec": "D3", "source": "Massive dividends by ticker",
                         "endpoint": MASSIVE_BASE + MASSIVE_DIVIDENDS_PATH, "one_off_calls": len(t), "daily_calls": 0,
                         "pages_note": "one page each expected (limit %d); extra pages add calls" % _ca().CA_PAGE_LIMIT,
                         "field_meaning": "cash per share on the ex-date (v3 cash_amount), NOT a yield",
                         "tickers": t, "study_file": "etf_dividends/<TICKER>.json", "live_store": LIVE_STORES["etf_div"]})
        elif job == "corp":
            cd = corp_days(as_of, stored_since, holidays)
            reads = len(_ca().READS)
            rows.append({"job": "corp", "spec": "D4", "source": "Massive dividends + splits by date (ssr_corp.fetch_day)",
                         "endpoint": " + ".join(MASSIVE_BASE + p for _, p, _ in _ca().READS),
                         "one_off_calls": reads * len(cd["to_read"]), "daily_calls": 0,
                         "window_sessions": len(cd["window"]), "stored_sessions": len(cd["stored"]),
                         "sessions_to_read": len(cd["to_read"]),
                         "first_session": cd["window"][0].isoformat(), "last_session": cd["window"][-1].isoformat(),
                         "calendar_covered": calendar_covered(cd["window"], holidays),
                         "pages_note": "%d reads a day; days over %d rows page (at most %d pages a read)"
                                       % (reads, _ca().CA_PAGE_LIMIT, _ca().CA_MAX_PAGES),
                         "field_meaning": "dividends [SYM, cash_amount, currency] and splits [SYM, split_from, split_to] by date (house rows; no type or pay date)",
                         "study_file": "corp/<DATE>.json", "live_store": LIVE_STORES["corp"]})
        else:
            raise ValueError("unknown job %r" % job)
    return rows


def render_plan(rows: List[dict], approved: bool) -> str:
    lines = ["Antonacci data jobs — %s" % ("APPROVED RUN" if approved else "DRY RUN: nothing is fetched or written"),
             "No Mongo, price_cache, antonacci_inputs or daily cache write in any mode (HIS ANSWER 2, HC-11)."]
    total = 0
    for r in rows:
        total += r["one_off_calls"]
        lines.append("- %s (%s) %s" % (r["job"], r["spec"], r["source"]))
        lines.append("    calls: %d one-off, %d a day · %s" % (r["one_off_calls"], r["daily_calls"], r["pages_note"]))
        if r["job"] == "corp":
            lines.append("    window %s..%s: %d sessions, %d already stored, %d to read%s"
                         % (r["first_session"], r["last_session"], r["window_sessions"], r["stored_sessions"],
                            r["sessions_to_read"], "" if r["calendar_covered"] else " (holiday list missing a year)"))
        lines.append("    field: %s" % r["field_meaning"])
        lines.append("    would write: <out>/%s · live store: %s" % (r["study_file"], r["live_store"]))
    lines.append("total one-off calls: %d" % total)
    for job, why in REFUSED_JOBS.items():
        lines.append("not offered: %s — %s" % (job, why))
    if not approved:
        lines.append("Refused to fetch: pass --approved --out DIR only after Ajay confirms the budget.")
    return "\n".join(lines)


# ───────────────────────────────────────────── key hygiene
_KEY_PARAM_RE = re.compile(r"((?:apiKey|api_key)=)[^&\s'\"]+", re.IGNORECASE)


def _scrub(text, keys: Sequence[str] = ()) -> str:
    s = _KEY_PARAM_RE.sub(r"\1<redacted>", str(text))
    for k in keys:
        if k:
            s = s.replace(k, "<redacted>")
    return s


def _fred_key() -> str:
    return os.getenv("FRED_API_KEY", "").strip()


def _massive_key() -> str:
    from massive_keys import stocks_key               # lazy
    return stocks_key() or ""


def _ca():
    from short_interest import ssr_corp               # lazy: the house by-date engine
    return ssr_corp


def _requests_get(url, **kw):
    import requests                                   # lazy
    return requests.get(url, **kw)


# ───────────────────────────────────────────── the reads (approved path only)
def parse_bill(payload: dict, series: str) -> dict:
    """PURE: FRED body → {series, basis, kind: 'yield', observations: [[date, pct]] oldest first, dropped}."""
    from sepa.fred import _parse_observations         # pure parser; never `_fetch` (process-wide 400 switch)
    raw = (payload or {}).get("observations") or []
    obs = sorted(_parse_observations(payload or {}), key=lambda x: x[0])
    return {"series": series, "basis": BILL_SERIES[series], "kind": "yield_percent_per_year_not_a_return",
            "observations": [[d, v] for d, v in obs], "dropped_missing": len(raw) - len(obs)}


def fetch_bill(series: str, *, http: Optional[Callable] = None, start: Optional[str] = None) -> dict:
    """One FRED call. Never raises; never touches `sepa.fred` state. {"result": "found", ...} | {"result": "error"}."""
    if series not in BILL_SERIES:
        return {"result": "error", "error": "series not allowed"}
    key = _fred_key()
    if not key:
        return {"result": "error", "error": "no_key"}
    get = http or _requests_get
    params = {"series_id": series, "api_key": key, "file_type": "json", "sort_order": "asc", "limit": FRED_LIMIT_MAX}
    if start:
        params["observation_start"] = start
    try:
        from sepa.fred import _TIMEOUT
        r = get(FRED_OBS_URL, params=params, timeout=_TIMEOUT)
        code = getattr(r, "status_code", None)
        if code != 200:
            return {"result": "error", "error": "HTTP %s" % code}
        out = parse_bill(r.json(), series)
        out["result"] = "found"
        out["source"] = "%s?series_id=%s" % (FRED_OBS_URL, series)
        return out
    except Exception as exc:                                   # noqa: BLE001
        return {"result": "error", "error": _scrub("%s %s" % (type(exc).__name__, exc), (key,))}


def dividend_rows(res: list) -> List[dict]:
    """PURE: v3 dividend results → rows that keep the ex-date, type and currency (a non-USD row is kept and
    marked, never converted)."""
    out = []
    for x in res or ():
        if not isinstance(x, dict) or not isinstance(x.get("ticker"), str):
            continue
        out.append({"ticker": x["ticker"].strip().upper(), "ex_dividend_date": x.get("ex_dividend_date"),
                    "cash_amount": _ca()._num(x.get("cash_amount")), "currency": x.get("currency"),
                    "dividend_type": x.get("dividend_type"), "frequency": x.get("frequency"),
                    "pay_date": x.get("pay_date"), "declaration_date": x.get("declaration_date")})
    out.sort(key=lambda r: (r["ex_dividend_date"] or "", r["ticker"]))
    return out


def fetch_ticker_dividends(ticker: str, *, http=None) -> dict:
    """Every dividend of one ticker, through ssr_corp's strict pager (non-200, bad body, foreign next_url or too
    many pages = error, never a short list). Never raises."""
    CA = _ca()
    key = _massive_key()
    if not key:
        return {"result": "error", "error": "no_key"}
    try:
        res = CA._read_all(CA._getter(http), "dividends", MASSIVE_DIVIDENDS_PATH, "ticker", ticker.upper(), key)
        return {"result": "found", "ticker": ticker.upper(), "dividends": dividend_rows(res)}
    except CA._ReadError as exc:
        return {"result": "error", "error": _scrub(str(exc), (key,))}
    except Exception as exc:                                   # noqa: BLE001
        return {"result": "error", "error": _scrub("%s %s" % (type(exc).__name__, exc), (key,))}


def fetch_corp_day(d: date, *, http=None) -> dict:
    out = _ca().fetch_day(d, http=http)
    if out.get("result") == "error":
        out["error"] = _scrub(out.get("error"), (_massive_key(),))
    return out


# ───────────────────────────────────────────── file output (study folder only)
def check_out_dir(out: Optional[str]) -> Optional[str]:
    """Reason to refuse `--out`, or None. Must be given and must sit outside the repo (data never lands in git)."""
    if not out:
        return "--approved needs --out DIR (a study folder outside the repo)"
    p = Path(out).expanduser().resolve()
    try:
        p.relative_to(_REPO.resolve())
        return "--out must be outside the repo (%s)" % _REPO
    except ValueError:
        return None


def _write_new(path: Path, doc: dict) -> bool:
    """Write once. An existing file is kept (insert-only), so a rerun changes nothing."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(path)
    return True


def run_approved(rows: List[dict], out_dir: str, *, bill_series: str, as_of: date, stored_since: Optional[date],
                 http=None, fred_http=None, holidays: Optional[set] = None) -> dict:
    """The reads. Files under `out_dir` only. Returns {"calls", "written", "skipped", "errors": [text]}."""
    root = Path(out_dir).expanduser().resolve()
    now = datetime.now(_ET).isoformat(timespec="seconds")
    rep = {"calls": 0, "written": 0, "skipped": 0, "errors": []}
    for r in rows:
        if r["job"] == "bill":
            path = root / ("bill_%s.json" % bill_series)
            if path.exists():
                rep["skipped"] += 1
                continue
            rep["calls"] += 1
            got = fetch_bill(bill_series, http=fred_http)
            if got.get("result") != "found":
                rep["errors"].append("bill %s: %s" % (bill_series, got.get("error")))
                continue
            got["fetched_at"] = now
            rep["written"] += _write_new(path, got)
        elif r["job"] == "etf_div":
            for t in r["tickers"]:
                path = root / "etf_dividends" / ("%s.json" % t)
                if path.exists():
                    rep["skipped"] += 1
                    continue
                rep["calls"] += 1
                got = fetch_ticker_dividends(t, http=http)
                if got.get("result") != "found":
                    rep["errors"].append("etf_div %s: %s" % (t, got.get("error")))
                    continue
                got["fetched_at"] = now
                rep["written"] += _write_new(path, got)
        elif r["job"] == "corp":
            for d in corp_days(as_of, stored_since, holidays)["to_read"]:
                path = root / "corp" / ("%s.json" % d.isoformat())
                if path.exists():
                    rep["skipped"] += 1
                    continue
                rep["calls"] += len(_ca().READS)
                got = fetch_corp_day(d, http=http)
                if got.get("result") != "found":
                    rep["errors"].append("corp %s: %s" % (d.isoformat(), got.get("error")))
                    continue
                got["date"], got["fetched_at"] = d.isoformat(), now
                rep["written"] += _write_new(path, got)
    return rep


# ───────────────────────────────────────────── CLI
def _date(s: str) -> date:
    return date.fromisoformat(s)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Antonacci data jobs. Dry run unless --approved.")
    p.add_argument("--jobs", default=",".join(JOBS), help="comma list of: %s" % ", ".join(JOBS))
    p.add_argument("--as-of", type=_date, default=None, help="last session of the 12-1 window (default: today ET)")
    p.add_argument("--stored-since", type=_date, default=None,
                   help="first day already in the house corp store (sessions from it on are not re-read)")
    p.add_argument("--bill-series", default=DEFAULT_BILL_SERIES, help="one of: %s" % ", ".join(BILL_SERIES))
    p.add_argument("--approved", action="store_true", help="make the reads (only after Ajay confirms the budget)")
    p.add_argument("--out", default=None, help="study folder outside the repo (approved runs only)")
    return p


def main(argv: Optional[Sequence[str]] = None, *, http=None, fred_http=None, holidays: Optional[set] = None) -> int:
    a = build_parser().parse_args(argv)
    jobs = [j.strip() for j in a.jobs.split(",") if j.strip()]
    bad = [j for j in jobs if j not in JOBS]
    if bad:
        print("refused: unknown or not-offered job(s): %s" % ", ".join(bad))
        for j in bad:
            if j in REFUSED_JOBS:
                print("  " + REFUSED_JOBS[j])
        return 2
    if a.bill_series not in BILL_SERIES:
        print("refused: bill series %r is not one of the documented ids (%s); no call made"
              % (a.bill_series, ", ".join(BILL_SERIES)))
        return 2
    as_of = a.as_of or datetime.now(_ET).date()
    rows = plan(as_of, a.stored_since, jobs, a.bill_series, holidays)
    print(render_plan(rows, a.approved))
    if not a.approved:
        return 0
    why = check_out_dir(a.out)
    if why:
        print("refused: " + why)
        return 2
    rep = run_approved(rows, a.out, bill_series=a.bill_series, as_of=as_of, stored_since=a.stored_since,
                       http=http, fred_http=fred_http, holidays=holidays)
    print("calls %d · files written %d · kept (already there) %d · errors %d"
          % (rep["calls"], rep["written"], rep["skipped"], len(rep["errors"])))
    for e in rep["errors"]:
        print("  error: " + e)
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
