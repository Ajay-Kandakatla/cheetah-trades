"""🔭 Analyst targets — the pure math and words (spec analyst-targets rev 3, §3.1; 2026-12-27).

Ajay 2026-12-27: "get me a list of stocks that have high analyst rating vs they are not per analyst rating yet? create a
tab for me in chart maps like Gajjala… We already have analyst rating in our app…"

The ONE place the price / target arithmetic exists. The tab and the badge print what this module serves; no screen
repeats the math. Research / watch only: nothing here gates, ranks another board, alerts or orders. Nothing here is
measured.

PURE: standard library only. No database, no network, no clock: the caller passes `today` (an ET date) and every stored
value. The caller also passes `max_jump` (`prices.SPLICE_MAX_JUMP_RATIO`) and `window_days`
(`ACTIONS_WINDOW_DAYS` of the pulse copy), so neither number is typed again here.

Easy to get wrong, and pinned by the tests:
  - A re-fetched copy is not a fresh opinion. The main section needs no split on record in the window read AND the copy
    AND the latest single-firm action inside their cutoffs, so moving only the copy date can never put a name there.
  - The latest action is ONE firm's action. It does not date the consensus target, which has no date.
  - A stored prior / new target of 0.0 means "not given". It is never a $0 target, a cut or a raise.
  - A target change can be the split itself: $175 → $90 across a 2-for-1 split is no cut. `straddled_split` finds those; they are
    counted apart (`across_split`), never as a cut or a raise.
  - "No split record" is not "no split". Only a record that covers the whole span and was read after the copy is `ok`.
    `ok` is an internal key: no split found in the window read. It does not prove the target's share basis (which firms
    are in the average, and when each target was set, is not on file), so the key is never printed.
  - A price ratio can flag a scale problem; it cannot prove a split. Only a split record makes a name `quarantined`.
  - The analyst count on file counts EPS estimates, not price targets, so target coverage is unknown, never "not thin".
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

MARK = "🔭"
HEAD_TARGET = "mean"                                  # HIS CALL (provisional) — §7 #1
AT_BAND, BELOW_BAND = (0.60, 0.80), (0.20, 0.40)      # HIS CALL (provisional) — §7 #2; ratio space, both edges IN
COPY_FRESH_DAYS, COPY_OLD_DAYS = 7, 90                # HIS CALL (provisional) — §7 #4
ACTION_OLD_DAYS = 90                                  # HIS CALL (provisional) — §7 #5
THIN_COVERAGE_MAX = 4                                 # HIS CALL (provisional) — §7 #6
RATING_OLD_DAYS = 90                                  # HIS CALL (provisional) — §7 #7
HIGH_RATING_LABELS = ("Bullish", "Very Bullish")      # HIS CALL (provisional) — §7 #7
SPLIT_IGNORE_MAX = 1.05                               # HIS CALL (provisional) — §7 #8 (1 % stock dividends are not splits)
UNVERIFIED_LISTED = False                             # HIS CALL (provisional) — §7 #21; True = back in the dated sections
TARGET_COUNT_SOURCES = frozenset()                    # `n_analysts_source` values that count PRICE-TARGET analysts: none stored
CONSENSUS_DATE_TEXT = "unknown — provider gives none"
ACTIONS_SHOWN = 3
ACROSS_SPLIT = "across_split"                         # an action's `dir` when its target change may be a split

RATIO_DP = 6                 # the band is decided on round(P/T, 6), so float dust never moves a name off an edge
EDGE_NEAR_PCT = 0.1          # within this of a band edge a percent prints 2 decimals (display only)
TARGET_SOURCE = "Yahoo via yfinance"
RATING_SOURCE = "Finnhub counts, app label"
NO_LABEL = "—"               # `sepa.stock_analysis`'s label when there are no counts


# ───────────────────────────────────────────── small helpers
def _num(v: Any) -> Optional[float]:
    """A finite real number, else None. Never parses a string; a bool is not a number."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _pos(v: Any) -> Optional[float]:
    f = _num(v)
    return f if f is not None and f > 0 else None


def _get(d: Any, key: str) -> Any:
    return d.get(key) if isinstance(d, dict) else None


def _text(v: Any) -> Optional[str]:
    return v.strip() or None if isinstance(v, str) else None


def _day(v: Any) -> Optional[date]:
    """date | datetime | 'YYYY-MM-DD…' → date, else None."""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if not isinstance(v, str):
        return None
    try:
        return date.fromisoformat(v.strip()[:10])
    except ValueError:
        return None


def _instant(v: Any) -> Optional[float]:
    """Epoch seconds of an epoch number, an ISO string ('Z' allowed; no zone = UTC) or a datetime, else None."""
    if isinstance(v, str):
        try:
            v = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if isinstance(v, datetime):
        return (v if v.tzinfo is not None else v.replace(tzinfo=timezone.utc)).timestamp()
    return _pos(v)


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d is not None else None


