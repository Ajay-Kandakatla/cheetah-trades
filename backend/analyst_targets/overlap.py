"""🔭 Analyst targets — the High ADR overlap (follow-up spec 2026-12-27, §3.4).

Dot, for Ajay, 2026-12-27: "Include a configurable research-only filter on the Analyst Targets/High ADR overlap: Bonde exactly
100, ADR >=6%, price <$15, market cap <$2B, price <= 0.5 * current consensus target; explicit cap/ADR/target/date/coverage
fields and UNKNOWN rather than false passes."

🔴 Outside Gajjala. A research filter on stored numbers, not measured. Display only: no gate, rank, alert or order reads this.

Five limits and the split record, one leg each. A name is `met` only when all five limits are known and met AND no split was
found in the window read; `fail` when one KNOWN leg misses its limit; else `unknown`.

Easy to get wrong, pinned by the tests:
  - A missing, old, undated or future-dated value is unknown. It is never a pass and never a fail.
  - The split leg never passes and never fails: `none_found` or `unknown`. No store holds the day each target was set, so no
    name's split basis is proven.
  - ADR needs BOTH figures on the same side of the limit: the High ADR tab's own, which can be days old, and the same formula
    on our stored bars.
  - The age of the latest single-firm action is printed beside the target and moves no name between the groups (§7 #21).
  - High ADR names without a target are judged on the rest, so they are counted and never vanish.

PURE: no store, no network, no clock. It judges the finished entries of `tab._entry` and changes none. The ADR formula is
`sepa.adr.adr_pct`, the High ADR membership `chart_maps.high_adr_tab.build`; neither is repeated here.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, FrozenSet, Iterable, List, Optional

from chart_maps import high_adr_tab
from sepa import adr
from sepa import analyst_targets as T

from . import sales as SALES
from .words import money

SCORE_EXACT = 100                                     # HIS CALL (provisional) — follow-up §7 #9 (his: "Bonde exactly 100")
ADR_MIN_PCT = adr.ADR_MOMENTUM_MIN                    # his 6%, by name
PRICE_MAX, CAP_MAX, RATIO_MAX = 15.0, 2_000_000_000, 0.5   # HIS CALL (provisional) — his three limits, 2026-12-27
TARGET_FIELD = T.HEAD_TARGET                          # HIS CALL (provisional) — follow-up §7 #8; "mean" or "median"
CAP_OLD_DAYS = T.COPY_OLD_DAYS                        # HIS CALL (provisional) — follow-up §7 #10
ADR_STALE_SEC = SALES.SALES_STALE_SEC                 # HIS CALL (provisional) — the app's own research limit
PRICE_DOUBT = ("price_mismatch", "price_glitch", "price_jump_live")

PASS, FAIL, UNKNOWN, NONE_FOUND = "pass", "fail", "unknown", "none_found"
MET = "met"
TARGET_FIELDS = ("mean", "median")
KNOWN_SCORE_STATES = ("pass", "fail")                 # a pending, stale or unknown sales read has no usable score

LEGS = (                                              # (key, label, the name used in `missing`), in the served order
    ("score", "Sales Confidence", "Sales Confidence"),
    ("adr", "ADR, 20 days", "ADR"),
    ("price", "Price", "price"),
    ("cap", "Market cap", "market cap"),
    ("target", "Price against target", "price against target"),
    ("basis", "Split basis", "split basis"),
)
SHORT = {key: short for key, _, short in LEGS}
SECTIONS = (                                          # (key, heading, chip)
    (MET, "Limits met, split basis not proven", "Limits met"),
    (UNKNOWN, "Undecided: something is missing", "Undecided"),
)
HONESTY = ("A research filter on stored numbers. Not a setup, not a signal, not measured. A missing value is never counted as a "
           "pass. No name's split basis is proven: the dates of the individual targets are not on file. Yahoo gives no target "
           "currency on file, so a foreign listing can show a false gap.")
NO_CURRENCY = "currency not on file"
ADR_SPLIT_WHY = "the two ADR figures fall on different sides of the limit"
NOT_IN_SCAN = "not in the latest SEPA scan"
NO_ADR = "no ADR in the latest SEPA scan"
ADR_NO_DAY = "the day of this figure is not on file"
STILL_TO_COME = "the day of the %s is still to come"

# ───────────────────────────────────────────── the limits
LIMITS = (                                            # (key, parameter, label, default, in range)
    ("score", "ov_score", "Sales Confidence", float(SCORE_EXACT), lambda v: 0 <= v <= 100),
    ("adr", "ov_adr", "ADR", float(ADR_MIN_PCT), lambda v: adr.ADR_LEADER_MIN <= v <= 100),
    ("price", "ov_price", "Price", float(PRICE_MAX), lambda v: v > 0),
    ("cap", "ov_cap", "Market cap", float(CAP_MAX), lambda v: v > 0),
    ("ratio", "ov_ratio", "Price against target", float(RATIO_MAX), lambda v: 0 < v <= 1),
)
IGNORED_WORDS = {
    "ov_score": "Sales Confidence limit", "ov_adr": "ADR limit", "ov_price": "price limit", "ov_cap": "market cap limit",
    "ov_ratio": "price against target limit", "ov_target": "mean or median choice",
}


def _asked(v: Any) -> Optional[str]:
    """The parameter's text, or None when it was not sent. A blank box is not a limit."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    return v.strip() if isinstance(v, str) else repr(v)


