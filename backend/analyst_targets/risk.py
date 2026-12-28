"""🔭 Analyst targets — business-risk facts on record (follow-up spec 2026-12-27, §3.5).

Dot, for Ajay, 2026-12-27: "Do not label actual cash burn, debt, litigation, dilution, or target cuts as FUD-only; separate
negative sentiment from substantiated business risk, and show verification/source/time. Do not assume lack of adverse news
equals clean."

Display only: no gate, rank, alert or order reads this. Every signed-in user sees it, so nothing here reads the owner's news
reports (`fud.py`).

What is already stored about a company, one dated sentence per fact, each in one of four states:
  on_record       something was found. Its own day is printed, whatever its age.
  none_on_record  the record was really read, is not old, and holds nothing. The text names the span that was read.
  unknown         not stored, not readable, or read too long ago to say "none".
  not_checked     this app does not look for it. It is never "none".

Easy to get wrong, pinned by the tests:
  - A target change across a split on record can be the split (`T.straddled_split`). It is named as that, never counted as a
    cut, and with such a split in the window the record never says "none".
  - The stored SEC list keeps 8-K item codes, but only for the filings it was asked to keep. An Item 3.01 on it is a fact; its
    absence shows nothing.
  - An old read never says "none". It says the record is old, with its day.
  - No fact carries a warning word, a colour or a threshold: a rise of 0.4% and one of 137% use the same words (§7 #22).
  - A prospectus can be for debt, a registration may never be used, and Item 3.02 covers convertible notes. The words say so.
  - A bank or real-estate company has no comparable cash-flow or debt figure here: unknown, never "no debt".

PURE: no store, no network, no clock. The caller passes the stored docs and `today` (an ET date). The filing classes are
`short_interest.basis_math.filing_events`, the money words `words.money`.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, List, Optional

from sepa import analyst_targets as T
from sepa.analyst_pulse import ACTIONS_WINDOW_DAYS
from sepa.board_metrics import FINANCIALS_UNAVAILABLE, NON_OPERATING_SECTORS
from short_interest import basis_math as BM
from short_interest.share_basis import SB_REF_REFRESH_DAYS

from . import sales as SALES
from .words import money

SEC_LIST_OLD_DAYS = SB_REF_REFRESH_DAYS               # HIS CALL (provisional) — follow-up §7 #20; that store's own refresh

ON, NONE, UNKNOWN, NOT_CHECKED = "on_record", "none_on_record", "unknown", "not_checked"
STATES = (ON, NONE, UNKNOWN, NOT_CHECKED)

NOTE = ("Dated facts this app already stores, not a verdict. An empty record does not show that a risk is absent, and company "
        "news is not covered here.")
DELISTING_ITEM = "3.01"                               # the 8-K item: delisting, a missed listing rule, or a transfer of listing
LEGAL_TEXT = "Litigation, going-concern notes and delisting notices are not checked by this app: unknown."
LEGAL_REST = "litigation and going-concern notes are not checked by this app"
SECTOR_TEXT = "unknown: not comparable for a bank or a real-estate company"
NO_DAY = "a day that is not on file"

FINANCIALS = "Massive financial statements, our stored copy"
FACTS = (                                             # (key, label, source, what was read), in the served order
    ("target_cuts", "Target cuts", T.TARGET_SOURCE, "single-firm target changes, as Yahoo lists them"),
    ("share_count", "Share count", FINANCIALS, "average diluted shares, the latest reported quarter against the same quarter a year before"),
    ("share_filings", "SEC filings that can add shares", "SEC filing list, our stored copy",
     "form and date only; the documents were not read"),
    ("cash_flow", "Cash flow", FINANCIALS, "sums of four quarters; capital spending is a Yahoo figure"),
    ("debt", "Debt", "Yahoo, our stored copy", "a Yahoo figure; the filing is not identified"),
    ("legal", "Litigation, going concern, delisting notices", "SEC filing list, our stored copy",
     "only an 8-K with Item 3.01, when the list holds one; the documents were not read"),
)
LABELS = {key: label for key, label, _, _ in FACTS}
SHARE_REASONS = {                                     # `board_metrics.shares_yoy`'s stored reasons
    "no_year_ago_quarter": "no reported quarter exactly a year before to compare with",
    "unstable_share_basis": "the reported share count changes its basis between quarters",
    "split_suspected": "the filed share count is far from the shares outstanding, so a split or a recapitalisation may lie between them",
    FINANCIALS_UNAVAILABLE: "the financial statements could not be read",
}


# ───────────────────────────────────────────── small helpers
def _dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _et_day(stamp: Any) -> Optional[date]:
    """The ET day of an epoch or an ISO instant."""
    at = T._instant(stamp)
    try:
        return datetime.fromtimestamp(at, T.ET).date() if at is not None else None
    except (OverflowError, ValueError, OSError):
        return None


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d is not None else None


def _signed(v: float) -> str:
    return ("+" if v > 0 else "") + money(v)


def _fact(key: str, state: str, text: str, as_of: Optional[str] = None, short: Optional[str] = None) -> dict:
    return {"key": key, "state": state, "text": text, "as_of": as_of, "short": short}


def _old(key: str, day: Optional[date], today: date) -> dict:
    """Nothing was found, but the read is too old, undated, or dated in the future, so it cannot say "none"."""
    if day is None:
        return _fact(key, UNKNOWN, "unknown: the day the record was read is not on file")
    if day > today:
        return _fact(key, UNKNOWN, "unknown: the record is dated %s, a day still to come" % _iso(day), _iso(day))
    return _fact(key, UNKNOWN, "unknown: the record is old, dated %s" % _iso(day), _iso(day))


def _fresh(day: Optional[date], today: date, limit: int) -> bool:
    return day is not None and 0 <= (today - day).days <= limit


# ───────────────────────────────────────────── target cuts
MAY_BE_SPLIT = {"cut": "may be the split, not a cut", "raise": "may be the split, not a raise"}


def _move(day: Optional[date], a: dict) -> str:
    return "%s %s %s → %s" % (_iso(day) or "undated", T._text(a.get("firm")) or "firm not named",
                              T.price_text(T._pos(a.get("prior_pt"))), T.price_text(T._pos(a.get("new_pt"))))


def _target_cuts(pulse: Any, basis_doc: Any, today: date) -> dict:
    key, p = "target_cuts", _dict(pulse)
    if not p:
        return _fact(key, UNKNOWN, "unknown: no copy of the broker actions on file")
    copy = _et_day(p.get("fetched_at"))
    if T.actions_read_failed(p.get("error")):
        return _fact(key, UNKNOWN, "unknown: the broker actions could not be read", _iso(copy))
    stored = p.get("actions") if isinstance(p.get("actions"), list) else []
    rows = [(T._day(a.get("date")), a) for a in stored if isinstance(a, dict)]
    if not rows:
        return _fact(key, UNKNOWN, "unknown: no broker action on file", _iso(copy))
    start = copy - timedelta(days=ACTIONS_WINDOW_DAYS) if copy is not None else None
    splits = T.counted_splits(_dict(basis_doc).get("splits"))
    cuts, across = [], []
    for d, a in rows:
        way = T.pt_change(a.get("prior_pt"), a.get("new_pt"))
        split = T.straddled_split(a, stored, splits, copy_day=copy, window_days=ACTIONS_WINDOW_DAYS)
        if split:
            across.append((d, split, "%s %s (%s)" % (_move(d, a), MAY_BE_SPLIT.get(way, "may hide a change"), T.split_on(split))))
        elif way == "cut":
            cuts.append((d, a))
    across.sort(key=lambda x: _iso(x[0]) or "", reverse=True)
    marks = "".join(" · not counted: " + text for _, _, text in across)

    def in_window(found: list) -> list:                # a day after the copy, or none at all, is not a usable day
        return [(d, a) for d, a in found if d is not None and copy is not None and start <= d <= copy]
    inside, dated = in_window(rows), sorted(in_window(cuts), key=lambda x: x[0], reverse=True)
    short = T._plural(len(cuts), "target cut")
    if dated:
        day, a = dated[0]
        text = "%s in the %d days before our copy of %s, latest %s" % (
            T._plural(len(dated), "single-firm cut"), ACTIONS_WINDOW_DAYS, _iso(copy), _move(day, a))
        more = len(cuts) - len(dated)
        return _fact(key, ON, text + (" · %d more without a usable day" % more if more else "") + marks, _iso(day), short)
    if cuts:
        return _fact(key, ON, "%s without a usable day, in our copy of %s%s" % (T._plural(len(cuts), "single-firm cut"),
                                                                               _iso(copy) or NO_DAY, marks), _iso(copy), short)
    near = [s for s in splits if copy is not None and start <= T._day(s["execution_date"]) <= copy] or [s for _, s, _ in across[:1]]
    if near:
        return _fact(key, UNKNOWN, "unknown: %s, so a target change on file can be the split, and a cut can be hidden by it%s" % (
            T.split_on(near[-1]), marks), _iso(copy))
    if not inside and copy is not None:
        return _fact(key, UNKNOWN, "unknown: no broker action with a usable day on file", _iso(copy))
    if not _fresh(copy, today, T.COPY_OLD_DAYS):
        return _old(key, copy, today)
    text = "no cut among %s from %s to %s, the day we copied them" % (T._plural(len(inside), "broker action"), _iso(start), _iso(copy))
    more = len(rows) - len(inside)
    return _fact(key, NONE, text + (" · %d more without a usable day" % more if more else ""), _iso(copy))


# ───────────────────────────────────────────── share count
def _share_count(metrics: Any) -> dict:
    key, d = "share_count", _dict(_dict(metrics).get("shares_yoy"))
    pct = T._num(d.get("pct"))
    if pct is None:
        reason = d.get("reason")
        why = SHARE_REASONS.get(reason) if isinstance(reason, str) else None
        return _fact(key, UNKNOWN, "unknown: %s" % (why or "no year-on-year share count on file"))
    change = "{:+,.1f}%".format(pct).replace("-", "−")
    filed = _iso(T._day(d.get("filed")))
    quarters = "%s vs %s, " % (d["period"], d["prior_period"]) if T._text(d.get("period")) and T._text(d.get("prior_period")) else ""
    return _fact(key, ON, "share count %s in a year (%s%s)" % (change, quarters, "filed %s" % filed if filed else "filing day not on file"),
                 filed, "share count %s" % change)


# ───────────────────────────────────────────── SEC filings that can add shares
def _latest(n: int, what: str) -> str:
    return what if n == 1 else "latest " + what


PHRASES = {
    BM.KIND_UNREGISTERED: lambda n, form, day: "%s of equity securities (8-K Item 3.02, %s): can be shares, preferred, warrants or "
                                               "convertible notes" % (T._plural(n, "unregistered sale"), _latest(n, day)),
    BM.KIND_PROSPECTUS: lambda n, form, day: "%s (%s, %s), can be for debt or shares" % (
        T._plural(n, "prospectus filing"), _latest(n, form), day),
    BM.KIND_REGISTRATION: lambda n, form, day: "%s (%s, %s), may never be used" % (
        T._plural(n, "registration statement"), _latest(n, form), day),
    BM.KIND_FOREIGN_ISSUANCE: lambda n, form, day: "%s with issuance words (%s); the %s not read here" % (
        T._plural(n, "6-K report"), _latest(n, day), "document was" if n == 1 else "documents were"),
}


def filing_phrase(kind: str, events: List[dict]) -> str:
    """One kind's filings, newest first, in words. A kind without its own words is still named, never dropped."""
    n, form, day = len(events), events[0]["form"], events[0]["filed"]
    if kind in PHRASES:
        return PHRASES[kind](n, form, day)
    return "%s (%s, %s)" % (T._plural(n, "other filing"), _latest(n, form), day)