def _md(v: Any) -> str:
    d = _day(v)
    return d.strftime("%m-%d") if d is not None else "an unknown day"


def _age(v: Any, today: date) -> Optional[int]:
    d = _day(v)
    return (today - d).days if d is not None else None


def _plural(n: int, one: str) -> str:
    return "%d %s%s" % (n, one, "" if n == 1 else "s")


def _first_upper(s: str) -> str:
    """Raise the first letter only: `str.capitalize` would lower-case a firm's name."""
    return s[:1].upper() + s[1:]


def _jump_ratio(a: Any, b: Any) -> Optional[float]:
    """How far apart two prices are, either way round (always >= 1); None when either is unusable."""
    x, y = _pos(a), _pos(b)
    return round(max(x / y, y / x), RATIO_DP) if x is not None and y is not None else None


def round_price(v: Any) -> Optional[float]:
    """2 decimals, 4 under $1 — serving only."""
    f = _num(v)
    return None if f is None else round(f, 4 if abs(f) < 1 else 2)


def price_text(v: Any) -> str:
    f = _num(v)
    return NO_LABEL if f is None else ("$%.4f" if abs(f) < 1 else "$%.2f") % f


# ───────────────────────────────────────────── the math
def price_target_math(price: Any, target: Any) -> Optional[dict]:
    """UNROUNDED {ratio P/T, discount_pct (1 − P/T)·100, upside_pct (T/P − 1)·100, midpoint P + (T − P)/2}, or None
    unless both are finite numbers above 0."""
    p, t = _pos(price), _pos(target)
    if p is None or t is None:
        return None
    return {"ratio": p / t, "discount_pct": (1 - p / t) * 100, "upside_pct": (t / p - 1) * 100,
            "midpoint": p + (t - p) / 2}


def _below(ratio_edge: float) -> float:
    return round((1 - ratio_edge) * 100, RATIO_DP)


EDGES_PCT = tuple(sorted(_below(r) for r in AT_BAND + BELOW_BAND))      # 20 / 40 / 60 / 80


def pct_text(discount: Any) -> str:
    """The size of a discount (or of a premium, when negative) without a % sign: 1 decimal, 2 within EDGE_NEAR_PCT of a
    band edge, so ratio 0.4004 reads 59.96 and not 60.0 under the 40–60 heading."""
    d = _num(discount)
    if d is None:
        return NO_LABEL
    near = any(abs(d - e) <= EDGE_NEAR_PCT + 1e-9 for e in EDGES_PCT)
    return ("%.2f" if near else "%.1f") % abs(d)


def discount_text(discount: Any) -> str:
    """'69.3% below' · '12.0% above' · 'at target' (exactly at it)."""
    d = _num(discount)
    if d == 0:
        return "at target"
    return NO_LABEL if d is None else "%s%% %s" % (pct_text(d), "below" if d > 0 else "above")


def served_math(m: Optional[dict]) -> Optional[dict]:
    """`price_target_math` rounded for the payload (ratio 4 dp, percentages 1 dp, prices 2 / 4 dp) + `discount_text`."""
    if not m:
        return None
    return {"ratio": round(m["ratio"], 4), "discount_pct": round(m["discount_pct"], 1) + 0.0,
            "discount_text": discount_text(m["discount_pct"]), "upside_pct": round(m["upside_pct"], 1) + 0.0,
            "midpoint": round_price(m["midpoint"])}


# ───────────────────────────────────────────── bands and sections
def _p(x: float) -> int:
    return int(round(x * 100))


# (key, label, listed), deepest first. Exhaustive, no overlap.
BANDS = (
    ("over_80_below", "More than %d%% below target" % (100 - _p(BELOW_BAND[0])), True),
    ("below_60_80", "%d–%d%% BELOW target" % (100 - _p(BELOW_BAND[1]), 100 - _p(BELOW_BAND[0])), True),
    ("below_40_60", "%d–%d%% below target" % (100 - _p(AT_BAND[0]), 100 - _p(BELOW_BAND[1])), True),
    ("at_60_80", "Price AT %d–%d%% of target (%d–%d%% below)" % (
        _p(AT_BAND[0]), _p(AT_BAND[1]), 100 - _p(AT_BAND[1]), 100 - _p(AT_BAND[0])), True),
    ("below_0_20", "Less than %d%% below target" % (100 - _p(AT_BAND[1])), False),
    ("at_or_above", "At or above target", False),
)
DEFAULT_BAND = "below_60_80"


