"""Quality + low-vol measure-study — the DATA half (QD). Every byte of I/O lives here.

Spec: the qlv design, revision 2 (2026-12-11), §3.2 (identity: CIK -> price chain), §3.5 (the NBBO
sampler), §3.9 (signatures and the `panel.pkl` contract), the as-filed reader and the v1 reader for
today's list. The arithmetic half is `scripts/quality_lowvol_study.py` (QS); the two meet only at
`panel.pkl`.

WHAT IT BUILDS
  A delisting-inclusive, CIK-keyed daily panel straight from Massive (2009-01-02 -> as_of) for every
  non-financial company with an as-filed annual report in the vX snapshot. A ticker string is NOT a
  company: segments are cut at holes longer than `prices.SPLICE_MAX_GAP_DAYS`; inside a segment the
  dated reference is asked at the FIRST and LAST bar and bisected on a disagreement; a change of owner
  is cut at the largest unadjusted move inside `prices.SPLICE_MAX_GAP_DAYS` calendar days before the
  reference flip (the reference lags 0-2 sessions and never led, P13). Stretches of one CIK join into a
  chain when `prices.splice_history` accepts the join; one chain-continuous adjusted close (`adjc`)
  per chain feeds every return.

READ-ONLY. No pymongo, no `prices.load_prices`, no cache writes, no `share_basis._sec_wait` (its
shared pacer writes Mongo). Network functions all take `get=` so the tests pass a fake.
Never logs a raw transport exception (the key leak of 2026-06-11): only the exception's type name.
"""
from __future__ import annotations

import bisect
import glob
import gzip
import json
import logging
import os
import pickle
import re
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from massive_keys import stocks_key  # noqa: E402
from sepa import massive_fundamentals as MF  # noqa: E402
from sepa import prices  # noqa: E402
from short_interest import share_basis as SB  # noqa: E402

log = logging.getLogger("scripts.quality_lowvol_data")
ET = ZoneInfo("America/New_York")

# ── transport constants (engineering, not rules) ─────────────────────────────────────────────────
BASE = "https://api.massive.com"
WORKERS = 4
BARS_FROM = "2009-01-01"
HTTP_TIMEOUT_SEC = 20
ASFILED_PACE_SEC = 4 * SB.SB_SEC_MIN_INTERVAL_SEC
# the `companyconcept` family of `SB.SEC_CONCEPT_URL`, on the us-gaap taxonomy
SEC_CONCEPT_FMT = SB.SEC_CONCEPT_URL.split("/dei/")[0] + "/us-gaap/%s.json"
BENCH = ("SPY", "BIL", "RSP", "IWB", "IWM", "USMV", "SPLV", "QUAL")
REF_NONE = "REF_NONE"          # a reference record with cik None (an ETF, a fund)
REF_MISSING = "REF_MISSING"    # 404 on that date — a coverage boundary, not a company
STATEMENTS = ("income_statement", "balance_sheet")
# the QD -> QS contract (design §3.9): no raw `adj`, no adjusted volume, no `alive_at_end`
PANEL_KEYS = ("days", "cik", "identity", "end_kind", "survivor", "adjc", "unadj", "vol", "tr", "pr", "ticker_at",
              "listing_type", "glitch_days", "gap_days", "split_days", "bench", "fund", "meta",
              "end_kind_alt", "survivor_alt", "otc_handoff", "name_mismatch")
# STUDY rules (audit 12-12; not trading gates; HIS CALL to flip — each is printed by stage panel and its
# other side is a sensitivity line in the results):
OTC_HANDOFF_AS_DELIST = True   # a chain that ends at a handoff cut INTO REF_NONE (the ticker kept trading on a
#                                listing the dated reference ties to no company: the OTC line of audit 12-12 D8)
#                                is `delisted` (the -100% bound applies, never a survivor); False = `handoff_end`
# analyst choices (design §3.13; audit 12-12 defect 2) for "do two company names agree" — lenient on purpose:
# only a clean disagreement (Yahoo! Inc. vs FIELDPOINT PETROLEUM CORP) excludes a chain.
NAME_LEGAL = frozenset({            # legal forms and listing words: dropped from every name
    "inc", "incorporated", "corp", "corporation", "cp", "co", "company", "companies", "ltd", "limited", "plc",
    "llc", "lp", "llp", "the", "of", "and", "de", "nv", "sa", "ag", "se", "class", "cl", "common", "com", "stock",
    "stk", "shares", "share", "sh", "shs", "ordinary", "ord", "new", "adr", "ads", "sponsored", "depositary",
    "repstg", "representing", "each", "warrant", "warrants", "ws", "units", "rights", "wi", "ex",
    "distribution"})
NAME_GENERIC = frozenset({          # generic words: never decide alone (used only when a name has nothing else)
    "holdings", "holding", "group", "grp", "international", "intl", "technologies", "technology", "systems", "sys",
    "industries", "enterprises", "global", "american", "america", "amer", "national", "united", "first",
    "general", "energy", "resources", "pharmaceuticals", "therapeutics", "communications", "services", "svcs",
    "solutions", "brands", "partners", "capital", "financial", "bancorp", "health", "healthcare", "medical",
    "software", "networks", "petroleum", "oil", "gas", "us", "usa", "trust", "fund", "etf"})
NAME_TOKEN_MIN = 3             # a prefix / abbreviation shorter than this never makes two words agree
NAME_EDIT_MIN_LEN = 4          # two words this long or longer agree at one edit (Delel / Delek, QUICKSILVER)

_sleep = time.sleep            # swapped out by the tests
_local = threading.local()


class TransportError(RuntimeError):
    """The provider did not answer (status, transport) — never read as "no data"."""


class SecStop(RuntimeError):
    """sec.gov said 403 / 429: the audit stops at once, no further read."""


# ── vX snapshot ──────────────────────────────────────────────────────────────────────────────────
def _val(block: dict, line: str, unit: Optional[str] = None):
    x = (block or {}).get(line)
    if not isinstance(x, dict):
        return None
    v = x.get("value")
    if v is None:
        return None
    if unit is not None and str(x.get("unit") or "") != unit:
        return "__unit__"
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if np.isfinite(v) else None


def _vx_files(vx_dir) -> list:
    d = Path(vx_dir)
    return sorted(glob.glob(str(d / "pages" / "*.json.gz"))) + sorted(glob.glob(str(d / "topup" / "*.json.gz")))


def gross_profit_of(inc: dict) -> tuple:
    """(gp, src, dropped_above_rev). The tag wins; revenues - cost_of_revenue only when it is absent;
    a gross profit above revenues (when revenues is present) is dropped."""
    gp = _val(inc, "gross_profit", "USD")
    rev = _val(inc, "revenues", "USD")
    rev = None if rev == "__unit__" else rev
    src = None
    if gp is not None and gp != "__unit__":
        src = "tag"
    else:
        gp = None
        cor = _val(inc, "cost_of_revenue", "USD")
        if rev is not None and cor is not None and cor != "__unit__":
            gp, src = rev - cor, "derived"
    if gp is not None and rev is not None and gp > rev:
        return None, None, True
    return gp, src, False