def _share_filings(basis_doc: Any, today: date) -> dict:
    key, sec = "share_filings", _dict(_dict(basis_doc).get("sec"))
    since, read = T._day(sec.get("since")), _et_day(sec.get("read_at"))
    if sec.get("status") != "ok" or since is None:
        return _fact(key, UNKNOWN, "unknown: no readable SEC filing list on file")
    filings, cap = sec.get("filings") if isinstance(sec.get("filings"), list) else [], sec.get("filings_cap")
    if cap:                                            # the list was cut to its newest rows, so it starts on the oldest one kept
        kept = [d for d in (T._day(f.get("filed")) for f in filings if isinstance(f, dict)) if d is not None]
        since = max(since, min(kept)) if kept else since
    events = BM.filing_events(filings, _iso(since), cap)["events"]
    if events:
        kinds: dict = {k: [] for k in PHRASES}
        for e in events:
            kinds.setdefault(e["kind"], []).append(e)
        listed = "list read %s, back to %s" % (_iso(read) or "on " + NO_DAY, _iso(since))
        return _fact(key, ON, " · ".join([filing_phrase(k, ev) for k, ev in kinds.items() if ev] + [listed]),
                     max(e["filed"] for e in events), T._plural(len(events), "SEC filing") + " that can add shares")
    if not _fresh(read, today, SEC_LIST_OLD_DAYS):
        return _old(key, read, today)
    return _fact(key, NONE, "none in the SEC list from %s to %s, the day we read it" % (_iso(since), _iso(read)), _iso(read))