def band_of(ratio: Any) -> Optional[str]:
    r = _pos(ratio)
    if r is None:
        return None
    r = round(r, RATIO_DP)
    if r < BELOW_BAND[0]:
        return "over_80_below"
    if r <= BELOW_BAND[1]:
        return "below_60_80"
    if r < AT_BAND[0]:
        return "below_40_60"
    if r <= AT_BAND[1]:
        return "at_60_80"
    return "below_0_20" if r < 1 else "at_or_above"


def _both_label() -> str:
    tail = "; no split on record, basis not proven"
    if COPY_OLD_DAYS == ACTION_OLD_DAYS:
        return "Our target copy and the latest single-firm action are both within %d days%s" % (COPY_OLD_DAYS, tail)
    return "Our target copy is within %d days and the latest single-firm action is within %d days%s" % (
        COPY_OLD_DAYS, ACTION_OLD_DAYS, tail)


SECTIONS = (                                          # (key, label), main list first
    ("both_dates", _both_label()),
    ("action_old", "Latest single-firm action is older than %d days, or none on file" % ACTION_OLD_DAYS),
    ("copy_old", "Our target copy is older than %d days" % COPY_OLD_DAYS),
    ("split_unverified", "Research only: split basis unverified"),
)


def section_of(copy_age: Optional[int], action_age: Optional[int], *, basis_state: Optional[str],
               read_failed: bool = False) -> str:
    """Ages in days. A basis that is not `ok` comes first, whatever the dates. An unknown copy age is never treated as
    fresh; an unknown action age or a failed action read is never treated as recent."""
    if basis_state != "ok" and not UNVERIFIED_LISTED:
        return "split_unverified"
    if copy_age is None or copy_age > COPY_OLD_DAYS:
        return "copy_old"
    if read_failed or action_age is None or action_age > ACTION_OLD_DAYS:
        return "action_old"
    return "both_dates"


def copy_age_key(age: Optional[int]) -> str:
    """The payload count a copy age falls in: copy_7d · copy_90d (8 to 90) · copy_older."""
    if age is None or age > COPY_OLD_DAYS:
        return "copy_older"
    return "copy_7d" if age <= COPY_FRESH_DAYS else "copy_90d"


def action_age_key(age: Optional[int]) -> str:
    if age is None:
        return "firm_action_none"
    return "firm_action_90d" if age <= ACTION_OLD_DAYS else "firm_action_older"


# ───────────────────────────────────────────── analyst actions
def actions_read_failed(error: Any) -> bool:
    """True when the copy's stored `error` has a part for the actions read ('; '-joined, each 'name: text')."""
    return isinstance(error, str) and any(p.strip().startswith("actions:") for p in error.split("; "))


def pt_change(prior: Any, new: Any) -> str:
    """cut · raise · same (both sides given) · new (only the new one) · none. 0 or less = not given."""
    a, b = _pos(prior), _pos(new)
    if b is None:
        return "none"
    if a is None:
        return "new"
    return "raise" if b > a else "cut" if b < a else "same"


def _prior_set_on(a: dict, actions: Any, prior: float) -> Optional[date]:
    """The day the same firm's action just before this one set exactly this prior target, when that action is on file."""
    day, firm = _day(a.get("date")), _text(a.get("firm"))
    before = [(d, _pos(x.get("new_pt"))) for x in actions if isinstance(x, dict) and firm and _text(x.get("firm")) == firm
              for d in [_day(x.get("date"))] if d is not None and day is not None and d < day and _pos(x.get("new_pt")) is not None]
    at, new = max(before, key=lambda x: x[0], default=(None, None))
    return at if new == prior else None


def straddled_split(a: Any, actions: Any, splits: List[dict], *, copy_day: Any, window_days: int) -> Optional[dict]:
    """The counted split (`counted_splits`) that this action's prior → new target change may be, or None.

    The day a prior target was set is not on file. When the same firm's own earlier action on file set it, that day decides:
    before the split = across it, after it = one share basis. Else the split must lie in the `window_days` up to the action, and
    the change is across it when it is no bigger once the prior is put on the new share basis. So $175 → $90 is the 2-for-1
    split, and $105 → $90 after it is a cut. It says "may be", never "is". An undated action is read at the copy day."""
    prior, new = _pos(_get(a, "prior_pt")), _pos(_get(a, "new_pt"))
    day = _day(_get(a, "date")) or _day(copy_day)
    if prior is None or new is None or day is None:
        return None
    set_on = _prior_set_on(a, actions or [], prior)
    for row in reversed(splits):
        at = _day(row["execution_date"])
        if at > day or (set_on is not None and set_on > at):
            continue
        if set_on is not None and set_on < at:
            return row
        if set_on is None and (day - at).days > window_days:
            continue
        one_basis = prior * float(row["split_from"]) / float(row["split_to"])
        if abs(math.log(new / one_basis)) <= abs(math.log(new / prior)):
            return row
    return None