def parse_vx(vx_dir) -> dict:
    """{"fund": {cik: {"sic": [(filing, sic)], "name", "fy": [(filing, end, start, gp|None, gp_src, assets)],
    "shares": [(filing, end, diluted)], "claims": [(filing, (tickers,))]}}, "manifest", "counts"}.
    Dated rows only; filing >= period end; a FY row needs assets > 0 in USD. Duplicates across
    pages/ and topup/ collapse on the manifest's row key."""
    vx_dir = Path(vx_dir)
    manifest = json.loads((vx_dir / "manifest.json").read_text()) if (vx_dir / "manifest.json").exists() else {}
    key_fields = manifest.get("row_key_fields") or ["cik", "timeframe", "fiscal_year", "fiscal_period",
                                                    "start_date", "end_date", "filing_date"]
    seen = set()
    fund: dict = {}
    c = {"rows_read": 0, "duplicates": 0, "null_dated": 0, "filed_before_end": 0, "fy_rows": 0,
         "fy_nonusd_or_no_assets": 0, "gp_above_revenues": 0, "gp_tag": 0, "gp_derived": 0, "gp_none": 0,
         "share_rows": 0, "claim_rows": 0}
    for f in _vx_files(vx_dir):
        obj = json.load(gzip.open(f))
        rows = obj.get("results") if isinstance(obj, dict) else obj
        for r in rows or []:
            c["rows_read"] += 1
            k = tuple(str(r.get(x)) for x in key_fields)
            if k in seen:
                c["duplicates"] += 1
                continue
            seen.add(k)
            fd, ed = r.get("filing_date"), r.get("end_date")
            if not fd:
                c["null_dated"] += 1
                continue
            fd, ed = str(fd)[:10], (str(ed)[:10] if ed else None)
            if ed and fd < ed:
                c["filed_before_end"] += 1
                continue
            cik = str(r.get("cik") or "").zfill(10)
            if not cik.strip("0"):
                continue
            ent = fund.setdefault(cik, {"sic": [], "name": None, "names": [], "fy": [], "shares": [], "claims": []})
            if r.get("company_name"):
                ent["name"] = r.get("company_name")
                if r.get("company_name") not in ent["names"]:
                    ent["names"].append(r.get("company_name"))
            if r.get("sic"):
                ent["sic"].append((fd, str(r.get("sic"))))
            tick = tuple(str(t) for t in (r.get("tickers") or ()) if t)
            if tick:
                ent["claims"].append((fd, tick))
                c["claim_rows"] += 1
            fin = r.get("financials") or {}
            inc, bs = fin.get("income_statement") or {}, fin.get("balance_sheet") or {}
            dsh = _val(inc, "diluted_average_shares")
            if dsh is not None and dsh != "__unit__" and dsh > 0 and ed:
                ent["shares"].append((fd, ed, float(dsh)))
                c["share_rows"] += 1
            if r.get("timeframe") == "annual" and ed:
                assets = _val(bs, "assets", "USD")
                if assets is None or assets == "__unit__" or assets <= 0:
                    c["fy_nonusd_or_no_assets"] += 1
                    continue
                gp, src, above = gross_profit_of(inc)
                if above:
                    c["gp_above_revenues"] += 1
                c["gp_tag" if src == "tag" else "gp_derived" if src == "derived" else "gp_none"] += 1
                st = str(r.get("start_date"))[:10] if r.get("start_date") else None
                ent["fy"].append((fd, ed, st, gp, src, float(assets)))
                c["fy_rows"] += 1
    for ent in fund.values():
        ent["sic"].sort()
        ent["fy"].sort(key=lambda x: (x[0], x[1]))
        ent["shares"].sort(key=lambda x: (x[0], x[1]))
        ent["claims"].sort()
        ent["names"].sort()
    c["ciks"] = len(fund)
    return {"fund": fund, "manifest": manifest, "counts": c}


def vx_names(vx_dir) -> dict:
    """{cik: sorted every company_name the vX rows carry} — every name a CIK filed under (renames kept:
    HANSEN NATURAL / Monster Beverage). The names-only pass for a fund.pkl written before `names` existed."""
    out: dict = {}
    for f in _vx_files(vx_dir):
        obj = json.load(gzip.open(f))
        rows = obj.get("results") if isinstance(obj, dict) else obj
        for r in rows or []:
            cik = str(r.get("cik") or "").zfill(10)
            nm = r.get("company_name")
            if cik.strip("0") and nm:
                out.setdefault(cik, set()).add(str(nm))
    return {c: sorted(v) for c, v in out.items()}


# ── names (audit 12-12 defect 2: the reference can tie a ticker to the wrong CIK — YHOO -> FieldPoint) ──
def name_words(name) -> list:
    """Lower-case words of a company name in order: '&' joins (AT&T -> att, C&J -> cj), EDGAR's /ST/ tag and
    `NAME_LEGAL` words dropped, one-letter words dropped."""
    s = str(name or "").lower().replace("&", "")
    s = re.sub(r"/[a-z]{2,3}/", " ", s)
    return [t for t in re.findall(r"[a-z0-9]+", s) if len(t) >= 2 and t not in NAME_LEGAL]


def _compacts(name) -> tuple:
    """(every letter and digit; the same without `NAME_LEGAL` words) — single letters kept (R F INDUSTRIES)."""
    s = str(name or "").lower().replace("&", "")
    s = re.sub(r"/[a-z]{2,3}/", " ", s)
    ws = re.findall(r"[a-z0-9]+", s)
    return "".join(ws), "".join(w for w in ws if w not in NAME_LEGAL)


def _osa_le1(a: str, b: str) -> bool:
    """Optimal-string-alignment distance <= 1 (one insert, delete, substitution or adjacent swap)."""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        return len(d) <= 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def _subseq(short: str, long_: str) -> bool:
    it = iter(long_)
    return all(ch in it for ch in short)


def _words_agree(a: str, b: str) -> bool:
    """Equal; a `NAME_TOKEN_MIN`+ prefix; an abbreviation (same first letter, the shorter a subsequence of the
    longer: STL / steel, HLDGS / holdings); or one edit apart when both are `NAME_EDIT_MIN_LEN`+ long."""
    if a == b:
        return True
    sh, lo = (a, b) if len(a) <= len(b) else (b, a)
    if len(sh) >= NAME_TOKEN_MIN and (lo.startswith(sh) or (sh[0] == lo[0] and _subseq(sh, lo))):
        return True
    return len(sh) >= NAME_EDIT_MIN_LEN and _osa_le1(a, b)


def _initials_agree(words_a: list, words_b: list) -> bool:
    """A word of one name spells the initials of the other (GE / General Electric) or starts with its first
    `NAME_TOKEN_MIN` initials (Wabtec / Westinghouse Air Brake Technologies)."""
    for wa, wb in ((words_a, words_b), (words_b, words_a)):
        ini = "".join(w[0] for w in wb)
        if len(ini) < 2:
            continue
        for t in wa:
            if t == ini or (len(ini) >= NAME_TOKEN_MIN and len(t) >= NAME_TOKEN_MIN and t.startswith(ini[:NAME_TOKEN_MIN])):
                return True
    return False


def names_agree(ref_name, vx_names) -> bool:
    """True when the reference name agrees with ANY name the CIK filed under: a distinctive word (not
    `NAME_GENERIC`) agrees with one of the other's (`_words_agree`); or, when either name has only generic
    words, the two word sequences agree word by word; or the initials rule; or one compacted name starts
    with the other (`_compacts`, single letters kept). Lenient: only a clean disagreement is False."""
    if not _compacts(ref_name)[0]:
        return False
    wa = name_words(ref_name)
    da = [w for w in wa if w not in NAME_GENERIC]
    for v in vx_names or []:
        wb = name_words(v)
        db = [w for w in wb if w not in NAME_GENERIC]
        if da and db and any(_words_agree(x, y) for x in da for y in db):
            return True
        if (not da or not db) and wa and len(wa) == len(wb) and all(_words_agree(x, y) for x, y in zip(wa, wb)):
            return True
        if _initials_agree(wa, wb):
            return True
        for ca, cb in zip(_compacts(ref_name), _compacts(v)):
            if min(len(ca), len(cb)) >= NAME_TOKEN_MIN and (ca.startswith(cb) or cb.startswith(ca)):
                return True
    return False


def _is_fin(sic) -> bool:
    return bool(sic) and str(sic)[:1] == "6"


def usable_ciks(fund: dict) -> list:
    """>= 1 FY row (assets > 0, USD) and an SIC that is not 6xxx (a CIK with no SIC stays).
    Gross profit is NOT required (universe W)."""
    out = []
    for cik, ent in fund.items():
        if not ent.get("fy"):
            continue
        sics = [s for _, s in ent.get("sic") or []]
        if sics and all(_is_fin(s) for s in sics):
            continue
        out.append(cik)
    return sorted(out)