# ───────────────────────────────────────────── litigation, going concern, delisting notices
def _legal(basis_doc: Any, today: date) -> dict:
    """An 8-K with Item 3.01 on the stored list, whatever its age. Without one: old list = unknown, else not checked, never "none"."""
    key, sec = "legal", _dict(_dict(basis_doc).get("sec"))
    read = _et_day(sec.get("read_at"))
    days = [f["filed"] for f in BM._filings(sec.get("filings"))        # newest first
            if f["form"].upper().startswith(BM.FILING_8K_FORM) and DELISTING_ITEM in [x.strip() for x in f["items"].split(",")]]
    if days:
        text = ("%s (8-K Item %s, %s): of delisting, of a missed listing rule, or of a transfer of listing · list read %s; %s" % (
            T._plural(len(days), "notice"), DELISTING_ITEM, _latest(len(days), days[0]), _iso(read) or "on " + NO_DAY, LEGAL_REST))
        return _fact(key, ON, text, days[0], "8-K Item %s of %s" % (DELISTING_ITEM, days[0]))
    if sec.get("status") == "ok" and not _fresh(read, today, SEC_LIST_OLD_DAYS):
        old = _old(key, read, today)
        return dict(old, text="%s; delisting notices %s" % (T._first_upper(LEGAL_REST), old["text"]))
    return _fact(key, NOT_CHECKED, LEGAL_TEXT)