def _action_row(a: dict, split: Optional[dict] = None) -> dict:
    """One served action. Across a split it is neither a cut nor a raise, has no percentage, and names the split."""
    prior, new = _pos(a.get("prior_pt")), _pos(a.get("new_pt"))
    pct = round((new / prior - 1) * 100, 1) + 0.0 if prior is not None and new is not None and not split else None
    out = {"day": _iso(_day(a.get("date"))), "firm": _text(a.get("firm")),
           "action": (_text(a.get("action")) or "").lower() or None,
           "from_grade": _text(a.get("from_grade")), "to_grade": _text(a.get("to_grade")),
           "prior": round_price(prior), "new": round_price(new), "dir": ACROSS_SPLIT if split else pt_change(prior, new), "pct": pct}
    return dict(out, split=split_on(split)) if split else out


def action_summary(actions: Any, today: date, *, error: Any = None, copy_day: Any = None, splits: Any = (),
                   window_days: int = 0) -> dict:
    """The stored broker actions, newest first (several on one day keep their order on file). `latest_single_firm*` = the
    newest dated action: one firm's, never the consensus. `latest_change` = the newest cut or raise. A change that may be one of
    `splits` (`straddled_split`) is in `across_split` and in no other count, `net` included. After a failed read every count is
    None (unknown), never 0, and the text says so."""
    failed = actions_read_failed(error)
    rows = [_action_row(a, straddled_split(a, actions, list(splits), copy_day=copy_day, window_days=window_days))
            for a in actions or [] if isinstance(a, dict)]
    rows.sort(key=lambda r: r["day"] or "", reverse=True)
    newest = next((r for r in rows if r["day"]), None) or {}
    latest, firm = newest.get("day"), newest.get("firm")
    age = _age(latest, today)
    ways = [r["dir"] for r in rows]
    cuts, raises = ways.count("cut"), ways.count("raise")
    kinds = [r["action"] for r in rows]
    change = next((r for r in rows if r["dir"] in ("cut", "raise")), None)
    if failed:
        text = "analyst actions could not be read on %s" % _md(copy_day)
    elif latest is None:
        text = "no dated action on file"
    else:
        text = "latest single-firm action %s, %s (%s)" % (_md(latest), firm or "firm not named", _plural(age, "day"))
    return {"n": None if failed else len(rows), "latest_single_firm_day": latest, "latest_single_firm_age_days": age,
            "latest_single_firm": firm,
            "cuts": None if failed else cuts, "raises": None if failed else raises,
            "net": None if failed else raises - cuts,
            "across_split": None if failed else ways.count(ACROSS_SPLIT),
            "upgrades": None if failed else kinds.count("up"), "downgrades": None if failed else kinds.count("down"),
            "latest_change": {k: change[k] for k in ("day", "firm", "prior", "new", "pct", "dir")} if change else None,
            "rows": rows[:ACTIONS_SHOWN], "read_failed": failed, "text": text}


# ───────────────────────────────────────────── the split / price basis
def _split_rows(split_doc: Any) -> Optional[list]:
    rows = _get(split_doc, "rows")
    return rows if isinstance(rows, list) else None


def _split_parts(r: Any) -> Optional[tuple]:
    """(day, from, to) of a stored split row, or None when any of the three cannot be read."""
    parts = (_day(_get(r, "execution_date")), _pos(_get(r, "split_from")), _pos(_get(r, "split_to")))
    return None if None in parts else parts


def counted_splits(split_doc: Any) -> List[dict]:
    """The usable rows of a stored split record that are bigger than SPLIT_IGNORE_MAX, oldest first."""
    out = []
    for r in _split_rows(split_doc) or []:
        parts = _split_parts(r)
        if parts is None or max(parts[2] / parts[1], parts[1] / parts[2]) <= SPLIT_IGNORE_MAX:
            continue
        out.append({"execution_date": parts[0].isoformat(), "split_from": r["split_from"], "split_to": r["split_to"]})
    return sorted(out, key=lambda r: r["execution_date"])


def split_record_usable(split_doc: Any, today: date) -> bool:
    """The record can answer "was there a split": read well, not on a day still to come, and every row readable. A row that
    cannot be read may be a split, so it is never "no split on record"."""
    rows, read_at = _split_rows(split_doc), _instant(_get(split_doc, "read_at"))
    return (_get(split_doc, "status") == "ok" and rows is not None and all(_split_parts(r) for r in rows)
            and (read_at is None or datetime.fromtimestamp(read_at, ET).date() <= today))