# ── transport ────────────────────────────────────────────────────────────────────────────────────
def _session():
    s = getattr(_local, "s", None)
    if s is None:
        import requests
        s = requests.Session()
        s.headers["Authorization"] = "Bearer " + (stocks_key() or "")
        _local.s = s
    return s


def http_get(path: str, params: Optional[dict] = None, *, session=None) -> tuple:
    """(status, json). Bearer auth; retries only `MF.RETRY_STATUSES`, at most `MF.MAX_ATTEMPTS`
    attempts, backing off `MF.BACKOFF_SEC` doubled (a Retry-After honoured up to
    `MF.MAX_RETRY_AFTER_SEC`). A transport failure is (-1, {}) and logs only the exception's type."""
    s = session or _session()
    url = path if str(path).startswith("http") else BASE + path
    status, body = -1, {}
    for attempt in range(int(MF.MAX_ATTEMPTS)):
        try:
            r = s.get(url, params=params, timeout=HTTP_TIMEOUT_SEC)
        except Exception as exc:          # never the text: requests embeds the URL (and a key)
            log.warning("qlv http %s failed: %s", path.split("?")[0][:80] if isinstance(path, str) else "?",
                        type(exc).__name__)
            status, body = -1, {}
        else:
            status = int(r.status_code)
            if status == 200:
                try:
                    return 200, (r.json() or {})
                except ValueError:
                    return -1, {}
            if status not in MF.RETRY_STATUSES:
                try:
                    body = r.json() or {}
                except ValueError:
                    body = {}
                return status, body
            ra = None
            try:
                ra = float((r.headers or {}).get("Retry-After"))
            except (TypeError, ValueError):
                ra = None
            if attempt + 1 < int(MF.MAX_ATTEMPTS):
                wait = MF.BACKOFF_SEC * (2 ** attempt)
                if ra is not None:
                    wait = min(max(wait, ra), MF.MAX_RETRY_AFTER_SEC)
                _sleep(wait)
            continue
        if attempt + 1 < int(MF.MAX_ATTEMPTS):
            _sleep(MF.BACKOFF_SEC * (2 ** attempt))
    return status, body


def _paged(path: str, params: dict, *, get) -> list:
    """Every `results` row, following next_url. Raises TransportError on a non-200 (404 -> [])."""
    out, url, p = [], path, dict(params)
    for _ in range(200):
        st, j = get(url, p)
        if st == 404:
            return out
        if st != 200:
            raise TransportError(f"{path.split('?')[0]} -> {st}")
        out.extend(j.get("results") or [])
        nxt = j.get("next_url")
        if not nxt:
            return out
        url, p = nxt, {}
    return out


def _day_of_ms(ms) -> str:
    """The session a daily bar belongs to = the UTC calendar date of its stamp. Massive stamps a daily
    bar at 04:00 / 05:00 UTC (00:00 ET), 13:00 UTC (OTC) and, in the week of 2026-12-07, 02:00 UTC;
    converting to ET moved that week back one day (a Sunday 12-06 bar, the 12-11 close stored as 12-10)."""
    return datetime.fromtimestamp(int(ms) / 1000.0, tz=timezone.utc).date().isoformat()


def listing_by_cik(cik: str, *, get=http_get) -> list:
    """[{"ticker","type","active","delisted_utc"}] — active and delisted listings of one CIK."""
    out = []
    for active in ("true", "false"):
        rows = _paged("/v3/reference/tickers", {"cik": cik, "active": active, "limit": 1000}, get=get)
        for r in rows:
            if not r.get("ticker"):
                continue
            out.append({"ticker": str(r.get("ticker")), "type": r.get("type"),
                        "active": bool(r.get("active")), "delisted_utc": r.get("delisted_utc")})
    return out


def fetch_bars(ticker: str, adjusted: bool, *, start: str, end: str, get=http_get) -> Optional[pd.DataFrame]:
    """Daily bars on one basis: columns date (the session, `_day_of_ms`), open, close, volume; rows with a
    non-positive close / open / volume dropped (the `prices._fetch_massive` filter). None = no bars.
    Raises TransportError when the provider did not answer."""
    path = f"/v2/aggs/ticker/{quote(ticker, safe='.')}/range/1/day/{start}/{end}"
    rows = _paged(path, {"adjusted": "true" if adjusted else "false", "sort": "asc", "limit": 50000}, get=get)
    if not rows:
        return None
    df = pd.DataFrame({"date": [_day_of_ms(x.get("t")) for x in rows],
                       "open": [float(x.get("o") or 0) for x in rows],
                       "close": [float(x.get("c") or 0) for x in rows],
                       "volume": [float(x.get("v") or 0) for x in rows]})
    df = df[(df["close"] > 0) & (df["open"] > 0) & (df["volume"] > 0)]
    df = df.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
    return df if len(df) else None


def fetch_dividends(ticker: str, *, get=http_get) -> list:
    """[(ex_date, cash)] as declared (not split-adjusted, P8); follows next_url."""
    rows = _paged("/v3/reference/dividends", {"ticker": ticker, "limit": 1000}, get=get)
    out = []
    for r in rows:
        ex, cash = r.get("ex_dividend_date"), r.get("cash_amount")
        try:
            cash = float(cash)
        except (TypeError, ValueError):
            continue
        if ex and cash > 0:
            out.append((str(ex)[:10], cash))
    return sorted(out)


def fetch_splits(ticker: str, *, get=http_get) -> list:
    """[(execution_date, split_from, split_to)] — every record Massive applies (P7, P18)."""
    rows = _paged("/v3/reference/splits", {"ticker": ticker, "limit": 1000}, get=get)
    out = []
    for r in rows:
        try:
            out.append((str(r.get("execution_date"))[:10], float(r.get("split_from")), float(r.get("split_to"))))
        except (TypeError, ValueError):
            continue
    return sorted(out)


def ref_dated(ticker: str, day: str, *, get=http_get) -> Optional[dict]:
    """{"key": cik | REF_NONE | REF_MISSING, "type", "name"}; None = transport failure (never a guess)."""
    st, j = get(f"/v3/reference/tickers/{quote(ticker, safe='.')}", {"date": day})
    if st == 404:
        return {"key": REF_MISSING, "type": None, "name": None}
    if st != 200:
        return None
    r = j.get("results") or {}
    cik = r.get("cik")
    return {"key": (str(cik).zfill(10) if cik else REF_NONE), "type": r.get("type"), "name": r.get("name")}


# ── identity ─────────────────────────────────────────────────────────────────────────────────────
def _d(s) -> date:
    return date.fromisoformat(str(s)[:10])


def segments(dates) -> list:
    """[(i0, i1)] inclusive; cut where two consecutive bars are more than
    `prices.SPLICE_MAX_GAP_DAYS` calendar days apart (read at call time)."""
    n = len(dates)
    if n == 0:
        return []
    gap = prices.SPLICE_MAX_GAP_DAYS
    out, start = [], 0
    for i in range(1, n):
        if (_d(dates[i]) - _d(dates[i - 1])).days > gap:
            out.append((start, i - 1))
            start = i
    out.append((start, n - 1))
    return out


def handoff_cut(dates, unadj_close, i_flip: int, *, floor_i: int) -> int:
    """The bar t (floor_i < t <= i_flip, date[i_flip] - date[t] <= `prices.SPLICE_MAX_GAP_DAYS`)
    with the largest max(u[t]/u[t-1], u[t-1]/u[t]) on unadjusted closes; ties -> the latest."""
    gap = prices.SPLICE_MAX_GAP_DAYS
    best_t, best_r = i_flip, -1.0
    t = i_flip
    while t > floor_i and t >= 1 and (_d(dates[i_flip]) - _d(dates[t])).days <= gap:
        a, b = float(unadj_close[t]), float(unadj_close[t - 1])
        r = max(a / b, b / a) if a > 0 and b > 0 else 1.0
        if r > best_r:
            best_t, best_r = t, r
        t -= 1
    return best_t