# ───────────────────────────────────────────── cash flow and debt
def _not_operating(m: dict) -> bool:
    return m.get("balance_meaningful") is False or m.get("sector") in NON_OPERATING_SECTORS


def _cash_flow(metrics: Any, today: date) -> dict:
    key, m = "cash_flow", _dict(metrics)
    if _not_operating(m):
        return _fact(key, UNKNOWN, SECTOR_TEXT)
    c = _dict(m.get("capital_returns"))
    op, free = T._num(c.get("ttm_operating_cash_flow")), T._num(c.get("ttm_fcf"))
    end, filed = T._day(c.get("period_end")), _iso(T._day(c.get("filing_date")))
    if op is None:
        return _fact(key, UNKNOWN, "unknown: no four-quarter cash flow on file", filed)
    to = "four quarters to %s" % (_iso(end) or NO_DAY)
    if op < 0:
        figure = "operating cash flow %s" % _signed(op)
        return _fact(key, ON, "%s over the %s: cash is going out" % (figure, to), filed, figure)
    if free is None:
        return _fact(key, UNKNOWN, "unknown: operating cash flow %s over the %s, free cash flow not on file" % (_signed(op), to), filed)
    if free < 0:
        return _fact(key, ON, "operating cash flow %s, free cash flow %s after capital spending, %s" % (_signed(op), _signed(free), to),
                     filed, "free cash flow %s after capital spending" % _signed(free))
    if end is None:
        return _fact(key, UNKNOWN, "unknown: the quarter end of the cash flow is not on file", filed)
    if not _fresh(end, today, SALES.QUARTER_OLD_DAYS):
        return _fact(key, UNKNOWN, _old(key, end, today)["text"], filed)
    return _fact(key, NONE, "operating cash flow %s, free cash flow %s, %s" % (_signed(op), _signed(free), to), filed)