def split_words(row: dict) -> str:
    """'8-for-1 split' · '1-for-10 reverse split'."""
    to, fr = float(row["split_to"]), float(row["split_from"])
    return "%g-for-%g %s" % (to, fr, "reverse split" if to < fr else "split")


def split_on(row: dict) -> str:
    """'2-for-1 split on 2026-09-03'."""
    return "%s on %s" % (split_words(row), row["execution_date"])


def _split_text(row: dict, today: date, tail: str) -> str:
    """'8-for-1 split on 11-20' + `tail`, or for a day still to come '… announced for 01-06, not in effect yet.'"""
    day = _day(row["execution_date"])
    if day > today:
        return "%s announced for %s, not in effect yet." % (split_words(row), _md(day))
    return "%s on %s%s" % (split_words(row), _md(day), tail)


UNVERIFIED_WORDS = {
    "split_before_copy": "a split on record on or before our copy day",
    "no_record": "no usable split record on file",
    "record_starts_late": "the split record starts after the span it must cover",
    "record_read_before_copy": "the split record was read before our target copy",
    "move_after_record": "a large one-day move came on or after the day the split record was read",
}


def basis(*, fetched_at: Any, fetched_day: Any, latest_action_day: Any, price_at_copy: Any, close_on_copy_day: Any,
          glitch: Any, split_doc: Any, max_jump: float, window_days: int, today: date, last_step_day: Any = None) -> dict:
    """What the stored records say about the target's share basis: {state ok|unverified|quarantined|scale_unverified,
    reason, split, record_read_day, text}. First match wins. `quarantined` = a split on record after the copy, or that no
    later single-firm action follows; `scale_unverified` = our prices do not line up and the cause is not known;
    `unverified` = any other split on record up to the copy, or a record that cannot answer; `ok` = no split found in the
    window read, never proof of the basis.

    `close_on_copy_day` = our stored close for the copy's day; `glitch` = a one-session close move since the copy tripped
    `prices._is_scale_glitch`; `split_doc` = `si_share_basis.splits` or None. `last_step_day` = the newest day our
    closes moved more than `max_jump` in one session, or None. The span to cover always starts `window_days` before the
    copy: one firm's action after a split does not date the other targets in the average. A split announced for a day
    after `today` holds the name out too, in its own words; one already in effect is named first."""
    f_day, a_day = _day(fetched_day), _day(latest_action_day)
    start = f_day - timedelta(days=window_days) if f_day is not None else None
    doc = split_doc if isinstance(split_doc, dict) else {}
    read_at = _instant(doc.get("read_at"))
    read_day = _iso(datetime.fromtimestamp(read_at, ET).date()) if read_at is not None else None
    rows = counted_splits(doc)

    def newest_after(d: Optional[date]) -> Optional[dict]:
        hits = [r for r in rows if d is not None and _day(r["execution_date"]) > d]
        return ([r for r in hits if _day(r["execution_date"]) <= today] or hits or [None])[-1]

    def out(state: str, reason: Optional[str], text: str, split: Optional[dict] = None) -> dict:
        return {"state": state, "reason": reason, "split": split, "record_read_day": read_day, "text": text}

    hit = newest_after(f_day)
    if hit:
        return out("quarantined", "split_after_copy", _split_text(hit, today, ", after our target copy of %s." % _md(f_day)), hit)
    hit = newest_after(a_day)
    if hit:
        return out("quarantined", "split_after_action", _split_text(
            hit, today, ", after the latest single-firm action of %s." % _md(a_day)), hit)
    hit = newest_after(start) if a_day is None else None
    if hit:
        return out("quarantined", "split_no_action", _split_text(hit, today, ", and no dated single-firm action after it."), hit)
    gap = _jump_ratio(close_on_copy_day, price_at_copy)
    if gap is not None and gap > max_jump:
        return out("scale_unverified", "price_mismatch",
                   "Price scale unverified: Yahoo's price in the copy (%s) and our close that day (%s) do not match. "
                   "Cause not known." % (price_text(price_at_copy), price_text(close_on_copy_day)))
    if glitch:
        return out("scale_unverified", "price_glitch",
                   "Price scale unverified: a very large one-day move in our closes since the copy. Cause not known; it "
                   "can be a real move.")
    before = [r for r in rows if f_day is not None and _day(r["execution_date"]) <= f_day]
    if before:
        return out("unverified", "split_before_copy",
                   "split unverified: %s, on or before our copy day; the dates of the individual targets are not on file"
                   % split_on(before[-1]), before[-1])

    since, copied, step = _day(doc.get("since")), _instant(fetched_at), _day(last_step_day)
    if not split_record_usable(doc, today):
        reason = "no_record"
    elif since is None or start is None or since > start:
        reason = "record_starts_late"
    elif read_at is None or copied is None or read_at < copied:
        reason = "record_read_before_copy"
    elif step is not None and step.isoformat() >= read_day:         # on the read day, which came first is not on file
        reason = "move_after_record"
    else:
        return out("ok", None, "no split on record from %s to %s, the day it was read; not proof of the target's share basis"
                   % (_iso(since), read_day))
    return out("unverified", reason, "split unverified: %s" % UNVERIFIED_WORDS[reason])


