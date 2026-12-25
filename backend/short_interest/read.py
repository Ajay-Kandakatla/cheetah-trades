"""🩳 SHORT INTEREST — the ONE served read (2026-10-03).

THE ASK (Ajay 2026-10-03, verbatim)
  "I would like to see a new field for sotcks about short interest I heard EOSE
   has about 40% short interest is Short Interest always accurate about a stocks
   down fall?
   can you add this field to all our chart maps scan. also the individual
   tickers please"

What this module is: every word, number and freshness label the app serves for
short interest is built HERE, from the `short_interest_latest` cache, and the
front end prints `chip` / `title` / `rows` verbatim. It never fetches: a name
with no cached doc is ABSENT from the map (never a zero), and a remembered miss
reads "not read".

DISPLAY ONLY. Nothing here gates, sorts, sizes, pushes or enters a lane — and
no served word says short interest forecasts a fall. UNMEASURED on this app's
universe.

FRESHNESS — FINRA's calendar, not a cache age:
  * settlements: the 15th (or the business day before) and the last business
    day of each month;
  * publication: the FINRA_PUBLICATION_BDAYS-th NYSE business day after the
    settlement (reproduces the six published 2026 pairs: 08-14→08-25,
    08-31→09-10, 09-15→09-24, 09-30→10-09, 10-15→10-26, 10-30→11-10);
  * STALE once the NEXT settlement's publication day plus
    SI_INGEST_GRACE_BDAYS business days has passed and the cache still holds
    the older one. A label, never a gate.

No top-level import of `sepa` or `market_hours`: the holiday list is loaded
lazily (market_hours.reminder pulls the push stack, as gate.py notes).

🩳 EXTREME NOTE (Ajay 2026-11-18, verbatim)
  "When there are extreme cases of short interest make a not for them on
   reversal squeeze like percentage of short interest on the tickers card and
   also on watch list"
The block carries one more served key, `extreme` ({text, short, title, basis}
or None), built by `extreme_block` from SIC.SI_HIGH_PCT by name on the served
% of float. Display only; UNMEASURED — the 2026-11-17 SI × cradle study
(eod-audits/research/2026-11-17_si_cradle_squeeze/report.md) was too small to
call either way. Doc: docs/gajjala/si_extreme_note_2026_11_18.md.
AMENDED 2026-11-23 — one exception: the 🩳 High SI sub on 🚩 Gajjala's
(chart_maps/gajjala/high_si.py) lists names by `tier`, and its 9/21 EMA
cross push (when live) rings only for listed names. Every other surface
stays display only.

🩳 TIER WORDS + FLOAT CONFIRMATION (2026-11-18, later — Ajay, verbatim)
  "Yes please and may be add better terminilogy like Moderate with a percentage
   relative to float."
  ("Yes please" answered: only call 🩳 EXTREME when it's ≥ 20% of float AND
   ≥ 10% of all shares — AKAN's stale Yahoo float read 36.4% of float while only
   ~8.1% of all its shares were short.)
Two more served keys, `tier` (low / moderate / high / extreme or None) and
`float_check` (confirmed / unconfirmed / unchecked or None), built by `si_tier`
on the served 2-dp % of FLOAT from SIC.SI_MODERATE_PCT, SIC.SI_ELEV_PCT,
SIC.SI_HIGH_PCT and SIC.SI_EXTREME_MIN_PCT_SHARES_OUT by name. EXTREME also
needs the float confirmed (% of shares outstanding at or above
SI_EXTREME_MIN_PCT_SHARES_OUT); otherwise the word stops at High and the chip
says "float unconfirmed" — monotone: more short interest never reads a lower
word. No tier word on a stale read, a shares-outstanding-only read or a 0 %;
the float check still runs on a stale read. Every % print goes through
`_pct_tier` (2-dp only where 1-dp would round up across a cut). Display only;
nothing sorts, gates or pushes on it. UNMEASURED.
AMENDED 2026-11-23 — one exception: the 🩳 High SI sub on 🚩 Gajjala's
(chart_maps/gajjala/high_si.py) lists names by `tier`, and its 9/21 EMA
cross push (when live) rings only for listed names. Every other surface
stays display only.

🩳 % OF FLOAT — DILUTION, SPLITS, FILINGS (2026-11-24, Ajay, verbatim, in order)
  "Yeah please" · "Make sure we are looking for Dilution.." ·
  "Also split related events and filing so we flag them in the right way"
`si_map` joins each name's share-basis doc (short_interest.share_basis, Mongo
only) and `si_block(.., basis=)` runs `basis_math.verdict`: a float that is
stale (FLOAT_STALE_WHEN) or across a split is not shown, the % falls back to
shares outstanding on the newest dated count, and plain flags (⚠️ ✂️ 📄 ❔)
are appended to the chip / title / rows / EXTREME note; the change vs the
prior settlement is split-adjusted. No basis doc → byte-identical to before,
no `basis` key. Display only; UNMEASURED.
2026-11-24 later, Ajay: "Is GMEX float accurate?" — a Yahoo float in the basis
doc dated LATER than the record's float and different from it replaces the
record's float as the one divided by once the splits read is held (float_shares / float_asof / float_source /
pct_of_float), and "⚠️ float updated — NEW (Yahoo M/D) replaced OLD (M/D)" says so (basis_math.newer_float; the
split-side check judges the newer float, the dilution checks keep the older float's date and count).
`basis.float_update` is served only when there is one (no newer float → the block is byte-identical to before).
"""
from __future__ import annotations

import calendar
import logging
import math
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

from short_interest import basis_math as BM
from short_interest import client as SIC
from short_interest import source_check as SCK

log = logging.getLogger("short_interest.read")

# FINRA: short interest is published on the 7th business day after the
# settlement date (FINRA schedule; six 2026 pairs reproduced exactly).
FINRA_PUBLICATION_BDAYS = 7
# HIS CALL #3 — a LABEL only: business days after FINRA's publication day
# before a cache still holding the older settlement reads STALE.
SI_INGEST_GRACE_BDAYS = 2
# One request reads at most this many names (the FE batcher's chunk equals it).
MAP_MAX_SYMBOLS = 200
GLYPH = "🩳"

SOURCE_SI = "FINRA short interest (Rule 4560) via Massive /stocks/v1/short-interest"
FLOAT_SOURCE = "yfinance floatShares (shares_cache)"
SHARES_SOURCE = "yfinance sharesOutstanding (shares_cache)"
LEGACY_SHARES_SOURCE = "Massive reference shares outstanding (legacy per-name warm)"
# 🩳 2026-11-24 — the dated count that replaces a refused float's pairing (short_interest.basis_math.verdict).
SEC_SHARES_SOURCE = "SEC %s cover page (dei:EntityCommonStockSharesOutstanding)"
YAHOO_LIVE_SHARES_SOURCE = "yfinance sharesOutstanding (shares_cache, current row)"
# 🩳 2026-11-24 later ("Is GMEX float accurate?") — a newer dated Yahoo float that replaced the record's (basis_math.newer_float).
YAHOO_LIVE_FLOAT_SOURCE = "yfinance floatShares (shares_cache, current row)"

SOURCES = [
    {"label": "FINRA Rule 4560 (short-interest reporting)",
     "url": "https://www.finra.org/rules-guidance/rulebooks/finra-rules/4560"},
    {"label": "FINRA short-interest reporting schedule",
     "url": "https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest"},
    {"label": "Massive short-interest endpoint",
     "url": "https://massive.com/docs/rest/stocks/fundamentals/short-interest"},
]

_NOT_A_FORECAST = "A count of open short positions — not a forecast."


# ───────────────────────────────────────────── calendar (pure)
@lru_cache(maxsize=1)
def _holidays() -> frozenset:
    """NYSE full closures, loaded lazily from the ONE list the app keeps."""
    try:
        from market_hours.reminder import ALL_HOLIDAYS   # lazy: pulls the push stack
        return frozenset(str(d) for d in ALL_HOLIDAYS)
    except Exception as exc:                                   # noqa: BLE001
        log.warning("short_interest.read: holiday list unavailable: %s",
                    type(exc).__name__)
        return frozenset()


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d.isoformat() not in _holidays()


def prev_business_day(d: date) -> date:
    """`d` itself when it is a business day, else the business day before it
    (FINRA's "the 15th, or the business day before")."""
    while not is_business_day(d):
        d -= timedelta(days=1)
    return d