def _ratio(u, t) -> float:
    a, b = float(u[t]), float(u[t - 1]) if t >= 1 else float(u[t])
    return round(max(a / b, b / a), 4) if a > 0 and b > 0 else float("nan")


def stretches(ticker: str, dates, unadj_close, seg: tuple, *, ref: Callable) -> tuple:
    """([(i0, i1, key)], [cut rows]) for one segment. The reference is asked at the first and last
    bar; a disagreement is bisected until each change of key sits between two consecutive bars (a
    third key at a midpoint -> both halves bisected). A company change is cut by `handoff_cut`; a
    change into / out of REF_MISSING is cut at the flip bar, no price search. Raises TransportError
    when any reference read fails (the ticker then gets no stretch)."""
    i0, i1 = seg
    memo: dict = {}
    types: dict = {}

    def k(i):
        if i not in memo:
            a = ref(ticker, dates[i])
            if a is None:
                raise TransportError(f"reference {ticker} {dates[i]}")
            memo[i] = a["key"]
            types[i] = a.get("type")
        return memo[i]

    def changes(a, ka, b, kb):
        if ka == kb:
            return []
        if b == a + 1:
            return [(a, ka, kb)]
        m = (a + b) // 2
        km = k(m)
        return changes(a, ka, m, km) + changes(m, km, b, kb)

    ka = k(i0)
    kb = k(i1) if i1 != i0 else ka
    ch = changes(i0, ka, i1, kb)
    out, cuts, start, cur = [], [], i0, ka
    for i, kbef, kaft in ch:
        if kbef == REF_MISSING or kaft == REF_MISSING:
            cut = i + 1
        else:
            cut = handoff_cut(dates, unadj_close, i + 1, floor_i=start)
            cuts.append({"ticker": ticker, "flip_day": dates[i + 1], "cut_day": dates[cut],
                         "prev_day": dates[cut - 1], "ratio": _ratio(unadj_close, cut),
                         "key_before": kbef, "key_after": kaft})
        if cut > start:
            out.append((start, cut - 1, cur))
        start, cur = cut, kaft
    out.append((start, i1, cur))
    return out, cuts


def claimants(ticker: str, first: str, last: str, claims_by_ticker: dict) -> list:
    """Usable CIKs whose dated vX row carries `ticker` with a filing date inside [first, last]."""
    out = []
    for cik, filings in (claims_by_ticker.get(ticker) or {}).items():
        if any(first <= f <= last for f in filings):
            out.append(cik)
    return sorted(out)


def owner(cik: str, ticker: str, stretch: dict, *, is_last: bool, listing: list, claims: dict) -> Optional[str]:
    """Evidence that `stretch` (keys "key", "first", "last") of `ticker` belongs to `cik`:
    "ref" (the dated reference names this CIK), "listing" (REF_MISSING, the ticker's last stretch, the
    by-CIK listing names it active or delisted within `SPLICE_MAX_GAP_DAYS` of its last bar),
    "vx_claim" (REF_MISSING, this CIK's dated vX row carries the ticker inside the stretch and no
    other usable CIK's row does), else None. `claims` = {ticker: {cik: [filing dates]}}."""
    key = stretch["key"]
    if key == REF_NONE:
        return None
    if key != REF_MISSING:
        return "ref" if key == cik else None
    if is_last:
        for row in listing or []:
            if row.get("ticker") != ticker:
                continue
            if row.get("active"):
                return "listing"
            du = row.get("delisted_utc")
            if du:
                try:
                    if abs((_d(du) - _d(stretch["last"])).days) <= prices.SPLICE_MAX_GAP_DAYS:
                        return "listing"
                except ValueError:
                    pass
    cl = claimants(ticker, stretch["first"], stretch["last"], claims)
    if cl == [cik]:
        return "vx_claim"
    return None


# ── storage ──────────────────────────────────────────────────────────────────────────────────────
def _safe(t: str) -> str:
    """A file stem that stays unique on a case-insensitive mount (/out is a macOS bind mount): each
    lowercase letter is written as '~' + the letter, so ACIW -> 'ACIW' and ACIw -> 'ACI~w' never share a
    file. Tickers carry no '~', so the stem decodes back."""
    return "".join("~" + ch if ch.islower() else ch for ch in t.replace("/", "_").replace(" ", "_"))


def _npz_path(out_dir, ticker) -> Path:
    return Path(out_dir) / "px" / f"{_safe(ticker)}.npz"


def _stored_ticker(p: Path) -> Optional[str]:
    """The ticker a px file says it holds (None = unreadable)."""
    try:
        with np.load(p, allow_pickle=False) as z:
            return str(json.loads(str(z["meta"])).get("ticker"))
    except (OSError, ValueError, KeyError):
        return None


def fetch_ticker(ticker: str, *, start: str, end: str, get=http_get, refs: bool = True) -> dict:
    """Both bases, dividends, splits, and (refs=True) the stretches of every segment."""
    ua = fetch_bars(ticker, False, start=start, end=end, get=get)
    aa = fetch_bars(ticker, True, start=start, end=end, get=get)
    if ua is None or aa is None:
        return {"ticker": ticker, "dates": [], "ou": [], "cu": [], "vu": [], "ca": [],
                "divs": [], "splits": [], "stretches": [], "cuts": [], "types": {}, "refs": {}}
    m = ua.merge(aa[["date", "close"]].rename(columns={"close": "ca"}), on="date", how="inner")
    dates = m["date"].tolist()
    divs = fetch_dividends(ticker, get=get)
    spl = fetch_splits(ticker, get=get)
    st_all, cuts_all, types, ref_reads = [], [], {}, {}
    if refs:
        def ref(t, d):
            a = ref_dated(t, d, get=get)
            if a is not None:
                types[d] = a.get("type")
                ref_reads[d] = [a.get("key"), a.get("name")]
            return a
        u = m["close"].to_numpy(float)
        for seg in segments(dates):
            s, c = stretches(ticker, dates, u, seg, ref=ref)
            st_all.extend([list(x) for x in s])
            cuts_all.extend(c)
    return {"ticker": ticker, "dates": dates, "ou": m["open"].tolist(), "cu": m["close"].tolist(),
            "vu": m["volume"].tolist(), "ca": m["ca"].tolist(), "divs": divs, "splits": spl,
            "stretches": st_all, "cuts": cuts_all, "types": types, "refs": ref_reads}


def save_ticker(out_dir, rec: dict) -> None:
    p = _npz_path(out_dir, rec["ticker"])
    p.parent.mkdir(parents=True, exist_ok=True)
    meta = {k: rec[k] for k in ("ticker", "divs", "splits", "stretches", "cuts", "types")}
    meta["refs"] = rec.get("refs") or {}          # {read day: [key, reference name]} (audit 12-12 defect 2)
    tmp = p.with_name(p.stem + ".tmp.npz")
    np.savez(tmp, dates=np.array(rec["dates"], dtype="U10"), ou=np.array(rec["ou"], dtype=np.float64),
             cu=np.array(rec["cu"], dtype=np.float64), vu=np.array(rec["vu"], dtype=np.float64),
             ca=np.array(rec["ca"], dtype=np.float64), meta=np.array(json.dumps(meta)))
    os.replace(tmp, p)