def held_out(b: Optional[dict]) -> bool:
    """True when the name gets no math and no band because of its basis: every state but `ok` and `unverified`."""
    return (b or {}).get("state") not in ("ok", "unverified")


def live_jump(live: Any, last_close: Any, *, max_jump: float) -> bool:
    """The live price is further from our last stored close than `max_jump`, either way. Exactly at it = False; an
    unusable price = False (there is nothing to compare)."""
    r = _jump_ratio(live, last_close)
    return r is not None and r > max_jump


def live_jump_text(live: Any, last_close: Any, close_day: Any) -> str:
    return ("Price scale unverified: %s now vs %s at the %s close. Cause not known; it can be a real move. It returns when "
            "our daily bar catches up." % (price_text(live), price_text(last_close), _md(close_day)))


# ───────────────────────────────────────────── coverage and rating
def coverage(n: Any, source: Any) -> dict:
    """{target_n, thin, eps_n, source, text}. Only a `source` in TARGET_COUNT_SOURCES counts price-target analysts. Any
    other count is analysts with an EPS estimate, a different set: `target_n` and `thin` stay None (unknown), never False."""
    v = _num(n)
    count = int(v) if v is not None and v >= 0 else None
    is_target = isinstance(source, str) and source in TARGET_COUNT_SOURCES
    out = {"target_n": None, "thin": None, "eps_n": None if is_target else count, "source": source,
           "text": "coverage unknown"}
    if count is None:
        return out
    if is_target:
        out.update(target_n=count, thin=count <= THIN_COVERAGE_MAX,
                   text="%s with a price target" % _plural(count, "analyst"))
    else:
        out["text"] = "coverage unknown (EPS-estimate count %d shown for reference)" % count
    return out