def add_business_days(d: date, n: int) -> date:
    """The n-th business day AFTER `d` (d itself never counts)."""
    out = d
    left = int(n)
    while left > 0:
        out += timedelta(days=1)
        if is_business_day(out):
            left -= 1
    return out


def settlements_in_month(y: int, m: int) -> list:
    last = calendar.monthrange(y, m)[1]
    return [prev_business_day(date(y, m, 15)), prev_business_day(date(y, m, last))]


def next_settlement_after(d: date) -> date:
    y, m = d.year, d.month
    for _ in range(3):
        for s in settlements_in_month(y, m):
            if s > d:
                return s
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    raise ValueError("no settlement found after %s" % d)      # pragma: no cover


def publication_date(settlement: date) -> date:
    return add_business_days(settlement, FINRA_PUBLICATION_BDAYS)


def due_date(settlement: date) -> date:
    return add_business_days(publication_date(settlement), SI_INGEST_GRACE_BDAYS)


def _as_date(v) -> Optional[date]:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _iso_date(v) -> Optional[str]:
    d = _as_date(v)
    return d.isoformat() if d is not None else None


def _today(today) -> date:
    t = _as_date(today)
    # ONE CLOCK: the local date, like client._age_days and the Bonde legs.
    return t if t is not None else date.today()


def newer_settlement_can_exist(held, today=None) -> bool:
    """True when FINRA could have published a settlement newer than `held`."""
    h = _as_date(held)
    if h is None:
        return True
    return _today(today) >= publication_date(next_settlement_after(h))


def freshness(settlement_date, today=None) -> dict:
    s = _as_date(settlement_date)
    out = {"stale": None, "stale_reason": None, "published_on": None,
           "next_settlement_date": None, "next_due_on": None}
    if s is None:
        return out
    t = _today(today)
    nxt = next_settlement_after(s)
    due = due_date(nxt)
    stale = t > due
    out.update({
        "stale": bool(stale),
        "stale_reason": ("a newer FINRA settlement (%s) was due by %s; this app still holds %s"
                         % (nxt.isoformat(), due.isoformat(), s.isoformat())) if stale else None,
        "published_on": publication_date(s).isoformat(),
        "next_settlement_date": nxt.isoformat(),
        "next_due_on": due.isoformat(),
    })
    return out