def _debt(metrics: Any, today: date) -> dict:
    key, m = "debt", _dict(metrics)
    if _not_operating(m):
        return _fact(key, UNKNOWN, SECTOR_TEXT)
    debt, cash, read = T._num(m.get("debt")), T._num(m.get("cash")), _et_day(m.get("fetched_at"))
    if debt is None or debt < 0:
        return _fact(key, UNKNOWN, "unknown: no debt figure on file", _iso(read))
    if debt > 0:
        return _fact(key, ON, "debt %s, cash %s, Yahoo figures read %s; balance-sheet date not given" % (
            money(debt), money(cash) if cash is not None else "not on file", _iso(read) or "on " + NO_DAY), _iso(read), "debt %s" % money(debt))
    if not _fresh(read, today, T.COPY_OLD_DAYS):
        return _old(key, read, today)
    return _fact(key, NONE, "debt $0 in the Yahoo figures read %s" % _iso(read), _iso(read))


# ───────────────────────────────────────────── the served block
def _line(facts: List[dict]) -> str:
    found = [f["short"] for f in facts if f["state"] == ON]
    missing = ["delisting notices" if f["key"] == "legal" else LABELS[f["key"]] for f in facts if f["state"] == UNKNOWN]
    legal = next(f["state"] for f in facts if f["key"] == "legal")
    parts = ["On record: %s." % " · ".join(found)] if found else []
    if missing:
        parts.append("Unknown: %s." % ", ".join(w if w.startswith("SEC") else w.lower() for w in missing))
    return " ".join(parts + ["Not checked: %s." % (LABELS["legal"].lower() if legal == NOT_CHECKED else "litigation, going concern")])


def block(*, pulse: Any, metrics: Any, basis_doc: Any, today: date) -> dict:
    """One name's `risk`: {"line", "facts": [{key, state, text, as_of}]}. `pulse` = its `analyst_pulse` doc, `metrics` = its
    `board_metrics` doc, `basis_doc` = its `si_share_basis` doc; None = nothing on file. A store that could not be read must
    stop the caller before this: a missing doc reads "unknown" here. Reads the docs, changes none."""
    facts = [_target_cuts(pulse, basis_doc, today), _share_count(metrics), _share_filings(basis_doc, today), _cash_flow(metrics, today),
             _debt(metrics, today), _legal(basis_doc, today)]
    return {"line": _line(facts), "facts": [{k: f[k] for k in ("key", "state", "text", "as_of")} for f in facts]}


def legend() -> dict:
    """The payload's `risk_legend`, served once."""
    return {"facts": [{"key": k, "label": lb, "source": src, "read": read} for k, lb, src, read in FACTS], "note": NOTE}