def _plain(v: float) -> str:
    return str(int(v)) if float(v).is_integer() and abs(v) < 1e15 else repr(float(v))


def limits(asked: Any = None) -> dict:
    """{"values": {score, adr, price, cap, ratio, target}, "ignored": [words], "params": {ov_*: text}} from the raw `ov_*`
    parameters. Junk or out of range = the default, and named in `ignored`. `params` holds what is not the default."""
    asked = asked if isinstance(asked, dict) else {}
    values, ignored, params = {}, [], {}
    for key, param, _, default, in_range in LIMITS:
        values[key], text = default, _asked(asked.get(param))
        if text is None:
            continue
        try:
            v = T._num(float(text))
        except ValueError:
            v = None
        if v is None or not in_range(v):
            ignored.append(IGNORED_WORDS[param])
        else:
            values[key] = v
            if v != default:
                params[param] = _plain(v)
    values["target"], text = TARGET_FIELD, _asked(asked.get("ov_target"))
    if text in TARGET_FIELDS:
        values["target"] = text
        if text != TARGET_FIELD:
            params["ov_target"] = text
    elif text is not None:
        ignored.append(IGNORED_WORDS["ov_target"])
    return {"values": values, "ignored": ignored, "params": params}


def limit_rows(values: dict) -> list:
    """The payload's `overlap.limits`: what each limit is set to, its default and its words."""
    words = {
        "score": "exactly %g" % values["score"], "adr": "%g%% or more, on both figures" % values["adr"],
        "price": "under $%s" % _plain(values["price"]), "cap": "under %s" % money(values["cap"]),
        "ratio": "at most %s%% of the %s target" % ("%g" % (values["ratio"] * 100), values["target"])}
    return [{"key": key, "param": param, "label": label, "value": values[key], "default": default, "text": words[key]}
            for key, param, label, default, _ in LIMITS]


# ───────────────────────────────────────────── the High ADR tab's own figure
def high_symbols(scan: Any) -> FrozenSet[str]:
    """The names on the 📏 High ADR tab, by its own `build`. ETFs are not in it."""
    return frozenset(r["symbol"] for r in high_adr_tab.build(scan)["rows"])


def etf_symbols(scan: Any) -> FrozenSet[str]:
    rows = scan.get("all_results") if isinstance(scan, dict) else None
    return frozenset(r["symbol"] for r in rows if isinstance(r, dict) and r.get("is_etf") and isinstance(r.get("symbol"), str)) \
        if isinstance(rows, list) else frozenset()