def load_ticker(out_dir, ticker: str) -> Optional[dict]:
    p = _npz_path(out_dir, ticker)
    if not p.exists():
        return None
    z = np.load(p, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    if str(meta.get("ticker")) != ticker:          # another ticker's file (a case collision): never read
        return None
    return {**meta, "dates": [str(x) for x in z["dates"]], "ou": z["ou"], "cu": z["cu"], "vu": z["vu"], "ca": z["ca"]}


def _stride_pick(items: list, limit: Optional[int]) -> list:
    """A stride across the sorted list, never the first N."""
    if limit is None or limit >= len(items):
        return list(items)
    step = max(1, len(items) // max(1, int(limit)))
    return list(items[::step])[: int(limit)]


def fetch_all(fund: dict, out_dir, *, end: str, workers: int = WORKERS, limit: Optional[int] = None,
              get=http_get) -> dict:
    """Resume-safe: `px/<ticker>.npz` + `listings.jsonl` + `identity.json`. A ticker already on disk
    is not requested again; a failed ticker is listed in identity["failed"], never silently missing.
    `limit` = a stride of usable CIKs (smoke)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    usable = _stride_pick(usable_ciks(fund), limit)
    lpath = out / "listings.jsonl"
    listings: dict = {}
    if lpath.exists():
        for line in lpath.read_text().splitlines():
            try:
                j = json.loads(line)
                listings[j["cik"]] = j["rows"]
            except (ValueError, KeyError):
                continue
    lock = threading.Lock()
    failed_ciks: list = []

    def one_listing(cik):
        if cik in listings:
            return
        try:
            rows = listing_by_cik(cik, get=get)
        except TransportError:
            with lock:
                failed_ciks.append(cik)
            return
        with lock:
            listings[cik] = rows
            with open(lpath, "a") as fh:
                fh.write(json.dumps({"cik": cik, "rows": rows}) + "\n")

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(one_listing, usable))
    cand: dict = {}
    from_vx: dict = {}
    for cik in usable:
        vx_t = {t for _, ts in fund[cik].get("claims") or [] for t in ts}
        li_t = {r["ticker"] for r in listings.get(cik) or []}
        from_vx[cik] = sorted(vx_t)
        cand[cik] = sorted(vx_t | li_t)
    tickers = sorted({t for ts in cand.values() for t in ts})
    failed: dict = {}
    calls = {"done": 0, "skipped": 0}

    def one_ticker(t, refs=True):
        p = _npz_path(out, t)
        if p.exists():
            held = _stored_ticker(p)
            with lock:
                if held == t:
                    calls["skipped"] += 1
                else:                              # never skipped as "on disk": counted as a failure
                    failed[t] = f"file holds {held!r}"
            return
        try:
            rec = fetch_ticker(t, start=BARS_FROM, end=end, get=get, refs=refs)
        except TransportError as exc:
            with lock:
                failed[t] = str(exc)[:120]
            return
        save_ticker(out, rec)
        with lock:
            calls["done"] += 1
            if calls["done"] % 250 == 0:
                print(f"fetch: {calls['done']} tickers", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(lambda t: one_ticker(t, refs=False), BENCH))
        list(ex.map(one_ticker, tickers))
    ident = {"as_of": end, "limit": limit, "usable_ciks": len(usable), "candidates": cand,
             "from_vx": from_vx, "failed": sorted(set(failed) | {t for t in tickers + list(BENCH)
                                                                 if _stored_ticker(_npz_path(out, t)) != t}),
             "failed_reasons": failed, "failed_listing_ciks": sorted(failed_ciks),
             "tickers_n": len(tickers), "fetched_now": calls["done"], "skipped_on_disk": calls["skipped"]}
    (out / "identity.json").write_text(json.dumps(ident, indent=1, sort_keys=True))
    return ident


# ── chains ───────────────────────────────────────────────────────────────────────────────────────
def _frame(st: dict) -> pd.DataFrame:
    return pd.DataFrame({"open": np.asarray(st["ou"], float), "close": np.asarray(st["cu"], float)},
                        index=pd.to_datetime(st["dates"]))


def build_chains(stretches_of_cik: list) -> list:
    """Ordered by first bar. Stretch B joins the chain whose last bar is the latest one BEFORE B's
    first bar when `prices.splice_history` returns a frame longer than B (its own guards decide:
    adjacent sessions, boundary jump <= SPLICE_MAX_JUMP_RATIO). Overlapping stretches stay separate."""
    chains: list = []
    for st in sorted(stretches_of_cik, key=lambda s: (s["dates"][0], s["ticker"])):
        best = None
        for ch in chains:
            if ch[-1]["dates"][-1] < st["dates"][0] and (best is None or ch[-1]["dates"][-1] > best[-1]["dates"][-1]):
                best = ch
        if best is not None:
            joined = prices.splice_history(_frame(best[-1]), _frame(st), label=st["ticker"])
            if joined is not None and len(joined) > len(st["dates"]):
                best.append(st)
                continue
        chains.append([st])
    return chains


def continuous_adj(chain: list) -> np.ndarray:
    """adjc: each earlier stretch A of a join A -> B multiplied by s_B[first] / s_A[last]
    (s = adj / unadj), cumulatively back through the chain; the last stretch unchanged. On a join
    day adjc[t] / adjc[t_prev] equals the unadjusted ratio."""
    mults = [1.0] * len(chain)
    for k in range(len(chain) - 2, -1, -1):
        a, b = chain[k], chain[k + 1]
        s_a = float(a["ca"][-1]) / float(a["cu"][-1])
        s_b = float(b["ca"][0]) / float(b["cu"][0])
        mults[k] = mults[k + 1] * s_b / s_a
    return np.concatenate([np.asarray(st["ca"], float) * m for st, m in zip(chain, mults)])


def end_kinds(chains_by_cik: dict, cuts: list, *, as_of: str, otc_as_delist: Optional[bool] = None) -> dict:
    """{"kind": {chain_id: alive | rename_break | handoff_end | delisted}, "survivor": {cik: bool},
    "otc": {chain ids that end at a cut into REF_NONE}}. A chain is a dict with id, first, last, ticker.
    `cuts` rows carry ticker, prev_day (the old owner's last bar), key_after and ticker_last_day.
    otc_as_delist (default `OTC_HANDOFF_AS_DELIST`, read at call time): an OTC end is `delisted`, never a
    survivor; False = `handoff_end` (a survivor when the ticker still trades)."""
    if otc_as_delist is None:
        otc_as_delist = OTC_HANDOFF_AS_DELIST
    gap = prices.SPLICE_MAX_GAP_DAYS
    at_cut = {(c["ticker"], c["prev_day"]): c for c in cuts}
    kind, surv, otc = {}, {}, set()
    asof = _d(as_of)
    for cik, chains in chains_by_cik.items():
        for ch in chains:
            x = _d(ch["last"])
            if (asof - x).days <= gap:
                kind[ch["id"]] = "alive"
                continue
            nxt = [o for o in chains if o is not ch and 0 < (_d(o["first"]) - x).days <= gap]
            if nxt:
                kind[ch["id"]] = "rename_break"
            elif (ch["ticker"], ch["last"]) in at_cut:
                if at_cut[(ch["ticker"], ch["last"])].get("key_after") == REF_NONE:
                    otc.add(ch["id"])
                    kind[ch["id"]] = "delisted" if otc_as_delist else "handoff_end"
                else:
                    kind[ch["id"]] = "handoff_end"
            else:
                kind[ch["id"]] = "delisted"
        alive = any(kind[c["id"]] == "alive" for c in chains)
        if not alive and chains:
            lastc = max(chains, key=lambda c: c["last"])
            cut = at_cut.get((lastc["ticker"], lastc["last"]))
            alive = (kind[lastc["id"]] == "handoff_end" and cut is not None
                     and (asof - _d(cut.get("ticker_last_day") or "1900-01-01")).days <= gap)
        surv[cik] = bool(alive)
    return {"kind": kind, "survivor": surv, "otc": otc}


def total_returns(adjc, unadj, cash, *, counter: Optional[dict] = None) -> np.ndarray:
    """tr[t] = adjc[t]/adjc[t-1] - 1 + cash[t]/unadj[t-1] over the chain's bars (the first NaN; the
    bar after a hole spans it). A dividend >= the prior unadjusted close is dropped and counted."""
    a, u, c = (np.asarray(x, float) for x in (adjc, unadj, cash))
    tr = np.full(len(a), np.nan)
    if len(a) < 2:
        return tr
    cc = c[1:].copy()
    bad = cc >= u[:-1]
    bad &= cc > 0
    if counter is not None:
        counter["dropped_dividends_n"] = counter.get("dropped_dividends_n", 0) + int(bad.sum())
    cc[bad] = 0.0
    tr[1:] = a[1:] / a[:-1] - 1.0 + cc / u[:-1]
    return tr


def cash_on_bars(dates: list, divs: list, first: str, last: str) -> np.ndarray:
    """Each dividend of the stretch's ticker with first < ex <= last on the first bar on or after ex."""
    cash = np.zeros(len(dates))
    for ex, amt in divs:
        if not (first < ex <= last):
            continue
        i = bisect.bisect_left(dates, ex)
        if i < len(dates):
            cash[i] += float(amt)
    return cash


# ── panel ────────────────────────────────────────────────────────────────────────────────────────
def _claims_by_ticker(fund: dict, usable: set) -> dict:
    out: dict = {}
    for cik in usable:
        for f, ts in fund[cik].get("claims") or []:
            for t in ts:
                out.setdefault(t, {}).setdefault(cik, []).append(f)
    return out


REF_NAMES_FILE = "ref_names.jsonl"


def ref_names_backfill(out_dir, needs: list, *, get=None, workers: int = WORKERS) -> dict:
    """{(ticker, day): {"key", "name"} | None} for each needed read. Resume-safe: answers are appended to
    `<out>/ref_names.jsonl` and never asked again; get=None reads the file only (no network). A transport
    failure stays None (counted by the caller, never a guess)."""
    p = Path(out_dir) / REF_NAMES_FILE
    have: dict = {}
    if p.exists():
        for line in p.read_text().splitlines():
            try:
                j = json.loads(line)
                have[(j["ticker"], j["day"])] = {"key": j.get("key"), "name": j.get("name")}
            except (ValueError, KeyError):
                continue
    todo = sorted({tuple(x) for x in needs} - set(have))
    if get is not None and todo:
        lock = threading.Lock()
        done = [0]

        def one(td):
            a = ref_dated(td[0], td[1], get=get)
            if a is None:
                return
            with lock:
                have[td] = {"key": a.get("key"), "name": a.get("name")}
                with open(p, "a") as fh:
                    fh.write(json.dumps({"ticker": td[0], "day": td[1], "key": a.get("key"), "name": a.get("name")}) + "\n")
                done[0] += 1
                if done[0] % 1000 == 0:
                    print(f"ref names: {done[0]} / {len(todo)}", flush=True)

        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            list(ex.map(one, todo))
    return {tuple(x): have.get(tuple(x)) for x in needs}


def _stretch_ref_names(rec: dict, key: str, first: str, last: str) -> list:
    """Every reference name read on a day inside [first, last] whose answer named `key` (oldest first)."""
    return [kv[1] for d, kv in sorted((rec.get("refs") or {}).items())
            if first <= d <= last and kv and kv[0] == key and kv[1]]


def _chain_name_bad(ch: list, vxn: list) -> Optional[bool]:
    """None = nothing to compare; True = no read name of the chain's "ref" stretches agrees with any vX name."""
    refn = [n for st in ch if st["evidence"] == "ref" for n in st.get("ref_names") or []]
    if not refn or not vxn:
        return None
    return not any(names_agree(r, vxn) for r in refn)


def _vx_names_of(fund: dict, cik: str) -> list:
    ent = fund.get(cik) or {}
    return list(ent.get("names") or ([ent["name"]] if ent.get("name") else []))


def build_panel(out_dir, fund: dict, *, as_of: str, write: bool = True, ref_get=None) -> dict:
    """Reads px/*.npz, listings.jsonl, identity.json; writes panel.pkl (the §3.9 contract).
    ref_get: the transport used to read a missing reference name (None = `ref_names.jsonl` only)."""
    out = Path(out_dir)
    ident = json.loads((out / "identity.json").read_text())
    listings: dict = {}
    lp = out / "listings.jsonl"
    if lp.exists():
        for line in lp.read_text().splitlines():
            try:
                j = json.loads(line)
                listings[j["cik"]] = j["rows"]
            except (ValueError, KeyError):
                continue
    spy = load_ticker(out, "SPY")
    if spy is None or not len(spy["dates"]):
        raise RuntimeError("no SPY bars on disk")
    days = [d for d in spy["dates"] if d <= as_of]
    D = len(days)
    pos = {d: i for i, d in enumerate(days)}
    cand = ident.get("candidates") or {}
    usable = set(cand)
    claims = _claims_by_ticker(fund, usable)
    tickers = sorted({t for ts in cand.values() for t in ts})
    by_cik: dict = {}
    cnt = {"stretches": 0, "ref": 0, "listing": 0, "vx_claim": 0, "unassigned": 0, "ambiguous": 0,
           "missing": 0, "other_cik": 0, "ref_none": 0}
    all_cuts: list = []
    for t in tickers:
        rec = load_ticker(out, t)
        if rec is None or not len(rec["dates"]):
            continue
        dates = rec["dates"]
        ticker_last = dates[-1]
        sts = rec["stretches"]
        for c in rec["cuts"]:
            all_cuts.append({**c, "ticker_last_day": ticker_last})
        seg_last = {}
        for i0, i1, key in sts:
            seg_last[i1] = True
        for j, (i0, i1, key) in enumerate(sts):
            cnt["stretches"] += 1
            first, last = dates[i0], dates[i1]
            is_last = (i1 == len(dates) - 1)
            sd = {"key": key, "first": first, "last": last}
            who, ev = None, None
            if key == REF_MISSING:
                cnt["missing"] += 1
                ccl = claimants(t, first, last, claims)
                for cik in sorted(set([c for c, ts in cand.items() if t in ts])):
                    e = owner(cik, t, sd, is_last=is_last, listing=listings.get(cik), claims=claims)
                    if e == "listing":
                        who, ev = cik, e
                        break
                if who is None:
                    if len(ccl) == 1:
                        who, ev = ccl[0], "vx_claim"
                    elif len(ccl) > 1:
                        cnt["ambiguous"] += 1
            elif key == REF_NONE:
                cnt["ref_none"] += 1
            elif key in usable:
                who, ev = key, owner(key, t, sd, is_last=is_last, listing=None, claims=claims)
            else:
                cnt["other_cik"] += 1
            if who is None:
                cnt["unassigned"] += 1
                continue
            cnt[ev] += 1
            sl = slice(i0, i1 + 1)
            by_cik.setdefault(who, []).append({
                "ticker": t, "evidence": ev, "key": key, "dates": dates[sl],
                "ref_names": _stretch_ref_names(rec, key, first, last) if ev == "ref" else [], "ou": np.asarray(rec["ou"][sl], float),
                "cu": np.asarray(rec["cu"][sl], float), "vu": np.asarray(rec["vu"][sl], float),
                "ca": np.asarray(rec["ca"][sl], float), "divs": rec["divs"], "splits": rec["splits"],
                "type": (rec.get("types") or {}).get(last) or (rec.get("types") or {}).get(first),
                "listing_type": next((r.get("type") for r in listings.get(who) or [] if r.get("ticker") == t), None)})
    # reference names of the "ref" stretches (audit 12-12 defect 2): from the px file, else one dated read at
    # the stretch's last bar; a chain that then disagrees is read again at each stretch's FIRST bar (a rename
    # after the vX snapshot: Modine -> Modexus), and agrees when any of its names agrees
    need = sorted({(st["ticker"], st["dates"][-1]) for sts in by_cik.values() for st in sts
                   if st["evidence"] == "ref" and not st["ref_names"]})
    got = ref_names_backfill(out, need, get=ref_get) if need else {}
    name_cnt = {"from_px": 0, "read": 0, "unread": 0, "key_moved": 0, "first_bar_reads": 0}

    def _take(st, a):
        if a is None or not a.get("name"):
            return "unread"
        if a.get("key") != st["key"]:
            return "key_moved"
        st["ref_names"].append(a["name"])
        return "read"
    for sts in by_cik.values():
        for st in sts:
            if st["evidence"] != "ref":
                continue
            if st["ref_names"]:
                name_cnt["from_px"] += 1
                continue
            name_cnt[_take(st, got.get((st["ticker"], st["dates"][-1])))] += 1
    # chains
    chain_list: list = []
    chains_meta: dict = {}
    logging.getLogger("sepa.prices").setLevel(logging.ERROR)     # a refused join is counted, not logged
    counters = {"dropped_dividends_n": 0}
    rename_breaks: list = []
    first_need, first_of, built = [], {}, {}
    for cik in sorted(by_cik):
        built[cik] = build_chains(by_cik[cik])
        for ch in built[cik]:
            if _chain_name_bad(ch, _vx_names_of(fund, cik)):
                for st in ch:
                    if st["evidence"] == "ref":
                        first_need.append((st["ticker"], st["dates"][0]))
                        first_of.setdefault((st["ticker"], st["dates"][0]), []).append(st)
    if first_need:
        got1 = ref_names_backfill(out, first_need, get=ref_get)
        for td, sts in first_of.items():
            for st in sts:
                if td in got1 and _take(st, got1[td]) == "read":
                    name_cnt["first_bar_reads"] += 1
    for cik in sorted(by_cik):
        chs = built[cik]
        metas = []
        for ch in chs:
            cid = len(chain_list)
            adjc = continuous_adj(ch)
            dts = [d for st in ch for d in st["dates"]]
            unadj = np.concatenate([st["cu"] for st in ch])
            vol = np.concatenate([st["vu"] for st in ch])
            cash = np.concatenate([cash_on_bars(st["dates"], st["divs"], st["dates"][0], st["dates"][-1])
                                   for st in ch])
            chain_list.append({"id": cid, "cik": cik, "stretches": ch, "dates": dts, "adjc": adjc,
                               "unadj": unadj, "vol": vol, "cash": cash})
            metas.append({"id": cid, "first": dts[0], "last": dts[-1], "ticker": ch[-1]["ticker"]})
        chains_meta[cik] = metas
    ek = end_kinds(chains_meta, all_cuts, as_of=as_of, otc_as_delist=OTC_HANDOFF_AS_DELIST)
    ek_alt = end_kinds(chains_meta, all_cuts, as_of=as_of, otc_as_delist=not OTC_HANDOFF_AS_DELIST)
    mism, mism_rows, name_unknown = [], [], 0
    for ch in chain_list:
        vxn = _vx_names_of(fund, ch["cik"])
        bad = _chain_name_bad(ch["stretches"], vxn)
        if bad is None:
            name_unknown += 1
        mism.append(bool(bad))
        if bad:
            refn = [n for st in ch["stretches"] if st["evidence"] == "ref" for n in st.get("ref_names") or []]
            mism_rows.append({"chain": ch["id"], "cik": ch["cik"], "tickers": ">".join(st["ticker"] for st in ch["stretches"]),
                              "first": ch["dates"][0], "last": ch["dates"][-1], "ref_names": sorted(set(refn)),
                              "vx_names": vxn})
    for cik, metas in chains_meta.items():
        for m in metas:
            if ek["kind"][m["id"]] == "rename_break":
                nxt = min((o for o in metas if o["first"] > m["last"]), key=lambda o: o["first"])
                rename_breaks.append({"cik": cik, "from": m["ticker"], "last": m["last"], "to": nxt["ticker"],
                                      "first": nxt["first"]})
    N = len(chain_list)
    adjc_a = np.full((D, N), np.nan, np.float32)
    unadj_a = np.full((D, N), np.nan, np.float32)
    vol_a = np.full((D, N), np.nan, np.float32)
    tr_a = np.full((D, N), np.nan, np.float32)
    pr_a = np.full((D, N), np.nan, np.float32)
    ticker_at, listing_type, glitch, gapd, splitd = {}, {}, {}, {}, {}
    jr = prices.SPLICE_MAX_JUMP_RATIO
    for ch in chain_list:
        n = ch["id"]
        keep = np.array([d in pos for d in ch["dates"]], bool)
        idx = np.array([pos[d] for d, k in zip(ch["dates"], keep) if k], int)
        if not len(idx):
            ticker_at[n], listing_type[n], glitch[n], gapd[n], splitd[n] = [], None, [], [], []
            continue
        a, u, v, c = ch["adjc"][keep], ch["unadj"][keep], ch["vol"][keep], ch["cash"][keep]
        tr = total_returns(a, u, c, counter=counters)
        adjc_a[idx, n], unadj_a[idx, n], vol_a[idx, n], tr_a[idx, n] = a, u, v, tr
        consec = np.zeros(len(idx), bool)
        consec[1:] = np.diff(idx) == 1
        pr = np.full(len(idx), np.nan)
        pr[1:] = 100.0 * (a[1:] / a[:-1] - 1.0)
        pr[~consec] = np.nan
        pr_a[idx, n] = pr
        glitch[n] = [int(idx[t]) for t in range(1, len(idx)) if prices._is_scale_glitch(a[t], a[t - 1])]
        gapd[n] = [int(idx[t]) for t in range(1, len(idx)) if a[t] / a[t - 1] <= 1.0 / jr]
        ta, sp = [], []
        for st in ch["stretches"]:
            i = bisect.bisect_left(days, st["dates"][0])
            if i < D:
                ta.append((int(i), st["ticker"]))
            for ex, f_, t_ in st["splits"]:
                if st["dates"][0] < ex <= st["dates"][-1]:
                    i = bisect.bisect_left(days, ex)
                    if i < D:
                        sp.append((int(i), f_, t_))
        ticker_at[n], splitd[n] = ta, sp
        last = ch["stretches"][-1]
        listing_type[n] = last.get("listing_type") or last.get("type")
    bench = {}
    for b in BENCH:
        rec = load_ticker(out, b)
        arr = np.full(D, np.nan)
        if rec is not None and len(rec["dates"]):
            keep = [i for i, d in enumerate(rec["dates"]) if d in pos]
            dts = [rec["dates"][i] for i in keep]
            a = np.asarray(rec["ca"], float)[keep]
            u = np.asarray(rec["cu"], float)[keep]
            c = cash_on_bars(dts, rec["divs"], "0000-00-00", "9999-99-99")
            arr[[pos[d] for d in dts]] = total_returns(a, u, c)
        bench[b] = arr
    with_chain = set(by_cik)
    recovered = sum(1 for cik in with_chain
                    if not ({st["ticker"] for st in by_cik[cik]} & set((ident.get("from_vx") or {}).get(cik) or [])))
    keep_fund = {c: fund[c] for c in usable if c in fund}
    panel = {
        "days": days, "cik": [ch["cik"] for ch in chain_list],
        "identity": [f"{ch['cik']}:" + ">".join(st["ticker"] for st in ch["stretches"]) for ch in chain_list],
        "end_kind": [ek["kind"][ch["id"]] for ch in chain_list],
        "survivor": np.array([ek["survivor"][ch["cik"]] for ch in chain_list], bool),
        "end_kind_alt": [ek_alt["kind"][ch["id"]] for ch in chain_list],
        "survivor_alt": np.array([ek_alt["survivor"][ch["cik"]] for ch in chain_list], bool),
        "otc_handoff": np.array([ch["id"] in ek["otc"] for ch in chain_list], bool),
        "name_mismatch": np.array(mism, bool),
        "adjc": adjc_a, "unadj": unadj_a, "vol": vol_a, "tr": tr_a, "pr": pr_a,
        "ticker_at": ticker_at, "listing_type": listing_type,
        "glitch_days": glitch, "gap_days": gapd, "split_days": splitd,
        "bench": bench, "fund": keep_fund,
        "meta": {"as_of": as_of, "limit": ident.get("limit"), "manifest": ident.get("manifest"),
                 "counts": cnt,
                 "identity_counts": {"usable_ciks": len(usable), "with_chain": len(with_chain),
                                     "by_evidence": {k: cnt[k] for k in ("ref", "listing", "vx_claim")},
                                     "unassigned_stretches": cnt["unassigned"],
                                     "ambiguous_stretches": cnt["ambiguous"],
                                     "missing_stretches": cnt["missing"],
                                     "recovered_by_cik": recovered,
                                     "unmapped_usable_ciks_n": len(usable - with_chain),
                                     "failed_tickers_n": len(ident.get("failed") or [])},
                 "handoff_cuts": all_cuts, "rename_breaks": rename_breaks,
                 "missing_stretches_n": cnt["missing"], "ambiguous_stretches_n": cnt["ambiguous"],
                 "failed": ident.get("failed") or [], "dropped_dividends_n": counters["dropped_dividends_n"],
                 "chain_evidence": [[st["evidence"] for st in ch["stretches"]] for ch in chain_list],
                 "otc_handoff_as_delist": bool(OTC_HANDOFF_AS_DELIST),
                 "name_mismatches": mism_rows, "name_unknown_chains_n": name_unknown, "ref_name_counts": name_cnt},
    }
    if write:
        tmp = out / "panel.pkl.tmp"
        with open(tmp, "wb") as fh:
            pickle.dump(panel, fh, protocol=4)
        os.replace(tmp, out / "panel.pkl")
    return panel


# ── NBBO (costs) ─────────────────────────────────────────────────────────────────────────────────
def half_spread_bps(bid, ask) -> Optional[float]:
    """(ask - bid) / 2 / mid x 1e4; zero, locked and crossed quotes -> None (orderflow/quotes.py:141)."""
    try:
        b, a = float(bid), float(ask)
    except (TypeError, ValueError):
        return None
    if not (b > 0 and a > 0 and a > b):
        return None
    mid = (a + b) / 2.0
    return (a - b) / 2.0 / mid * 1e4


def nbbo_half_spread_bps(ticker: str, ts_ns: int, *, get=http_get) -> Optional[float]:
    st, j = get(f"/v3/quotes/{quote(ticker, safe='.')}",
                {"timestamp.lte": int(ts_ns), "order": "desc", "sort": "timestamp", "limit": 1})
    if st != 200:
        return None
    rows = j.get("results") or []
    if not rows:
        return None
    return half_spread_bps(rows[0].get("bid_price"), rows[0].get("ask_price"))


def sample_spreads(requests_: list, out_path, *, workers: int = WORKERS, get=http_get) -> dict:
    """requests_ = [(ticker, day_iso, [ts_ns, ...])] -> {(ticker, day_iso): median bps of the instants
    read | None}. Written to `out_path` as json rows."""
    res: dict = {}
    lock = threading.Lock()

    def one(rq):
        t, d, tss = rq
        vals = [v for v in (nbbo_half_spread_bps(t, ts, get=get) for ts in tss) if v is not None]
        with lock:
            res[(t, d)] = float(statistics.median(vals)) if vals else None

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        list(ex.map(one, requests_))
    if out_path:
        Path(out_path).write_text(json.dumps([[t, d, v] for (t, d), v in sorted(res.items())]))
    return res


# ── sec.gov as-filed facts ───────────────────────────────────────────────────────────────────────
_SEC_LAST = [None]
_SEC_LOCK = threading.Lock()


def _sec_requests_get(url: str, *, headers: dict) -> tuple:
    import requests
    try:
        r = requests.get(url, headers=headers, timeout=SB.SB_HTTP_TIMEOUT_SEC)
    except Exception as exc:
        log.warning("qlv sec read failed: %s", type(exc).__name__)
        return -1, {}
    try:
        return r.status_code, (r.json() if r.status_code == 200 else {})
    except ValueError:
        return -1, {}


def sec_concept(cik: str, concept: str, *, get=None, clock=None, sleep=None) -> Optional[list]:
    """[(start | None, end, filed, form, val)] in USD for one us-gaap concept; headers ARE
    `SB.SB_HTTP_HEADERS`; reads are never closer than `ASFILED_PACE_SEC` (this process's own pacer);
    403 / 429 raises SecStop; 404 -> []; another failure -> None."""
    get = get or _sec_requests_get
    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    with _SEC_LOCK:
        last = _SEC_LAST[0]
        if last is not None:
            wait = ASFILED_PACE_SEC - (clock() - last)
            if wait > 0:
                sleep(wait)
        _SEC_LAST[0] = clock()
    url = SEC_CONCEPT_FMT % (str(cik).zfill(10), concept)
    st, j = get(url, headers=SB.SB_HTTP_HEADERS)
    if st in (403, 429):
        raise SecStop(f"sec.gov {st}")
    if st == 404:
        return []
    if st != 200:
        return None
    return concept_facts(j)


def concept_facts(j: dict) -> list:
    """[(start | None, end, filed, form, val)] in USD of one companyconcept answer."""
    out = []
    for x in (((j or {}).get("units") or {}).get("USD") or []):
        try:
            out.append((x.get("start"), str(x["end"]), str(x["filed"]), str(x.get("form") or ""), float(x["val"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


SEC_CACHE = "sec_cache"


def _sec_cache_path(cache_dir, cik: str, concept: str) -> Path:
    return Path(cache_dir) / str(cik).zfill(10) / f"{concept}.json.gz"


def sec_concept_cached(cik: str, concept: str, cache_dir, *, get=None, clock=None, sleep=None,
                       stats: Optional[dict] = None) -> Optional[list]:
    """`sec_concept` behind an on-disk cache (`<cache_dir>/<cik10>/<concept>.json.gz`, the raw answer): a cached
    200 or 404 is never asked again (re-runs are free, the stage resumes); a failure (None) is not cached.
    stats counts "requests" (sec.gov asked) and "cache_hits"."""
    stats = stats if stats is not None else {}
    p = _sec_cache_path(cache_dir, cik, concept)
    if p.exists():
        stats["cache_hits"] = stats.get("cache_hits", 0) + 1
        d = json.loads(gzip.decompress(p.read_bytes()))
        return [] if d.get("status") == 404 else concept_facts(d.get("body"))
    raw: dict = {}
    base = get or _sec_requests_get

    def keep(url, headers):
        st, j = base(url, headers=headers)
        raw["status"], raw["body"] = st, j
        return st, j
    stats["requests"] = stats.get("requests", 0) + 1
    res = sec_concept(cik, concept, get=keep, clock=clock, sleep=sleep)
    if raw.get("status") in (200, 404):
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(json.dumps({"status": raw["status"],
                                                   "body": raw["body"] if raw["status"] == 200 else None}).encode()))
        os.replace(tmp, p)
    return res


# ── v1 (today's list only) ───────────────────────────────────────────────────────────────────────
V1_ERRORS: dict = {}


def fetch_v1_annual(ticker: str, *, fetch=None) -> Optional[dict]:
    """{"end_date","filing_date","gp","assets"} from the latest v1 annual report; None when the
    provider did not answer (the reason kept in V1_ERRORS[ticker]) or there is no report."""
    fetch = fetch or MF.fetch_reports
    try:
        reps = fetch(ticker, timeframe="annual", limit=1, statements=(MF.INCOME, MF.BALANCE))
    except MF.FinancialsUnavailable as exc:
        V1_ERRORS[ticker] = getattr(exc, "reason", "unavailable")
        return None
    if not reps:
        return None
    r = reps[0]
    fin = r.get("financials") or {}

    def v(block, line):
        x = (fin.get(block) or {}).get(line)
        if isinstance(x, dict):
            x = x.get("value")
        try:
            x = float(x)
        except (TypeError, ValueError):
            return None
        return x if np.isfinite(x) else None
    return {"end_date": r.get("end_date"), "filing_date": r.get("filing_date"),
            "gp": v(MF.INCOME, "gross_profit"), "assets": v(MF.BALANCE, "assets")}