def rating_block(analyst: Any, cached_at: Any, today: date) -> dict:
    """The app's stored consensus rating, copied (the label is never recomputed). The as-of is the newest month in its own
    history, not the day we read it."""
    a = analyst if isinstance(analyst, dict) else {}
    label, firms = _text(a.get("label")), _pos(a.get("firms_consolidated"))
    read = _instant(cached_at)
    read_iso = datetime.fromtimestamp(read, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if read is not None else None
    out = {"state": "unknown", "label": None, "score_0_10": None, "bullish_pct": None, "counts": None, "firms": None,
           "period": None, "period_age_days": None, "old": False, "prev": None, "source": RATING_SOURCE,
           "read_at": read_iso, "text": "rating unknown"}
    if a.get("available") is not True or label is None or label == NO_LABEL or firms is None:
        return out
    dist = a.get("distribution") if isinstance(a.get("distribution"), dict) else {}
    hist = [h for h in a.get("history") or [] if isinstance(h, dict)]
    period = _day(hist[-1].get("period")) if hist else None
    age = _age(period, today)
    score = _num(a.get("score_0_10"))
    out.update({
        "state": "known", "label": label, "score_0_10": score, "bullish_pct": _num(dist.get("bullish_pct")),
        "counts": {k: dist.get(k) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")}, "firms": int(firms),
        "period": _iso(period), "period_age_days": age, "old": age is not None and age > RATING_OLD_DAYS,
        "prev": {"period": _iso(_day(hist[-2].get("period"))), "score": _num(hist[-2].get("score"))}
        if len(hist) > 1 else None,
        "text": "%s%s · %s · %s" % (label, " %.1f/10" % score if score is not None else "", _plural(int(firms), "firm"),
                                    period.strftime("%Y-%m") if period else "month unknown")})
    return out


def rating_is_high(rating: Optional[dict]) -> bool:
    """The "high rating" filter. A rating flagged old still counts, with its chip."""
    r = rating or {}
    return r.get("state") == "known" and r.get("label") in HIGH_RATING_LABELS


# ───────────────────────────────────────────── flags (chips, never gates)
def flags(*, basis_block: Optional[dict], price_step: Optional[dict], copy_day: Any, copy_age: Optional[int],
          actions: dict, split_doc: Any, n_analysts: Any, n_analysts_source: Any, rating: Optional[dict],
          window_days: int, today: date) -> List[dict]:
    """[{key, tone warn|muted, text, title}] in the served order. `price_step` = {"ratio", "day"} of a stored one-session
    close move since the copy that is above `max_jump` and below the glitch ratio, or None."""
    out: List[dict] = []

    def add(key: str, text: str, title: str, tone: str = "warn") -> None:
        out.append({"key": key, "tone": tone, "text": text, "title": title})

    b = basis_block or {}
    if b.get("state") == "unverified":
        read = b.get("record_read_day")
        add("split_unverified", "split unverified", "%s. %s." % (
            UNVERIFIED_WORDS.get(b.get("reason"), "split record not usable").capitalize(),
            "Record read %s" % read if read else "No read on file"))
    if price_step:
        add("price_step", "%.2fx one-day move on %s, after this copy" % (price_step["ratio"], _md(price_step["day"])),
            "Our stored closes moved this much in one session after the target was copied. It can be a real move; it does "
            "not prove a split.")
    if copy_age is None or copy_age > COPY_OLD_DAYS:
        add("old_copy", "copy age unknown" if copy_age is None else "copy %d days old" % copy_age,
            "Our copy of the target is from %s; analysts may have changed it since." % _md(copy_day))
    age = actions.get("latest_single_firm_age_days")
    if actions.get("read_failed") or age is None or age > ACTION_OLD_DAYS:
        add("old_action", "actions not read" if actions.get("read_failed") else
            "no dated action" if age is None else "latest single-firm action %d days old" % age,
            "%s." % _first_upper(actions.get("text") or "no dated action on file"))
    cuts, raises = actions.get("cuts") or 0, actions.get("raises") or 0
    if cuts:
        text = "%s / %s in the %d days before the copy" % (_plural(cuts, "single-firm cut"), _plural(raises, "raise"), window_days)
        if actions.get("across_split"):
            text += " · %s not counted, may be the split" % _plural(actions["across_split"], "change")
        add("target_cuts", text, "Individual analyst targets: %s." % text)
    back = [r for r in counted_splits(split_doc) if float(r["split_to"]) < float(r["split_from"])]
    if back:
        when = back[-1]["execution_date"]
        text = "%s %s %s" % (split_words(back[-1]), "announced for" if _day(when) > today else "on", when)
        add("reverse_split", text, "On the split record we hold: %s." % text)
    c = coverage(n_analysts, n_analysts_source)
    if c["thin"] is True:
        add("thin_coverage", "thin: %s" % _plural(c["target_n"], "analyst"),
            "%s, %d or fewer is thin." % (c["text"], THIN_COVERAGE_MAX))
    r = rating or {}
    if r.get("old"):
        add("rating_old", "rating %d days old" % r["period_age_days"],
            "The newest rating month on file is %s." % str(r.get("period"))[:7])
    return out


# ───────────────────────────────────────────── the state of a name, and its chip
def usable_target(targets: Any) -> Optional[float]:
    return _pos(targets.get(HEAD_TARGET)) if isinstance(targets, dict) else None


def target_state(targets: Any, error: Any) -> str:
    """ok · fetch_failed (no usable target AND the copy stored an error) · no_target (none, and no error). For a copy we
    hold; with no copy at all the state is `block_state`'s `no_copy`."""
    if usable_target(targets) is not None:
        return "ok"
    return "fetch_failed" if error else "no_target"


def block_state(*, on_file: bool, targets: Any, error: Any, rating: Optional[dict], basis_block: Optional[dict],
                price: Any) -> str:
    """no_data (no target copy and no rating) · no_copy (a rating, and no target copy) · fetch_failed · no_target (a copy
    that holds none) · quarantined · scale_unverified · no_price · unverified · ok. `quarantined` needs a split on record, so a held-out name without one is `scale_unverified`."""
    if not on_file:
        return "no_copy" if (rating or {}).get("state") == "known" else "no_data"
    t = target_state(targets, error)
    if t != "ok":
        return t
    b = (basis_block or {}).get("state")
    if held_out(basis_block):
        return "quarantined" if b == "quarantined" else "scale_unverified"
    return "no_price" if _pos(price) is None else b


NO_COPY_WORDS = "target not copied"
NO_COPY_TITLE = "Target not copied: we hold no copy of a target or of broker actions for this name, so one may exist"


# Every analyst chip says whose opinion it is (Ajay 2026-12-31: "Make every analyst chip explicitly say Analyst: bullish (or
# respective rating)"). The rating is the brokers' consensus, never the chart's direction and never an entry read.
CHIP_LEAD = "%s Analyst:" % MARK
RATING_UNKNOWN_WORDS = "rating ?"
COMPACT_MAX_CHARS = 44          # the table-cell form; it wraps on whole words (was 32 before the "Analyst:" lead)
OPINION_TITLE = "Analyst opinion (broker consensus). Not the chart trend, not an entry verdict"


def chip_head(rating: Optional[dict]) -> str:
    """'🔭 Analyst: <served label>' · '🔭 Analyst: rating ?' for an unknown rating. The label is copied, never re-derived."""
    r = rating or {}
    return "%s %s" % (CHIP_LEAD, r.get("label") if r.get("state") == "known" and r.get("label") else RATING_UNKNOWN_WORDS)


def rating_as_of_words(rating: Optional[dict]) -> str:
    """' (YYYY-MM)' = the newest rating month on file, ' (YYYY-MM, old)' past RATING_OLD_DAYS, ' (month ?)' for a known
    rating with no month, '' for an unknown rating (nothing to date)."""
    r = rating or {}
    if r.get("state") != "known" or not r.get("label"):
        return ""
    if not r.get("period"):
        return " (month ?)"
    return " (%s%s)" % (str(r["period"])[:7], ", old" if r.get("old") else "")


def _chip_title(block: dict) -> str:
    price, tgt = block.get("price") or {}, block.get("target") or {}
    rating, acts, b = block.get("rating") or {}, block.get("actions") or {}, block.get("basis") or {}
    state = block.get("state")
    parts = [OPINION_TITLE]
    if price.get("value") is not None:
        parts.append("Price %s" % (price.get("text")
                                   or "%s as of %s" % (price_text(price["value"]), price.get("as_of") or "unknown")))
    else:
        parts.append("No price on file")
    copy_day = tgt.get("fetched_day")
    if state == "fetch_failed":
        parts.append("Target copy failed on %s" % _md(copy_day))
    elif copy_day:
        parts.append("Our copy %s" % _md(copy_day))
    if state == "no_copy":
        parts.append(NO_COPY_TITLE)
    else:
        parts.append("Consensus target date %s" % CONSENSUS_DATE_TEXT)
        parts.append(_first_upper(acts.get("text") or "no dated action on file"))
    if b.get("text"):
        parts.append("%s: %s" % ("Price scale check" if state == "scale_unverified" else "Split record",
                                 b["text"].rstrip(".")))
    parts.append("Rating month %s" % str(rating["period"])[:7] if rating.get("period") else
                 "Rating month unknown" if rating.get("state") == "known" else "Rating unknown")
    parts += [f["title"].rstrip(".") for f in block.get("flags") or []]
    parts.append("Sources: targets and actions %s; rating %s" % (TARGET_SOURCE, RATING_SOURCE))
    return ". ".join(parts) + "."


def chip(block: Optional[dict]) -> dict:
    """{state, tone muted|warn, text, compact, title}. Reads `state`, `price`, `target`, `math` (served), `rating`,
    `actions`, `basis`, `flags` of a block. The stored error is never read here, so it cannot be printed."""
    block = block or {}
    state = block.get("state") or "no_data"
    if state == "no_data":
        return {"state": state, "tone": "muted", "text": "%s no data on file" % CHIP_LEAD,
                "compact": "%s no data" % CHIP_LEAD,
                "title": "No target copy and no rating on file for this name. Unknown, not a low rating."}
    rating, tgt = block.get("rating") or {}, block.get("target") or {}
    short = chip_head(rating)
    head = "%s%s" % (short, rating_as_of_words(rating))
    pt = "PT %s" % price_text(tgt.get(HEAD_TARGET))
    tone = "muted"
    if state in ("ok", "unverified"):
        dist = (block.get("math") or {}).get("discount_text") or NO_LABEL
        warns = [f for f in block.get("flags") or [] if f.get("tone") == "warn"]
        text, compact = "%s · %s · %s" % (head, pt, dist), "%s · %s" % (short, dist)
        if state == "unverified":                     # "?" = not a name with no split on record in the window read
            compact += "?"
            warns = warns or [{"text": "split unverified"}]
        if warns:
            tone = "warn"
            text += " · ⚠ %s%s" % (warns[0]["text"], " +%d" % (len(warns) - 1) if len(warns) > 1 else "")
            compact += " ⚠"
    elif state == "quarantined":
        tone = "warn"
        text, compact = "%s · %s · split, basis unknown" % (head, pt), "%s · basis ? ⚠" % short
    elif state == "scale_unverified":
        tone = "warn"
        text, compact = "%s · %s · price scale unverified" % (head, pt), "%s · scale ? ⚠" % short
    elif state == "fetch_failed":
        text, compact = "%s · target copy failed %s" % (head, _md(tgt.get("fetched_day"))), "%s · copy failed" % short
    elif state == "no_copy":
        text, compact = "%s · %s" % (head, NO_COPY_WORDS), "%s · not copied" % short
    elif state == "no_price":
        text, compact = "%s · %s · no price" % (head, pt), "%s · no price" % short
    else:
        text, compact = "%s · no target" % head, "%s · no target" % short
    return {"state": state, "tone": tone, "text": text, "compact": compact, "title": _chip_title(block)}