def _et_day(at: Optional[float]) -> Optional[date]:
    try:
        return datetime.fromtimestamp(at, T.ET).date() if at is not None else None
    except (OverflowError, ValueError, OSError):
        return None


def stored_adr(*, scan_row: Any, generated_at: Any, doc: Any, now: Any) -> dict:
    """The first ADR figure: {"pct", "as_of", "why"}. `why` is None only when the figure can be used.

    A fast-scan row (`from_cache`) copies its ADR from the research cache, so its day is the day THAT doc was read
    (`cached_at`), and only when the doc still holds the same figure and is not newer than the scan. Any other row was worked
    out by the scan itself, on the bars up to `as_of_close`. `generated_at` and `now` are instants."""
    row, d = (scan_row if isinstance(scan_row, dict) else None), (doc if isinstance(doc, dict) else {})
    if row is None:
        return {"pct": None, "as_of": None, "why": NOT_IN_SCAN}
    pct, at = T._num(row.get("adr_pct")), T._instant(now)
    if pct is None:
        return {"pct": None, "as_of": None, "why": NO_ADR}
    if row.get("from_cache"):
        read, scanned = T._instant(d.get("cached_at")), T._instant(generated_at)
        same = read is not None and scanned is not None and read <= scanned and T._num(d.get("adr_baseline")) == pct
        day = _et_day(read) if same else None
        age_sec = at - read if same and at is not None else None
    else:
        day, today = T._day(row.get("as_of_close")), _et_day(at)
        age_sec = (today - day).days * SALES.DAY_SEC if day is not None and today is not None else None
    if day is None or age_sec is None:
        return {"pct": pct, "as_of": None, "why": ADR_NO_DAY}
    why = "the figure is %d days old" % (age_sec // SALES.DAY_SEC) if age_sec >= ADR_STALE_SEC else None
    return {"pct": pct, "as_of": day.isoformat(), "why": why}


# ───────────────────────────────────────────── the legs
def _dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _leg(key: str, state: str, value: Any, text: str, source: Optional[str], as_of: Optional[str], why: Optional[str] = None) -> dict:
    return {"key": key, "label": next(lb for k, lb, _ in LEGS if k == key), "state": state, "value": value, "text": text,
            "source": source, "as_of": as_of, "why": why}


def _judged(ok: bool) -> str:
    return PASS if ok else FAIL


def _ago(age: int) -> str:
    return "%s ago" % T._plural(age, "day")


def _cap_text(v: float, limit: float) -> str:
    """`money`, or every dollar when its three digits would print the value as the limit itself."""
    return "${:,.0f}".format(v) if v != limit and money(v) == money(limit) else money(v)


def _price_text(v: float, limit: float) -> str:
    """The house price words, or every digit when they would print the value as the limit itself."""
    return "$" + _plain(v) if v != limit and T.price_text(v) == T.price_text(limit) else T.price_text(v)


def _score_leg(e: dict, lim: dict) -> dict:
    s = _dict(e.get("sales"))
    score, state = T._num(s.get("score")), s.get("state")
    text = "%s, limit exactly %g" % ("%g/100" % score if score is not None else "no usable score on file", lim["score"])
    source, day = T._text(s.get("source_text")), T._iso(T._day(s.get("source_day")))
    if score is None:
        return _leg("score", UNKNOWN, None, text, source, day, "no score on file")
    if state not in KNOWN_SCORE_STATES:
        return _leg("score", UNKNOWN, score, text, source, day, "the sales read is %s" % (
            state if state in ("pending", "stale") else UNKNOWN))
    return _leg("score", _judged(score == lim["score"]), score, text, source, day)


def _adr_leg(ctx: dict, lim: dict, today: date) -> dict:
    a, b = T._num(ctx.get("adr_pct")), T._num(ctx.get("adr_bars_pct"))
    a_day, b_day, why = T._day(ctx.get("adr_as_of")), T._day(ctx.get("adr_bars_day")), T._text(ctx.get("adr_why"))
    if a is None:
        first, why = "no figure from the SEPA scan", why or NO_ADR
    else:
        where = "on the High ADR tab" if a >= adr.ADR_LEADER_MIN else "in the SEPA scan, under the High ADR tab's floor"
        first = "%.2f%% %s (%s)" % (a, where, "read %s" % a_day.isoformat() if a_day else "day not on file")
        if why is None and a_day is None:
            why = ADR_NO_DAY
        elif why is None and a_day > today:
            why = STILL_TO_COME % "figure"
        elif why is None and (today - a_day).days * SALES.DAY_SEC > ADR_STALE_SEC:
            why = "the figure is %d days old" % (today - a_day).days
    if b is None or b_day is None:
        second, why = "no figure from our stored bars", why or "our stored bars cannot answer"
    else:
        second = "%.2f%% from our stored bars to %s" % (b, b_day.isoformat())
        if why is None and b_day > today:
            why = STILL_TO_COME % "last bar"
    sides = None if a is None or b is None else (a >= lim["adr"], b >= lim["adr"])
    if why is None and sides[0] != sides[1]:
        why = ADR_SPLIT_WHY
    return _leg("adr", UNKNOWN if why else _judged(sides[0]), a, "%s · %s" % (first, second), "SEPA scan and our stored daily bars",
                T._iso(b_day if b is not None and b_day else a_day), why)


def _raw_price(e: dict) -> Optional[float]:
    """The price a leg may use: None when there is none, or when its scale is in doubt. A split-only hold keeps it."""
    return None if _dict(e.get("basis")).get("reason") in PRICE_DOUBT else T._pos(_dict(e.get("price")).get("raw"))


def _price_leg(e: dict, lim: dict) -> dict:
    p, raw = _dict(e.get("price")), _raw_price(e)
    shown = T._pos(p.get("raw"))
    text = "no price on file" if shown is None else T._text(p.get("text")) or T.price_text(shown)
    if shown is not None and text.startswith(T.price_text(shown)):
        text = _price_text(shown, lim["price"]) + text[len(T.price_text(shown)):]
    source, as_of = T._text(p.get("source")), T._text(p.get("as_of"))
    if raw is None:
        why = "no live quote and no usable stored close" if shown is None else "the price scale is unverified"
        return _leg("price", UNKNOWN, None, text, source, as_of, why)
    return _leg("price", _judged(raw < lim["price"]), raw, text, source, as_of)


def _cap_leg(ctx: dict, lim: dict, today: date) -> dict:
    cap, day = T._pos(ctx.get("market_cap")), T._day(ctx.get("market_cap_as_of"))
    source = "Yahoo, our stored copy"
    if cap is None:
        return _leg("cap", UNKNOWN, None, "no market cap on file", source, None, "none on file")
    if day is None:
        return _leg("cap", UNKNOWN, cap, "%s, read on a day that is not on file, so its age is unknown" % _cap_text(cap, lim["cap"]), source, None,
                    "its age is unknown")
    age = (today - day).days
    if age < 0:
        return _leg("cap", UNKNOWN, cap, "%s, read %s, a day still to come" % (_cap_text(cap, lim["cap"]), day.isoformat()), source,
                    day.isoformat(), STILL_TO_COME % "read")
    text = "%s, read %s (%s), not today's" % (_cap_text(cap, lim["cap"]), day.isoformat(), _ago(age))
    if age > CAP_OLD_DAYS:
        return _leg("cap", UNKNOWN, cap, text, source, day.isoformat(), "read over %d days ago" % CAP_OLD_DAYS)
    return _leg("cap", _judged(cap < lim["cap"]), cap, text, source, day.isoformat())


def _target_of(e: dict, field: str) -> Optional[float]:
    return T._pos(_dict(e.get("raw_targets")).get(field))


def _ratio(e: dict, field: str) -> Optional[float]:
    """round(P/T, 6), or None without a usable price or target, or when the name is held out."""
    m = None if T.held_out(e.get("basis")) else T.price_target_math(_raw_price(e), _target_of(e, field))
    return round(m["ratio"], T.RATIO_DP) if m else None


def _ratio_text(r: float, limit: float) -> str:
    """One decimal, or four when one would print the value as the limit itself."""
    pct, edge = r * 100, limit * 100
    return "%.4f%%" % pct if r != limit and "%.1f" % pct == "%.1f" % edge else "%.1f%%" % pct


def _target_leg(e: dict, lim: dict) -> dict:
    t, field = _dict(e.get("target")), lim["target"]
    target, day, age = _target_of(e, field), T._day(t.get("fetched_day")), T._num(t.get("fetched_age_days"))
    r, basis = _ratio(e, field), e.get("basis")
    copied = "copied on a day that is not on file" if day is None or age is None else (
        "copied %s, a day still to come" % day.isoformat() if age < 0 else "copied %s (%s)" % (day.isoformat(), _ago(int(age))))
    why = None
    if not e.get("on_file"):
        text, why = "no target copy on file", "there is no target to compare with"
    elif target is None:
        text = "our target copy of %s failed" % (T._iso(day) or "an unknown day") if e.get("copy_failed") and not T.usable_target(
            e.get("raw_targets")) else "our copy of %s holds no %s target" % (T._iso(day) or "an unknown day", field)
        why = "no %s target on file" % field
    elif r is None:
        text = "%s target %s, %s" % (field, T.price_text(target), copied)
        why = ("the name is held out: its price or split basis is in doubt" if T.held_out(basis) else "no price to compare with")
    else:
        text = "%s of the %s target %s, %s" % (_ratio_text(r, lim["ratio"]), field, T.price_text(target), copied)
        if day is None or age is None:
            why = "the day of our target copy is not on file"
        elif age < 0:
            why = STILL_TO_COME % "target copy"
        elif age > T.COPY_OLD_DAYS:
            why = "our target copy is over %d days old" % T.COPY_OLD_DAYS
    return _leg("target", UNKNOWN if why else _judged(r <= lim["ratio"]), r, "%s; %s" % (text, NO_CURRENCY), T.TARGET_SOURCE,
                T._iso(day), why)


def _basis_leg(e: dict) -> dict:
    b = _dict(e.get("basis"))
    day, said = T._iso(T._day(b.get("record_read_day"))), T._text(b.get("text"))
    source = "our stored split record"
    if b.get("state") == "ok":                         # the engine's internal key: no split found in the window read
        return _leg("basis", NONE_FOUND, None, "%s; when each target was set is not on file, so the basis is not proven" % (
            (said or "no split on record in the window read").split(";")[0]), source, day)
    return _leg("basis", UNKNOWN, None, said or "no target on file, so no split basis to judge", source, day,
                "the share basis of the target is unknown")


def action(e: dict) -> dict:
    """The latest single-firm action, beside the target it does not date. It moves no name between the groups."""
    a = _dict(e.get("actions"))
    day, age, firm = T._day(a.get("latest_single_firm_day")), T._num(a.get("latest_single_firm_age_days")), T._text(a.get("latest_single_firm"))
    if a.get("read_failed"):
        text = "broker actions could not be read"
    elif day is None or age is None:
        text = "no dated action on file"
    else:
        text = "latest single-firm action %s, %s (%s)" % (day.isoformat(), firm or "firm not named", T._plural(int(age), "day"))
    old = bool(a.get("read_failed")) or day is None or age is None or age > T.ACTION_OLD_DAYS
    if day is not None and age is not None and not a.get("read_failed") and old:
        text += ", over %d days old" % T.ACTION_OLD_DAYS
    return {"day": T._iso(day), "age_days": int(age) if age is not None else None, "firm": firm, "old": old, "text": text}


def group_of(legs: List[dict]) -> str:
    """`met` needs all five limits passed and no split found; one known miss is `fail`; anything else is `unknown`."""
    states = {leg["key"]: leg["state"] for leg in legs}
    basis = states.pop("basis", UNKNOWN)
    if FAIL in states.values():
        return FAIL
    want = {key for key, _, _ in LEGS} - {"basis"}
    return MET if set(states) == want and set(states.values()) == {PASS} and basis == NONE_FOUND else UNKNOWN


def judge(e: dict, values: dict, today: date) -> dict:
    """One name's `overlap`: {group, legs, action, missing}. `e` = a finished entry; `values` = `limits(...)["values"]`."""
    ctx = _dict(e.get("context"))
    legs = [_score_leg(e, values), _adr_leg(ctx, values, today), _price_leg(e, values), _cap_leg(ctx, values, today),
            _target_leg(e, values), _basis_leg(e)]
    return {"group": group_of(legs), "legs": legs, "action": action(e),
            "missing": [SHORT[leg["key"]] for leg in legs if leg["state"] == UNKNOWN]}


def lookup_text(block: dict) -> str:
    """The lookup's sentence; for a name in `fail` it names the missed limits."""
    missing = "Missing: %s." % ", ".join(block["missing"]) if block["missing"] else None
    if block["group"] == MET:
        return "%s." % SECTIONS[0][1]
    if block["group"] == UNKNOWN:
        return "Undecided. %s" % missing
    missed = [SHORT[leg["key"]] for leg in block["legs"] if leg["state"] == FAIL]
    return " ".join(filter(None, ("Misses a known limit: %s." % ", ".join(missed), missing)))


# ───────────────────────────────────────────── every name
def has_target(e: dict) -> bool:
    return bool(e.get("on_file")) and T.target_state(e.get("raw_targets"), e.get("copy_failed")) == "ok"


def _names(n: int, verb: str) -> str:
    return "%s name%s %s%s" % ("{:,}".format(n), "" if n == 1 else "s", verb, "s" if n == 1 else "")


def _line(c: dict) -> str:
    no_target = ""
    if c["unknown_no_target"]:
        no_target = ", %s without a usable target" % ("1 of them a High ADR name" if c["unknown_no_target"] == 1 else
                                                      "{:,} of them High ADR names".format(c["unknown_no_target"]))
    return "%s the five limits, split basis not proven · %s undecided%s · %s a known limit" % (
        _names(c["met"], "meet"), "{:,}".format(c["unknown"]), no_target,
        "%s %s" % ("{:,}".format(c["fail"]), "misses" if c["fail"] == 1 else "miss"))


def build(entries: Iterable[dict], *, high: Iterable[str], etfs: Iterable[str], values: dict, today: date) -> dict:
    """{"met", "unknown", "fail": ordered lists of NEW entries carrying `overlap`, "counts", "line"}.

    Judged: every name with a target on file, plus every High ADR name, target or not. ETFs never are. `not_judged` counts
    the other names on file. The entries passed in are shared between users and are never touched."""
    high, etfs = frozenset(high), frozenset(etfs)
    out: dict = {MET: [], UNKNOWN: [], FAIL: []}
    n = {"judged": 0, MET: 0, UNKNOWN: 0, FAIL: 0, "fail_with_unknown": 0, "unknown_no_target": 0, "fail_no_target": 0,
         "not_judged": 0}
    for e in entries:
        target = has_target(e)
        if e["symbol"] in etfs or not (target or e["symbol"] in high):
            n["not_judged"] += 1 if e.get("on_file") else 0
            continue
        block = judge(e, values, today)
        group = block["group"]
        n["judged"] += 1
        n[group] += 1
        if group == FAIL and block["missing"]:
            n["fail_with_unknown"] += 1
        if not target and group != MET:
            n["%s_no_target" % group] += 1
        out[group].append(dict(e, overlap=block))

    def order(e: dict) -> tuple:
        r = _ratio(e, values["target"])
        return (len(e["overlap"]["missing"]) if e["overlap"]["group"] != MET else 0, r is None, r or 0, e["symbol"])
    for group in out:
        out[group].sort(key=order)
    return dict(out, counts=n, line=_line(n))