# ───────────────────────────────────────────── number helpers
def _num(v) -> Optional[float]:
    """Finite float or None (never NaN/inf — Starlette serves allow_nan=False)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _nonneg(v) -> Optional[float]:
    f = _num(v)
    return f if (f is not None and f >= 0) else None


def _pos_int(v) -> Optional[int]:
    """A share count: finite and > 0, else None (0 / negative = not on file)."""
    f = _num(v)
    return int(round(f)) if (f is not None and f > 0) else None


def _nonneg_int(v) -> Optional[int]:
    f = _nonneg(v)
    return int(round(f)) if f is not None else None


def _human_shares(n) -> str:
    f = _num(n)
    if f is None:
        return "—"
    a = abs(f)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return "%.1f%s" % (f / div, suf)
    return "%d" % int(round(f))


def _pct1(p: float) -> str:
    return "<0.1%" if 0 < p < 0.05 else "%.1f%%" % p


def pct_of(count, shares, digits: Optional[int] = 2) -> Optional[float]:
    """THE one division behind every '% of float' and '% of shares outstanding': count / shares x 100, rounded to
    `digits` (None = unrounded). None when `count` is None or `shares` is None / zero / negative.
    🩳 2026-11-26 (spec floatguard §3.1) — every site keeps its OWN guard and calls this; the outputs are bit-identical
    to the expression each site held before (`round(x / y * 100.0, 2)`)."""
    if count is None or shares is None or not shares > 0:
        return None
    p = count / shares * 100.0
    return p if digits is None else round(p, digits)


def _dtc1(d: float) -> str:
    return "<0.1" if 0 < d < 0.05 else "%.1f" % d


# 🩳 2026-11-26 (spec sitrack §3.2, A4) — days to cover is printed as shares short ÷ average daily volume, both from the
# record, never the provider's floored figure. FINRA's glossary: "1.00 will be displayed for any values equal or less
# than 1" — the provider's 1.0 is that floor, not a measurement.
DTC_FINRA_FLOOR = 1.0
DTC_FLOOR_NOTE = " FINRA's file shows %.2f for any value at or under %g." % (DTC_FINRA_FLOOR, DTC_FINRA_FLOOR)
DTC_SPLIT_NOTE = " A split executed inside that window, so the average may mix share counts."
DTC_CHIP_FLOOR = "≤%gd" % DTC_FINRA_FLOOR


def dtc_computed(b) -> Optional[float]:
    """Shares short ÷ average daily volume when both are positive finite numbers on the block, else None. PURE.
    FROZEN (spec sitrack §3.2) — chart_maps.gajjala.si_track imports it."""
    if not isinstance(b, dict):
        return None
    si, adv = _num(b.get("si_shares")), _num(b.get("avg_daily_volume"))
    if si is None or adv is None or si <= 0 or adv <= 0:
        return None
    return si / adv


def _dtc_notes(b: dict, calc: Optional[float]) -> str:
    """The floor sentence (the provider's figure IS the floor and nothing computed sits above it) and the split
    sentence (a split executed between the prior settlement and this one), each only when it applies."""
    dtc = _num(b.get("days_to_cover"))
    out = ""
    if dtc == DTC_FINRA_FLOOR and (calc is None or calc < DTC_FINRA_FLOOR):
        out += DTC_FLOOR_NOTE
    # 🩳 2026-11-27 (spec sicheck §3.4, B1) — only a split STRICTLY after the prior settlement and on or before this
    # one sits inside the provider's window (WHLR's 10/30 split IS the prior settlement day: no sentence).
    if BM.split_in_window(_basis(b).get("change"), b.get("prev_settlement_date"), b.get("settlement_date")):
        out += DTC_SPLIT_NOTE
    return out


def _dtc_sentence(b: dict, calc: Optional[float]) -> str:
    """The one days-to-cover hover sentence (the card title AND the EXTREME note): the division when `calc` is a
    number, else the provider's figure; each with `_dtc_notes`. 🩳 2026-11-26 (A4 refix) — the EXTREME hover printed
    the provider's floored 1.0 beside a `<0.1d` chip (WHLR); both hovers now read from this one sentence."""
    if calc is not None:
        return ("%.2f days to cover — %s shares short ÷ %s average daily volume (the provider's window).%s"
                % (calc, format(b["si_shares"], ","), format(b["avg_daily_volume"], ","), _dtc_notes(b, calc)))
    return "%s days to cover (the provider's figure).%s" % (_dtc1(b["days_to_cover"]), _dtc_notes(b, None))


def _md(iso: str) -> str:
    d = _as_date(iso)
    return "%d/%d" % (d.month, d.day) if d else str(iso)


def _iso_utc(epoch) -> Optional[str]:
    f = _num(epoch)
    if f is None or f <= 0:
        return None
    try:
        return datetime.fromtimestamp(f, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, OSError, ValueError):
        return None


def _ordinal(n: int) -> str:
    n = int(n)
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return "%d%s" % (n, suf)


# ───────────────────────────────────────────── the block
_BLOCK_KEYS = (
    "symbol", "status", "settlement_date", "published_on", "prev_settlement_date",
    "si_shares", "prev_si_shares", "si_change_pct", "avg_daily_volume", "days_to_cover",
    "float_shares", "float_asof", "float_source", "pct_of_float",
    "shares_outstanding", "shares_asof", "shares_source", "pct_of_shares_out",
    "headline_basis", "float_suspect", "tier", "float_check", "stale", "stale_reason", "next_settlement_date",
    "next_due_on", "source", "fetched_at", "chip", "title", "rows",
    "extreme",
)


def _empty_block(sym: str) -> dict:
    b = {k: None for k in _BLOCK_KEYS}
    b["symbol"] = sym
    return b


def _no_record_block(sym: str, doc: dict) -> dict:
    b = _empty_block(sym)
    b.update({
        "status": "no_record",
        "source": SOURCE_SI,
        "fetched_at": _iso_utc(doc.get("fetched_at")),
        "chip": None,
        "title": ("Short interest: no FINRA record on file for %s at the last warm "
                  "— not read." % sym),
        "rows": [{"k": "Short interest",
                  "v": "not read — no FINRA record at the last warm"}],
    })
    return b


# 🩳 EXTREME note (2026-11-18). Ajay: "When there are extreme cases of short interest make a not for them on
# reversal squeeze like percentage of short interest on the tickers card and also on watch list".
# The cut is SIC.SI_HIGH_PCT by name — the app's STANDARD high-short-interest heuristic (client.py: "NOT from a SEPA
# book"; not GG's), applied here to the SERVED 2-dp % of FLOAT (the 🩳 chip's headline figure; env SI_HIGH_PCT_FLOAT)
# with `>=` (2026-11-18 later: `_pct_tier` prints 2-dp where 1-dp would round up across a cut, so 19.99 prints
# "19.99%", never "20.0%"; comparing on the printed figure instead = HIS CALL). NOTE: the constant's home use, client._squeeze_signal,
# applies it to % of shares OUTSTANDING and also admits SI_ELEV_PCT + SI_HIGH_DTC days to cover — neither is mirrored
# here (HIS CALL #1 in docs/gajjala/si_extreme_note_2026_11_18.md). Float basis (HIS CALL #2): the float stored with the
# SI record at the last warm — the card's Float chip reads today's shares_cache row and can differ.
# Display only; UNMEASURED (the 2026-11-17 SI × cradle study, eod-audits/research/2026-11-17_si_cradle_squeeze/report.md,
# was too small to call either way). Never a push, gate, sort or lane input. A failure here never costs the chip.
# AMENDED 2026-11-23 — one exception: the 🩳 High SI sub on 🚩 Gajjala's (chart_maps/gajjala/high_si.py) lists names
# by `tier`, and its 9/21 EMA cross push (when live) rings only for listed names. Every other surface stays display only.
EXTREME_WORD = "EXTREME"
EXTREME_BASIS = "si_doc_float"
EXTREME_SHORT = "%s SI %s %s float"                                # GLYPH, EXTREME_WORD, _pct_tier(pct_of_float) — the 👀 tile form
EXTREME_RULE_NOTE = ("at or above %g%% of the float — the app's standard high-short-interest heuristic "
                     "(SI_HIGH_PCT; not from any book, not one of GG's rules)")
EXTREME_STUDY_NOTE = ("Display only — the 2026-11-17 SI × cradle study under eod-audits/research was too small "
                      "to call either way.")
EXTREME_FLOAT_BASIS_NOTE = ("Float basis: the float stored with this short-interest record at the last warm (%s shares, "
                            "%s, as of %s) — the card's own Float chip reads today's shares_cache row and can differ.")
# 2026-11-24 later — the basis read held a NEWER dated Yahoo float than the record's; it replaced the record's float.
EXTREME_FLOAT_UPDATED_NOTE = ("Float basis: Yahoo's newer float (%s shares, %s, as of %s), which replaced the older "
                              "float stored with this short-interest record.")
EXTREME_CONFIRM_NOTE = ("That is at or above the %g%% of shares outstanding that confirms the float "
                        "(SI_EXTREME_MIN_PCT_SHARES_OUT).")

# 🩳 TIER words + EXTREME float confirmation (2026-11-18, later). Ajay: "Yes please and may be add better terminilogy
# like Moderate with a percentage relative to float." A display ladder on the served 2-dp % of FLOAT, half-open, from
# SIC.SI_MODERATE_PCT, SIC.SI_ELEV_PCT and SIC.SI_HIGH_PCT by name (client.py: a common market convention, not from any
# book, not one of GG's rules). EXTREME also needs SIC.SI_EXTREME_MIN_PCT_SHARES_OUT of shares outstanding (his yes);
# an unconfirmed or unchecked float stops at High on the same % of float ladder (monotone in short interest). No word
# on a stale read, a shares-outstanding-only read, a zero % or an out-of-order ladder (an env mistake never prints a
# wrong word). Display only — never a push, gate, sort or lane input. UNMEASURED.
# AMENDED 2026-11-23 — one exception: the 🩳 High SI sub on 🚩 Gajjala's (chart_maps/gajjala/high_si.py) lists names
# by `tier`, and its 9/21 EMA cross push (when live) rings only for listed names. Every other surface stays display only.
TIER_LOW, TIER_MODERATE, TIER_HIGH, TIER_EXTREME = "low", "moderate", "high", "extreme"
TIER_ORDER = (TIER_LOW, TIER_MODERATE, TIER_HIGH, TIER_EXTREME)          # rank = TIER_ORDER.index(t)
TIER_WORDS = {TIER_LOW: "Low", TIER_MODERATE: "Moderate", TIER_HIGH: "High", TIER_EXTREME: EXTREME_WORD}
TIER_RANGE = {TIER_LOW: "under %g%%", TIER_MODERATE: "%g%% to under %g%%",
              TIER_HIGH: "%g%% to under %g%%", TIER_EXTREME: "%g%% or more"}
FLOAT_CONFIRMED, FLOAT_UNCONFIRMED, FLOAT_UNCHECKED = "confirmed", "unconfirmed", "unchecked"
FLOAT_UNCONFIRMED_WORD = "float unconfirmed"
TIER_LADDER_NOTE = ("Low under %g%%, Moderate %g%% to under %g%%, High %g%% to under %g%%, EXTREME %g%% or more of the "
                    "float with at least %g%% of shares outstanding — a common market convention, not from any book, "
                    "not one of GG's rules")
# Tier sentences — the title prints "Tier: " + the sentence; the "Tier" row prints the sentence + " Ladder: " + _ladder() + "."
TIER_TEXT = "%s (%s of the float)."                                   # word, _range(tier)
TIER_HELD_TEXT = "%s — %s of the float, held below %s until the float is confirmed."   # word, _pct_tier(pf), EXTREME_WORD
# 🩳 2026-11-26 (spec floatguard §3.5) — a second dated float held the word below EXTREME (source_check, modes hold /
# supported only; never reached under the built default "flag"). word, _pct_tier(pf), EXTREME_WORD, SIC.SI_HIGH_PCT
TIER_HELD_BY_SOURCE_TEXT = "%s — %s of the float, held below %s: another dated float on file puts it under %g%%."
TIER_STALE_TEXT = "not given on a stale read."
TIER_NO_FLOAT_TEXT = "not given — the tier words count the % of float, and no usable float is on file."  # NOT %-formatted
TIER_ZERO_TEXT = "not given — too few shares short to read as a share of the float."
# 🩳 2026-11-24 — a float the share-basis verdict refused (basis_math): checked BEFORE TIER_NO_FLOAT_TEXT.
TIER_FLOAT_STALE_TEXT = "not tiered — float stale."
TIER_SPLIT_TEXT = "not tiered — the float and the short-interest count sit on different sides of a split."
# Float-check sentences — only when float_check is set; the title prints "Float check: " + it, the row prints it.
FLOAT_CONFIRMED_TEXT = ("confirmed — %s of shares outstanding is short, at least the %g%% of shares outstanding "
                        "that EXTREME also needs.")                    # _pct_tier(ps), SIC.SI_EXTREME_MIN_PCT_SHARES_OUT
FLOAT_UNCONFIRMED_TEXT = ("%s — the float on file (%s shares, %s, as of %s) puts short interest at %s of the float, "
                          "but only %s of all shares are short, under the %g%% of shares outstanding that EXTREME "
                          "also needs.")
# FLOAT_UNCONFIRMED_WORD, format(fl, ","), float_source or "n/a", float_asof or "n/a",
# _pct_tier(pf), _pct_tier(ps), SIC.SI_EXTREME_MIN_PCT_SHARES_OUT
FLOAT_UNCHECKED_TEXT = ("not possible — shares outstanding is not on file, and EXTREME also needs at least %g%% of "
                        "shares outstanding.")                         # SIC.SI_EXTREME_MIN_PCT_SHARES_OUT
# 🩳 2026-11-26 (spec floatguard §3.5, C10) — on a contested name the hover never says "confirmed" alone.
FLOAT_CONTESTED_NOTE = " A second dated float disagrees — see Float sources."


def _cuts() -> tuple:
    """Every cut a % print can cross, read from the constants at CALL time."""
    return (SIC.SI_MODERATE_PCT, SIC.SI_ELEV_PCT, SIC.SI_HIGH_PCT, SIC.SI_EXTREME_MIN_PCT_SHARES_OUT)


def _ladder_ok() -> bool:
    """The env-tunable cuts in order. Out of order → no tier word anywhere (never a wrong one)."""
    return 0 < SIC.SI_MODERATE_PCT < SIC.SI_ELEV_PCT < SIC.SI_HIGH_PCT


def _ladder() -> str:
    m, e, h = SIC.SI_MODERATE_PCT, SIC.SI_ELEV_PCT, SIC.SI_HIGH_PCT
    return TIER_LADDER_NOTE % (m, m, e, e, h, h, SIC.SI_EXTREME_MIN_PCT_SHARES_OUT)


def _range(tier: str) -> str:
    m, e, h = SIC.SI_MODERATE_PCT, SIC.SI_ELEV_PCT, SIC.SI_HIGH_PCT
    args = {TIER_LOW: (m,), TIER_MODERATE: (m, e), TIER_HIGH: (e, h), TIER_EXTREME: (h,)}[tier]
    return TIER_RANGE[tier] % args


def _pct_tier(p: float) -> str:
    """Every served % print: one decimal as `_pct1`, except two decimals when one-decimal rounding would carry the
    figure UP across a cut (ULCC's share of shares outstanding just under the confirmation never prints as the cut;
    a % of float just under the EXTREME cut never prints as the cut). The decision stays on the served value."""
    printed = float("%.1f" % p)
    if any(p < c <= printed for c in _cuts()):
        return "%.2f%%" % p
    return _pct1(p)


def tier_of(p) -> Optional[str]:
    """The ladder word key for a served % of float, or None (None / 0 / negative — never a word next to 0.0%)."""
    p = _num(p)
    if p is None or p <= 0:
        return None
    if p < SIC.SI_MODERATE_PCT:
        return TIER_LOW
    if p < SIC.SI_ELEV_PCT:
        return TIER_MODERATE
    if p < SIC.SI_HIGH_PCT:
        return TIER_HIGH
    return TIER_EXTREME


def float_check(pf, ps) -> Optional[str]:
    """Only a % of float at or above the EXTREME cut has a float to confirm (None below it)."""
    pf = _num(pf)
    if pf is None or pf < SIC.SI_HIGH_PCT:
        return None
    ps = _num(ps)
    if ps is None:
        return FLOAT_UNCHECKED
    if ps >= SIC.SI_EXTREME_MIN_PCT_SHARES_OUT:
        return FLOAT_CONFIRMED
    return FLOAT_UNCONFIRMED


def si_tier(b: Optional[dict]) -> tuple:
    """(tier, float_check) for one served block. PURE; every leaf read with .get()."""
    if not b or b.get("headline_basis") != "float" or b.get("status") not in ("ok", "stale"):
        return (None, None)
    fc = float_check(b.get("pct_of_float"), b.get("pct_of_shares_out"))   # runs on a stale read too
    if b.get("status") != "ok" or not _ladder_ok():
        return (None, fc)
    t = tier_of(b.get("pct_of_float"))
    if t == TIER_EXTREME and fc != FLOAT_CONFIRMED:
        t = TIER_HIGH                                   # the explicit cap — env-proof and monotone
    return (t, fc)


def _tier_sentence(b: Optional[dict]) -> Optional[str]:
    if not b or b.get("status") == "no_record" or b.get("si_shares") is None:
        return None
    if b.get("status") == "stale":
        return TIER_STALE_TEXT
    fr = _refused(b)
    if fr == BM.REFUSE_DILUTED:
        return TIER_FLOAT_STALE_TEXT
    if fr in (BM.REFUSE_SPLIT, BM.REFUSE_SPLIT_SAME_DAY):
        return TIER_SPLIT_TEXT
    if b.get("headline_basis") != "float":
        return TIER_NO_FLOAT_TEXT
    pf = _num(b.get("pct_of_float"))
    if pf is None:
        return None
    if pf <= 0:
        return TIER_ZERO_TEXT
    tier = b.get("tier")
    word = TIER_WORDS.get(tier) if isinstance(tier, str) else None
    if word is None:
        return None                                     # an out-of-order ladder or a failed tier: no sentence, never a guess
    ec = _basis(b).get("extreme_contest")              # 🩳 2026-11-26 — a second dated float held the word
    if isinstance(ec, dict) and ec.get("to") != ec.get("from"):
        return TIER_HELD_BY_SOURCE_TEXT % (word, _pct_tier(pf), EXTREME_WORD, SIC.SI_HIGH_PCT)
    if tier == TIER_HIGH and b.get("float_check") in (FLOAT_UNCONFIRMED, FLOAT_UNCHECKED):
        return TIER_HELD_TEXT % (word, _pct_tier(pf), EXTREME_WORD)
    return TIER_TEXT % (word, _range(tier))


def _float_sentence(b: Optional[dict]) -> Optional[str]:
    fc = (b or {}).get("float_check")
    if fc == FLOAT_CONFIRMED:
        s = FLOAT_CONFIRMED_TEXT % (_pct_tier(b["pct_of_shares_out"]), SIC.SI_EXTREME_MIN_PCT_SHARES_OUT)
        if isinstance(_basis(b).get("extreme_contest"), dict):
            s += FLOAT_CONTESTED_NOTE
        return s
    if fc == FLOAT_UNCONFIRMED:
        fl = b.get("float_shares")
        return FLOAT_UNCONFIRMED_TEXT % (FLOAT_UNCONFIRMED_WORD, format(fl, ",") if isinstance(fl, int) else "n/a",
                                         b.get("float_source") or "n/a", b.get("float_asof") or "n/a",
                                         _pct_tier(b["pct_of_float"]), _pct_tier(b["pct_of_shares_out"]),
                                         SIC.SI_EXTREME_MIN_PCT_SHARES_OUT)
    if fc == FLOAT_UNCHECKED:
        return FLOAT_UNCHECKED_TEXT % SIC.SI_EXTREME_MIN_PCT_SHARES_OUT
    return None


def extreme_block(b: Optional[dict]) -> Optional[dict]:
    """The served EXTREME note for one block, or None. PURE. None (never a 0 %) when: no block, status != "ok"
    (no_record / stale), headline_basis != "float" (no float on file, or a suspect float), or the served
    pct_of_float is below SIC.SI_HIGH_PCT. Every optional is read with .get() — a missing leaf is a None note."""
    if not b or b.get("status") != "ok" or b.get("headline_basis") != "float":
        return None
    pf = _num(b.get("pct_of_float"))
    if pf is None or pf < SIC.SI_HIGH_PCT:          # `>=` on the served 2-dp value (the chip's printed figure)
        return None
    if b.get("tier") != TIER_EXTREME:                # 2026-11-18 later: ok + float + CONFIRMED, else no note
        return None
    return {"text": chip_text(b),
            "short": EXTREME_SHORT % (GLYPH, EXTREME_WORD, _pct_tier(pf)) + "".join(" · " + s for s in _flag_shorts(b)),
            "title": extreme_title(b, pf),
            "basis": EXTREME_BASIS}


def extreme_title(b: dict, pf: float) -> str:
    seg = ["%s %s short interest — %s of the float is sold short at the FINRA settlement %s (published ~%s), %s." %
           (GLYPH, EXTREME_WORD, _pct_tier(pf), b.get("settlement_date") or "n/a", b.get("published_on") or "n/a",
            EXTREME_RULE_NOTE % SIC.SI_HIGH_PCT)]
    if b.get("pct_of_shares_out") is not None:
        seg.append("%s of shares outstanding (%s)." % (_pct_tier(b["pct_of_shares_out"]),
                                                       _human_shares(b.get("shares_outstanding"))))
        seg.append(EXTREME_CONFIRM_NOTE % SIC.SI_EXTREME_MIN_PCT_SHARES_OUT)
    calc = dtc_computed(b)                           # 🩳 2026-11-26 (A4 refix) — the card title's own sentence
    if calc is not None or (b.get("days_to_cover") is not None and b["days_to_cover"] > 0):
        seg.append(_dtc_sentence(b, calc))
    fl = b.get("float_shares")
    note = (EXTREME_FLOAT_UPDATED_NOTE if isinstance(_basis(b).get("float_update"), dict)
            else EXTREME_FLOAT_BASIS_NOTE)
    seg.append(note % (format(fl, ",") if isinstance(fl, int) else "n/a",
                       b.get("float_source") or "n/a", b.get("float_asof") or "n/a"))
    seg.extend(_flag_texts(b))                       # 🩳 2026-11-24 [C6] — the share-basis flags, before the study note
    seg.append(EXTREME_STUDY_NOTE)
    seg.append(_NOT_A_FORECAST)
    seg.append("Not advice.")
    return " ".join(seg)


def si_block(doc: Optional[dict], today: Optional[date] = None, basis: Optional[dict] = None,
             entry: Optional[str] = None) -> Optional[dict]:
    """The served block for one cached doc. PURE — no I/O, never fetches.

    🩳 2026-11-27 (spec sicheck §3.4) `entry` = the on-entry source check's sentence (short_interest.entry_check.words)
    or None: a sentence adds ONE row (ROW_ENTRY_CHECK, last) and ONE title sentence before the "not a forecast" one;
    None → byte-identical.

    🩳 2026-11-24 `basis` = the name's share-basis doc (short_interest.share_basis, spec sidilute §3.1) or None.
    None → the block is byte-identical to before and carries NO `basis` key. A doc → `basis_math.verdict` may refuse
    the float (no % of float, no tier), swap in a newer dated count for % of shares outstanding, rebase the change
    across a split, and append plain flags to the chip / title / rows / EXTREME note; the block gains ONE key,
    `basis`. A raising verdict serves the block as before plus `basis.status "failed"` and its ❔ flag."""
    if not isinstance(doc, dict):
        return None
    sym = str(doc.get("symbol") or doc.get("_id") or "").strip().upper()
    si = _nonneg_int(doc.get("short_interest"))
    s = _as_date(doc.get("settlement_date"))
    if s is None or si is None:
        # A remembered miss, or a settlement with no readable date or count:
        # a number without its as-of is not shown.
        return _no_record_block(sym, doc)

    legacy = doc.get("v") != 2
    fl = None if legacy else _pos_int(doc.get("float_shares"))
    so = _pos_int(doc.get("shares_outstanding"))
    pf = pct_of(si, fl) if fl else None
    ps = pct_of(si, so) if so else None
    # 2026-10-03 live check: 98 of 3,143 cached floats disagree with shares
    # outstanding (dual classes, ADRs, floats stale across a reverse split) and
    # BRK-B read 1,015% "of float". A float that is provably wrong never heads
    # the chip; the % falls back to shares outstanding and the rows say why.
    suspect = _float_suspect(si, fl, so)
    if suspect:
        pf = None

    if legacy:
        shares_source = LEGACY_SHARES_SOURCE if so else None
        # The legacy per-name warm read the Massive count when it fetched.
        shares_asof = ((_iso_utc(doc.get("fetched_at")) or "")[:10] or None) if so else None
        float_asof = float_source = None
    else:
        shares_source = (str(doc.get("shares_source") or SHARES_SOURCE)) if so else None
        shares_asof = _iso_date(doc.get("shares_asof")) if so else None
        float_source = (str(doc.get("float_source") or FLOAT_SOURCE)) if fl else None
        float_asof = _iso_date(doc.get("float_asof")) if fl else None

    prev = _as_date(doc.get("prev_settlement_date"))
    prev_si = _nonneg_int(doc.get("prev_short_interest")) if prev else None
    chg = _num(doc.get("si_change_pct")) if prev else None
    if chg is not None:
        chg = round(chg, 1)
    adv = _nonneg_int(doc.get("avg_daily_volume"))
    dtc = _nonneg(doc.get("days_to_cover"))

    fr = freshness(s, today)
    basis_hl = "float" if pf is not None else ("shares_out" if ps is not None else None)

    b = _empty_block(sym)
    b.update({
        "status": "stale" if fr["stale"] else "ok",
        "settlement_date": s.isoformat(),
        "published_on": fr["published_on"],
        "prev_settlement_date": prev.isoformat() if prev else None,
        "si_shares": si,
        "prev_si_shares": prev_si,
        "si_change_pct": chg,
        "avg_daily_volume": adv,
        "days_to_cover": dtc,
        "float_shares": fl,
        "float_asof": float_asof,
        "float_source": float_source,
        "pct_of_float": pf,
        "shares_outstanding": so,
        "shares_asof": shares_asof,
        "shares_source": shares_source,
        "pct_of_shares_out": ps,
        "headline_basis": basis_hl,
        "float_suspect": suspect,
        "stale": fr["stale"],
        "stale_reason": fr["stale_reason"],
        "next_settlement_date": fr["next_settlement_date"],
        "next_due_on": fr["next_due_on"],
        "source": str(doc.get("source") or SOURCE_SI),
        "fetched_at": _iso_utc(doc.get("fetched_at")),
    })
    v = None
    if isinstance(basis, dict):
        try:
            v = BM.verdict(doc, basis, _today(today))
            if v is not None:
                _apply_verdict(b, v)
        except Exception as exc:                               # noqa: BLE001 — [C11] never costs the chip, never hides
            log.warning("short_interest.read: share-basis verdict %s failed: %s", sym, type(exc).__name__)
            v = None
            b.update({"float_shares": fl, "float_asof": float_asof, "float_source": float_source,
                      "float_suspect": suspect,
                      "pct_of_float": pf, "shares_outstanding": so, "shares_asof": shares_asof,
                      "shares_source": shares_source, "pct_of_shares_out": ps, "si_change_pct": chg,
                      "headline_basis": basis_hl})
            b["basis"] = {"status": "failed", "flags": [BM.failed_flag()]}
    try:
        b["tier"], b["float_check"] = si_tier(b)
    except Exception as exc:                                   # noqa: BLE001 — a tier failure never costs the chip
        log.warning("short_interest.read: tier %s failed: %s", b.get("symbol"), type(exc).__name__)
        b["tier"], b["float_check"] = None, None
    if isinstance(basis, dict) and v is not None:
        # 🩳 2026-11-26 (spec floatguard §3.5) — the second dated float beside the one divided by. Its own fence: a
        # raise leaves the block exactly as si_tier left it (compare is pure, apply assigns only at its end).
        try:
            cmp = SCK.compare(b, basis)
            if cmp is not None:
                SCK.apply(b, cmp)
        except Exception as exc:                               # noqa: BLE001 — the source check never costs the chip
            log.warning("short_interest.read: source check %s failed: %s", b.get("symbol"), type(exc).__name__)
    b["chip"] = chip_text(b)
    ent = entry if isinstance(entry, str) and entry.strip() else None
    b["title"] = title_text(b, v, entry=ent)
    b["rows"] = rows_for(b, v)
    if ent is not None:
        b["rows"].append({"k": ROW_ENTRY_CHECK, "v": ent})
    try:
        b["extreme"] = extreme_block(b)
    except Exception as exc:                                   # noqa: BLE001 — the note never costs the chip
        log.warning("short_interest.read: extreme note %s failed: %s", b.get("symbol"), type(exc).__name__)
        b["extreme"] = None
    return b


# 🩳 2026-11-24 — the ONE served key a checked name gains (spec sidilute §3.4). Absent on an unchecked name.
# 🩳 2026-11-26 (spec sishares §3.2) — + "share_counts", "issuances": BOTH always present for a checked name (lists,
# possibly empty).
BASIS_KEYS = ("status", "checked_at", "float_refused", "refused_reasons", "float_pct_on_file", "growth", "fell",
              "change", "splits", "filings", "flags", "sources", "float_update", "share_counts", "issuances")
# 🩳 2026-11-26 (spec floatguard §3.5) — three more `basis` keys, present exactly when the basis doc holds a dict
# `mfloat` (a second dated float). BASIS_KEYS itself is NOT changed.
SOURCE_KEYS = SCK.SOURCE_KEYS
# 🩳 2026-11-27 (spec sicheck §3.4) — three more `basis` keys, each served ONLY when the verdict sets it (the split-word
# filings, the dates of the three counts, a lagged older count). BASIS_KEYS itself is NOT changed.
ENTRY_KEYS = ("split_filings", "date_gap", "lagged")
ROW_ENTRY_CHECK = "Entry check"


def _apply_verdict(b: dict, v: dict) -> None:
    """Fold one `basis_math.verdict` into the block (before the tier, chip, title and rows are built)."""
    fu = v.get("float_update")
    if isinstance(fu, dict) and _pos_int(fu.get("shares")):       # 2026-11-24 later — the newer dated float heads
        b["float_shares"] = _pos_int(fu["shares"])
        b["float_asof"] = _iso_date(fu.get("as_of"))
        b["float_source"] = YAHOO_LIVE_FLOAT_SOURCE
        b["float_suspect"] = fu.get("suspect") if isinstance(fu.get("suspect"), str) else None
        b["pct_of_float"] = _num(fu.get("pct"))
    if v.get("float_refused"):
        b["pct_of_float"] = None
    c = v.get("count")
    if v.get("count_changed") and isinstance(c, dict) and _pos_int(c.get("shares")):
        b["shares_outstanding"] = _pos_int(c["shares"])
        b["shares_asof"] = _iso_date(c.get("as_of"))
        if c.get("source") == "sec":
            b["shares_source"] = SEC_SHARES_SOURCE % (c.get("form") or "filing")
        elif c.get("source") == "yahoo":
            b["shares_source"] = YAHOO_LIVE_SHARES_SOURCE
        b["pct_of_shares_out"] = _num(v.get("pct_of_shares_out"))
    if v.get("no_pct"):
        b["pct_of_shares_out"] = None
    ch = v.get("change")
    if isinstance(ch, dict):
        b["si_change_pct"] = _num(ch.get("pct"))
    b["headline_basis"] = ("float" if b.get("pct_of_float") is not None
                           else ("shares_out" if b.get("pct_of_shares_out") is not None else None))
    b["basis"] = {k: v.get(k) for k in BASIS_KEYS
                  if k != "float_update" or isinstance(v.get(k), dict)}   # absent unless a newer float was used
    for k in ("share_counts", "issuances"):
        if not isinstance(b["basis"].get(k), list):
            b["basis"][k] = []
    for k in ENTRY_KEYS:                                        # 2026-11-27 — absent unless set
        if v.get(k):
            b["basis"][k] = v[k]


def _basis(b) -> dict:
    x = (b or {}).get("basis") if isinstance(b, dict) else None
    return x if isinstance(x, dict) else {}


def _refused(b) -> Optional[str]:
    fr = _basis(b).get("float_refused")
    return fr if isinstance(fr, str) and fr else None


def _flags(b) -> list:
    fl = _basis(b).get("flags")
    return [f for f in (fl if isinstance(fl, list) else [])
            if isinstance(f, dict) and isinstance(f.get("short"), str) and f["short"]]


def _flag_shorts(b) -> list:
    return [f["short"] for f in _flags(b)]


def _flag_texts(b) -> list:
    return [f["text"] for f in _flags(b) if isinstance(f.get("text"), str) and f["text"]]


def _refusal_line(b: dict, v: Optional[dict]) -> Optional[str]:
    """`not shown — …; the float on file (…) would read …` for a refused float, else None."""
    fr = _refused(b)
    if not fr:
        return None
    why = (v or {}).get("float_line")
    if not isinstance(why, str) or not why:
        want = BM.FLAG_FLOAT_STALE if fr == BM.REFUSE_DILUTED else BM.FLAG_SPLIT
        why = next((f.get("text") for f in _flags(b) if f.get("key") == want and isinstance(f.get("text"), str)), fr)
    why = why.split(" ", 1)[1] if why[:1] in (BM.EMOJI_WARN[:1], BM.EMOJI_SPLIT[:1]) and " " in why else why
    fl, pof = b.get("float_shares"), _num(_basis(b).get("float_pct_on_file"))
    src, asof = b.get("float_source"), b.get("float_asof")
    fu = _basis(b).get("float_update")
    if fr == BM.REFUSE_DILUTED and isinstance(fu, dict) and _pos_int(fu.get("replaced_shares")):
        # 2026-11-24 later — the stale float is the REPLACED one (its date and count run the dilution check), not
        # Yahoo's newer read that heads the block
        fl = _pos_int(fu["replaced_shares"])
        src, asof = FLOAT_SOURCE, _iso_date(fu.get("replaced_asof"))
        # `float_pct_on_file` is on this float already (basis_math, refix 3). An executed split between its date and
        # the settlement makes that % a cross-split number (KITT: a 9/3 float vs a short count after the 9/25 1-for-6),
        # so no "would read" is said then.
        ex = [r for r in (_basis(b).get("splits") or []) if isinstance(r, dict) and r.get("when") == "executed"
              and isinstance(r.get("execution_date"), str)]
        if not BM.same_side(fu.get("replaced_asof"), b.get("settlement_date"), ex):
            pof = None
    s = "not shown — %s" % why
    if isinstance(fl, int):
        s += "; the float on file (%s, %s, as of %s)" % (format(fl, ","), src or "n/a", asof or "n/a")
        if pof is not None:
            s += " would read %.2f%%" % pof
    return s


FLOAT_EXCEEDS_SHARES = "float_exceeds_shares_out"
SHORT_EXCEEDS_FLOAT = "short_exceeds_float"
# Short interest above the float is possible (re-lent shares — GameStop 2021),
# but not when it is also at most this share of shares outstanding: then the
# float on file is the wrong number, not the short position.
SUSPECT_MAX_SHARES_OUT_FRACTION = 0.5


def _float_suspect(si, fl, so) -> Optional[str]:
    """Why the float on file cannot head the chip, or None. A genuinely small
    float (UI: insiders hold ~93%) is NOT suspect — only a float that is
    larger than shares outstanding, or smaller than a short position that is
    itself well under shares outstanding."""
    if not (fl and so) or si is None:
        return None
    if fl > so:
        return FLOAT_EXCEEDS_SHARES
    if si > fl and si <= so * SUSPECT_MAX_SHARES_OUT_FRACTION:
        return SHORT_EXCEEDS_FLOAT
    return None


def _conflict(b: dict) -> bool:
    return bool(b.get("float_suspect"))


def _conflict_sentence(b: dict) -> str:
    fl = _human_shares(b["float_shares"])
    so = _human_shares(b["shares_outstanding"])
    if b.get("float_suspect") == SHORT_EXCEEDS_FLOAT:
        return ("⚠ The float on file (%s) is smaller than the shares sold short while "
                "shares outstanding is %s — the float looks wrong, so the %% shown is of "
                "shares outstanding." % (fl, so))
    return ("⚠ The float on file (%s) is larger than shares outstanding (%s) — the two "
            "counts disagree, so the %% shown is of shares outstanding." % (fl, so))


def chip_text(b: Optional[dict]) -> Optional[str]:
    if not b or b.get("status") == "no_record" or b.get("si_shares") is None:
        return None
    basis = b.get("headline_basis")
    if basis == "float":
        tier = b.get("tier")
        word = TIER_WORDS.get(tier) if isinstance(tier, str) else None     # an unknown key: no word, never a guess
        head = "%s float" % _pct_tier(b["pct_of_float"])
        if word:
            head = "%s %s" % (word, head)
        if b.get("float_check") == FLOAT_UNCONFIRMED:                    # stale too — the flag never drops
            head += " · " + FLOAT_UNCONFIRMED_WORD
    elif basis == "shares_out":
        head = "%s shs out" % _pct_tier(b["pct_of_shares_out"])
    else:
        head = "%s sh" % _human_shares(b["si_shares"])
    parts = ["%s SI %s" % (GLYPH, head)]
    # A provider 0 next to a positive short count is not a readable figure:
    # drop the segment (the chip never shows "0.0d"); the hover keeps it.
    # 🩳 2026-11-26 (A4): shares short ÷ average daily volume when both are on file; else the provider's figure, its
    # FINRA floor printed as "≤1d".
    calc = dtc_computed(b)
    if calc is not None:
        parts.append("%sd" % _dtc1(calc))
    elif b.get("days_to_cover") is not None and b["days_to_cover"] > 0:
        parts.append(DTC_CHIP_FLOOR if b["days_to_cover"] == DTC_FINRA_FLOOR else "%sd" % _dtc1(b["days_to_cover"]))
    parts.append(_md(b["settlement_date"]))
    if b.get("stale"):
        parts.append("stale")
    parts.extend(_flag_shorts(b))                    # 🩳 2026-11-24 — the share-basis flags, LAST
    return " · ".join(parts)


def _change_phrase(b: dict, *, with_prev_count: bool) -> str:
    prev = b.get("prev_settlement_date")
    if not prev:
        return "no prior settlement on file"
    ch = _basis(b).get("change")
    if isinstance(ch, dict) and isinstance(ch.get("words"), str):        # 🩳 2026-11-24 [C2] — across a split
        if ch.get("same_day") or _num(ch.get("pct")) is None:
            head = "no %% vs %s" % prev
            if with_prev_count and b.get("prev_si_shares") is not None:
                head += " (%s then)" % format(b["prev_si_shares"], ",")
            return "%s — %s" % (head, ch["words"])
        return "%+.1f%% vs %s, split-adjusted — %s" % (_num(ch.get("pct")), prev, ch["words"])
    chg = b.get("si_change_pct")
    head = ("%+.1f%% vs %s" % (chg, prev)) if chg is not None else ("prior settlement %s" % prev)
    if with_prev_count and b.get("prev_si_shares") is not None:
        head += " (%s)" % format(b["prev_si_shares"], ",")
    return head


def title_text(b: dict, v: Optional[dict] = None, entry: Optional[str] = None) -> str:
    if not b or b.get("status") == "no_record" or b.get("si_shares") is None:
        return (b or {}).get("title") or "Short interest: not read."
    seg = ["%s Short interest — FINRA settlement %s (published ~%s)."
           % (GLYPH, b["settlement_date"], b["published_on"])]
    seg.append("%s shares short (%s)." % (format(b["si_shares"], ","),
                                          _change_phrase(b, with_prev_count=False)))
    refusal = _refusal_line(b, v)
    if b.get("pct_of_float") is not None:
        s = "%s of float — float %s, %s" % (_pct_tier(b["pct_of_float"]),
                                           _human_shares(b["float_shares"]), b["float_source"])
        if b.get("float_asof"):
            s += ", as of %s" % b["float_asof"]
        seg.append(s + ".")
    elif refusal:
        seg.append("%% of float: %s." % refusal)
    else:
        seg.append("% of float: not read (no float on file).")
    if b.get("pct_of_shares_out") is not None:
        s = "%s of shares outstanding — %s, %s" % (
            _pct_tier(b["pct_of_shares_out"]), _human_shares(b["shares_outstanding"]),
            b["shares_source"])
        if b.get("shares_asof"):
            s += ", as of %s" % b["shares_asof"]
        seg.append(s + ".")
    else:
        seg.append("% of shares outstanding: not read.")
    ts = _tier_sentence(b)
    if ts is not None:
        seg.append("Tier: " + ts)
    fs = _float_sentence(b)
    if fs is not None:
        seg.append("Float check: " + fs)
    calc = dtc_computed(b)                           # 🩳 2026-11-26 (A4) — the division, then the provider's figure
    if calc is not None or b.get("days_to_cover") is not None:
        seg.append(_dtc_sentence(b, calc))
    else:
        seg.append("Days to cover: not read.")
    if b.get("stale"):
        seg.append("STALE — %s." % b["stale_reason"])
    if _conflict(b):
        seg.append(_conflict_sentence(b))
    seg.extend(_basis_sentences(b, v))               # 🩳 2026-11-24 — notes, flag texts, the share-count check
    if isinstance(entry, str) and entry.strip():     # 🩳 2026-11-27 — the on-entry source check, one sentence
        seg.append("%s: %s" % (ROW_ENTRY_CHECK, entry if entry.endswith(".") else entry + "."))
    seg.append(_NOT_A_FORECAST)
    seg.append("Source: %s. Not advice." % b["source"])
    return " ".join(seg)


def _basis_sentences(b: dict, v: Optional[dict]) -> list:
    out = []
    if isinstance(v, dict):
        out += [x for x in (v.get("title_lines") or []) if isinstance(x, str) and x]
    out += [t if t.endswith(".") else t + "." for t in _flag_texts(b)]
    out += SCK.title_sentences(b)                    # 🩳 2026-11-26 — the two floats (empty when the flag carries them)
    out += _issuance_sentences(b)                    # 🩳 2026-11-26 (spec sishares §3.2) — the counts row is NOT here
    if isinstance(v, dict) and isinstance(v.get("check_text"), str) and v["check_text"]:
        out.append("Share-count check: " + v["check_text"])
    return out


ISSUANCE_SENTENCE = "Issuance on file: %s%s."


def _issuance_sentences(b: dict) -> list:
    """One short sentence per 6-K the SEC full-text search matched ("Issuance on file: 6-K 11/4, 33,185,841 shares.")."""
    out = []
    for i in _basis(b).get("issuances") or []:
        if not isinstance(i, dict) or not isinstance(i.get("label"), str) or not i["label"]:
            continue
        n = _pos_int(i.get("shares"))
        out.append(ISSUANCE_SENTENCE % (i["label"], (", %s shares" % format(n, ",")) if n else ""))
    return out


def _basis_rows(b: dict, v: Optional[dict]) -> list:
    if isinstance(v, dict):
        return [r for r in (v.get("rows") or [])
                if isinstance(r, dict) and isinstance(r.get("k"), str) and isinstance(r.get("v"), str)]
    return [{"k": "Share-count check", "v": t} for t in _flag_texts(b)]


def rows_for(b: dict, v: Optional[dict] = None) -> list:
    if not b or b.get("status") == "no_record" or b.get("si_shares") is None:
        return list((b or {}).get("rows") or [])
    verdict = v
    rows = [{"k": "Settlement", "v": "%s (FINRA; published ~%s)"
             % (b["settlement_date"], b["published_on"])}]
    rows.append({"k": "Shares short", "v": "%s · %s" % (
        format(b["si_shares"], ","), _change_phrase(b, with_prev_count=True))})
    refusal = _refusal_line(b, verdict)
    if b.get("pct_of_float") is not None:
        v = "%s — float %s (%s" % (_pct_tier(b["pct_of_float"]), format(b["float_shares"], ","),
                                   b["float_source"])
        v += (", as of %s)" % b["float_asof"]) if b.get("float_asof") else ")"
    elif refusal:
        v = refusal
    else:
        v = "not read — no float on file"
    rows.append({"k": "% of float", "v": v})
    if b.get("pct_of_shares_out") is not None:
        v = "%s — shares outstanding %s (%s" % (
            _pct_tier(b["pct_of_shares_out"]), format(b["shares_outstanding"], ","),
            b["shares_source"])
        v += (", as of %s)" % b["shares_asof"]) if b.get("shares_asof") else ")"
    else:
        v = "not read — no shares outstanding on file"
    rows.append({"k": "% of shares outstanding", "v": v})
    ts = _tier_sentence(b)
    if ts is not None:
        rows.append({"k": "Tier", "v": ts + " Ladder: " + _ladder() + "."})
    fs = _float_sentence(b)
    if fs is not None:
        rows.append({"k": "Float check", "v": fs})
    dtc = b.get("days_to_cover")
    calc = dtc_computed(b)                           # 🩳 2026-11-26 (A4)
    if calc is not None:
        v = "%.2f — %s shares short ÷ %s average daily volume (the provider's window)" % (
            calc, format(b["si_shares"], ","), format(b["avg_daily_volume"], ","))
    elif dtc is None:
        v = "not read"
    else:
        v = "%.2f — the provider's figure" % dtc
    notes = _dtc_notes(b, calc) if (calc is not None or dtc is not None) else ""
    if notes:
        v += "." + notes
    rows.append({"k": "Days to cover", "v": v})
    if b.get("stale") is True:
        v = "STALE — %s" % b["stale_reason"]
    elif b.get("stale") is False:
        v = "current — next settlement %s, due ~%s" % (b["next_settlement_date"],
                                                        b["next_due_on"])
    else:
        v = "not read — the settlement date could not be read"
    rows.append({"k": "Freshness", "v": v})
    rows.append({"k": "Source", "v": b["source"]})
    if _conflict(b):
        rows.append({"k": "⚠ Counts disagree", "v": _conflict_sentence(b)})
    brows = _basis_rows(b, verdict)
    rows.extend(brows)                               # 🩳 2026-11-24 — notes, flags, the share-count check
    src = SCK.rows(b)                                # 🩳 2026-11-26 — ONE "Float sources" row, right after Share counts
    if src:
        at = next((i for i, r in enumerate(rows) if r.get("k") == BM.ROW_SHARE_COUNTS), None)
        if at is not None:
            rows[at + 1:at + 1] = src
        elif brows:
            rows[-1:-1] = src
        else:
            rows.extend(src)
    return rows


# ───────────────────────────────────────────── the map (ONE read)
def si_map(symbols, db=None, today=None, basis_over=None) -> dict:
    """{SYM: block} for up to MAP_MAX_SYMBOLS names — ONE `$in` read of the
    short-INTEREST cache through `client.short_interest_map`. Never fetches; a
    name with no doc is absent, never zero-filled.

    🩳 2026-11-26 (spec floatguard §3.5, C2) — `basis_over` = {SYM: {top-level key: value}}: for a name that HAS a
    loaded basis doc, `{**doc, **over}` is what si_block receives (the audit's dry run lays a fetched second float /
    a wider splits read over the stored doc). In memory only; the loaded doc is not mutated; a name with no stored doc
    gets no overlay; None = the path as before, byte for byte."""
    syms: list = []
    for s in symbols or []:
        s = str(s or "").strip().upper()
        if s and s not in syms:
            syms.append(s)
    syms = syms[:MAP_MAX_SYMBOLS]
    if not syms:
        return {}
    docs = SIC.short_interest_map(syms, db=db) or {}
    # 🩳 2026-11-24 — the share-basis docs (ONE `$in` read through share_basis.load; {} on any failure).
    bdocs = _basis_docs([s for s in syms if s in docs], db) if docs else {}
    # 🩳 2026-11-27 — the on-entry source check's sentences (ONE `$in` read through entry_check.load; {} on any failure)
    ents = _entry_words([s for s in syms if s in docs], today, db) if docs else {}
    if isinstance(basis_over, dict) and basis_over:
        over = {str(k).strip().upper(): o for k, o in basis_over.items() if isinstance(o, dict) and o}
        bdocs = {k: ({**d, **over[k]} if k in over else d) for k, d in bdocs.items()}
    out: dict = {}
    for sym in syms:
        doc = docs.get(sym)
        if doc is None:
            continue
        d = dict(doc)
        d.setdefault("symbol", sym)
        try:
            blk = (si_block(d, today, basis=bdocs.get(sym), entry=ents[sym]) if sym in ents
                   else si_block(d, today, basis=bdocs.get(sym)))
        except Exception as exc:                               # noqa: BLE001
            log.warning("short_interest.read: block %s failed: %s", sym, type(exc).__name__)
            blk = None
        if blk is not None:
            out[sym] = blk
    return out


def _basis_docs(syms, db=None) -> dict:
    """{SYM: share-basis doc} — the seam to short_interest.share_basis.load (lazy). Never fetches; {} on ANY failure."""
    if not syms:
        return {}
    try:
        from short_interest import share_basis as SB
        got = SB.load(list(syms), db=db)
    except Exception as exc:                                   # noqa: BLE001 — a missing basis is an unchecked name
        log.warning("short_interest.read: share-basis load failed: %s", type(exc).__name__)
        return {}
    if not isinstance(got, dict):
        return {}
    return {str(k).upper(): v for k, v in got.items() if isinstance(v, dict)}


def _entry_words(syms, today=None, db=None) -> dict:
    """{SYM: sentence} — the seam to short_interest.entry_check (lazy): `load` for today's session + `words` per row.
    Never fetches; {} on ANY failure (an ImportError included) — the block is then exactly as before."""
    if not syms:
        return {}
    try:
        from short_interest import entry_check as EC
        got = EC.load(list(syms), _today(today).isoformat(), db=db)
        if not isinstance(got, dict):
            return {}
        out = {}
        for k, row in got.items():
            w = EC.words(row)
            if isinstance(w, str) and w.strip():
                out[str(k).strip().upper()] = w
        return out
    except Exception as exc:                                   # noqa: BLE001 — no entry sentence, never a lost chip
        log.warning("short_interest.read: entry check read failed: %s", type(exc).__name__)
        return {}


# ───────────────────────────────────────────── ℹ️ rules section
def rules_section() -> dict:
    sec = {
        "title": "Short interest — FINRA's count of open short positions (display only)",
        "emoji": GLYPH,
        "picks": [
            "What it is: shares sold short and not yet bought back, reported by FINRA member "
            "firms for two settlement dates a month — the 15th (or the business day before) "
            "and the last business day — and published on the %s business day after (FINRA "
            "Rule 4560). This app reads it from Massive, which aggregates the FINRA reports."
            % _ordinal(FINRA_PUBLICATION_BDAYS),
            "% of float = shares short ÷ float; % of shares outstanding = shares short ÷ "
            "shares outstanding. Both counts are yfinance's (floatShares / sharesOutstanding, "
            "cached in shares_cache) and carry their own date; older per-name records use "
            "Massive's shares outstanding — the hover names which. The chip leads with % of float "
            "when a float is on file, otherwise % of shares outstanding, and says which. Sites "
            "define float differently, so the same count can read several points apart from "
            "one site to the next.",
            "%s Tier words on every chip, on the served %% of float: %s. EXTREME is %s, and short interest "
            "must also be at least %g%% of shares outstanding (SI_EXTREME_MIN_PCT_SHARES_OUT) — otherwise the "
            "float on file is unconfirmed: the word stops at %s and the chip says 'float unconfirmed'. No tier "
            "word on a stale read, a suspect float or a shares-outstanding-only read, and it never shows 0%%. "
            "On a 🎾 card a confirmed EXTREME label turns bold, and every 👀 Watch tile prints a short form. "
            "%s UNMEASURED."
            % (GLYPH, _ladder(), EXTREME_RULE_NOTE % SIC.SI_HIGH_PCT, SIC.SI_EXTREME_MIN_PCT_SHARES_OUT,
               TIER_WORDS[TIER_HIGH], EXTREME_STUDY_NOTE),
            "Days to cover = shares short ÷ average daily volume, as the provider computes it; "
            "the volume window differs between sites. The chip divides the two itself when both are on file, "
            "else prints the provider's figure (%s when it is %.2f).%s"
            % (DTC_CHIP_FLOOR, DTC_FINRA_FLOOR, DTC_FLOOR_NOTE),
            "Every number carries its settlement date. It reads STALE once a newer "
            "settlement's publication day plus %d business days has passed and this app "
            "still holds the older one. No record shows nothing on a card and 'not read' on "
            "the ticker page — never 0." % SI_INGEST_GRACE_BDAYS,
            "Not a forecast. Published studies find at most a small average effect across "
            "many stocks — one that shrank after it was published — and nothing about what "
            "one stock will do; part of any name's short interest is hedging (convertible "
            "bonds, options). UNMEASURED on this app's universe.",
            "Short VOLUME — the daily share of trades marked short — is a different series "
            "and is not this number.",
        ],
        "stops": ["No stop, no target, no size: a number and its date."],
        "alerts": ["Pushes nothing, gates nothing, sorts nothing and enters no live lane; the isolated Pounce "
                   "simulator (off) reads it to refuse simulated shorts."],
        "note": "A data label, not a rule or a signal. Not financial advice.",
    }
    # 🩳 2026-11-24 — the float-dilution / split sentence FOLDS onto the END of the '% of float = ' pick (index 1): the
    # section is at its 8-pick cap. Built from basis_math constants by name. A failure leaves the pick as it was.
    try:
        sec["picks"][1] = sec["picks"][1] + " " + BM.rules_sentence()
    except Exception as exc:                                   # noqa: BLE001
        log.warning("short_interest.read: basis sentence skipped: %s", type(exc).__name__)
    # 💸 2026-11-22 — the IBKR borrow sentence FOLDS into the short-volume pick (index 6): the section is at the
    # 8-pick cap once the 🔒 pick below appends. Lazy: borrow imports this module. A failure leaves the pick as it was.
    try:
        from short_interest import borrow as BR
        sec["picks"][-1] = sec["picks"][-1] + " " + BR.rules_pick()
    except Exception as exc:                                   # noqa: BLE001
        log.warning("short_interest.read: borrow sentence skipped: %s", type(exc).__name__)
    # 🔒 2026-11-22 — the Hard to borrow (Reg SHO threshold) tag's pick, APPENDED LAST so the EXTREME pick stays
    # at index 2. It makes this section 8 picks = the house cap (tests/test_rules_info.py:37); the next 🩳 line
    # must fold into an existing pick. Lazy: reg_sho imports this module.
    try:
        from short_interest import reg_sho as RS
        sec["picks"].append(RS.rules_pick())
    except Exception as exc:                                   # noqa: BLE001
        log.warning("short_interest.read: reg_sho pick skipped: %s", type(exc).__name__)
    # ⛔ 2026-11-23 — the SSR (SEC Rule 201) tag's sentence goes to the `alerts` list, never a pick: the section is at
    # its 8-pick cap and both end picks are pinned. Lazy: ssr imports this module. A failure leaves `alerts` as it was.
    try:
        from short_interest import ssr as SSR
        sec["alerts"].append(SSR.rules_line())
    except Exception as exc:                                   # noqa: BLE001
        log.warning("short_interest.read: ssr line skipped: %s", type(exc).__name__)
    return sec
