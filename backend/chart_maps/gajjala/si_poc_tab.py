"""🎯 POC tracker — the served block of the 🎯 sub (2026-11-28, SPEC sipoc rev 2 §3.4, WP be-track).

Ajay 2026-11-28, verbatim: "Create a new tab for POC and track it please.. Just to check if POC is actually working
out... Track them on the SI tab stocks only.."

🔴 Outside Gajjala's playbook. Mongo reads only on the GET (the stats doc and the cards doc, both fault-aware); this
module writes nothing. Every number is formatted HERE at call time from the stored numbers and the constants. A word
("separates" / "inverted" / "null") is printed only where the scoreboard compared POC and a comparison level on the
SAME name-days; each level's own numbers print as counts. The touch-and-close row is counted, never compared (spec C1).
Cards: ONE chart day at a time (the newest recorded day by default; the existing `span` query picks another).
Not advice.
"""
from __future__ import annotations

import logging
from typing import Optional

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import si_track as SIT
from daytrading.data import ET_AFTERHOURS_CLOSE, ET_PREMARKET_OPEN, ET_RTH_CLOSE, ET_RTH_OPEN

log = logging.getLogger("chart_maps.gajjala.si_poc_tab")

STATS_ID = "si_poc_stats"              # a typed copy of si_poc.STATS_ID (a test pins it)
CARDS_ID = "si_poc_cards"              # a typed copy of si_poc.CARDS_ID (a test pins it)
DASH = SIT.DASH

BLOCK_KEYS = ("title", "ask_text", "summary_text", "asof_text", "score_heads", "score_rows", "looks_text",
              "held_text", "window_text", "split_text", "arm_text", "stop_text", "state_heads", "state_rows", "heads",
              "days", "card_days", "card_day", "cards", "rest_text", "shown_text", "excluded_text", "rule_label",
              "rule_text", "honesty", "empty_text", "fault_text", "faults_text", "n", "n_names", "n_days")
CARD_KEYS = ("symbol", "href", "date", "next", "head_text", "chips", "days", "other_text", "arm_text", "live",
             "live_text", "tile")

# ── served words (every number filled at call time) ───────────────────────────────────────────────────────────────
TITLE = "🎯 POC tracker · the prior session's point of control on the 🩳 names · UNMEASURED"
ASK_TEXT = ("Ajay 2026-11-28: “Create a new tab for POC and track it please.. Just to check if POC is actually working "
            "out... Track them on the SI tab stocks only..”")
FAULT_TEXT = "🎯 The POC tracker could not be read just now — nothing is shown rather than a partial count."
FAULTS_TEXT = "The charts could not be read just now — the counts above are complete."
EMPTY_SUMMARY = "🎯 POC tracker · nothing recorded yet"
EMPTY_TEXT = ("Nothing is recorded yet — tracking starts with {label}'s 🩳 names; the {at} ET nightly records each "
              "name-day's point of control, adds that session's new 🩳 names, and what the next sessions did around it.")
SUMMARY_TEXT = "🎯 {n} name-days · {names} names · {days} days"
WAITING_TAIL = " · {w} days waiting"
ASOF_TEXT = "recorded nightly at {at} ET · through {date}"
SCORE_HEADS = [["what", "Measure"], ["poc", "Prior-day POC"], ["mid", "Middle of the prior range"],
               ["mid_diff", "Same name-days: POC vs middle"], ["mid_word", "Read"],
               ["shuf", "Another name's POC spot"], ["shuf_diff", "Same name-days: POC vs that"],
               ["shuf_word", "Read"]]
WHAT = {"touch": "Touched in the next session",
        "held": "Closed at or above it after a touch from above",
        "arm": "Held from the next open while closes stayed above it — after costs"}
RATE_CELL = "{k} of {n} · {rate}"
ARM_CELL = "median {m} · mean {a} · {n} holds · {s} closed below it · {h} held to day {H}"
TOUCH_DIFF = "{a} vs {b} on {n} · {d}"
ARM_DIFF = "median {a} vs {b} on {n} holds both took · {d}"
CI_TAIL = " · names {nlo} to {nhi} · days {dlo} to {dhi}"
NO_CI_TAIL = " · no interval yet"
MEAN_TAIL = " · mean {d}"
LOOK_TAIL = " · 1 of {L} looks, not corrected"
NOT_COMPARED = "not compared"
WORD_TEXT = {"separates": "separates", "inverted": "inverted", "null": "null"}
LOOKS_TEXT = ("{L} comparisons are read — {m} measures against {p} comparison levels, each on the same name-days for "
              "both — and none is corrected for the others.")
FLOOR_TEXT = (" A read needs at least {k} names and {k} days on each side; the interval is drawn on names and on days "
              "and must clear 0 on both.")
# [Ajay 11-28 cohort] "actually run them on todays added stocks and keep them adding to this.." · "That you dynamically
# add everyday" — the date is si_poc.COHORT_START, the minimum the stored min_clusters, both filled at call time.
COHORT_TEXT = " Tracking started with {label}'s 🩳 names; each nightly record adds that session's 🩳 names."
COHORT_WAIT = (" With at least {k} names and {k} days needed on each side, every read says “{word}” for weeks — "
               "that is expected.")
HELD_TEXT = ("The touch-and-close row is counted, not compared. On the same name-days the lower of two levels always "
             "closes at or above at least as often; on different name-days the names differ. Neither says anything "
             "about the POC.")
WINDOW_TEXT = ("The scoreboard and the chart lines use the {pw} profile ({plo}–{phi} ET); each card also prints the "
               "{ow} POC ({olo}–{ohi} ET). {buckets} price buckets, {pct}% value area — the Tape tab's own engine, fed "
               "prices in cents so a sub-dollar name keeps its tick.")
WINDOW_WORDS = {"rth": "regular-hours", "ext": "extended-hours"}
SPLIT_TEXT = ("At ${line:.2f} and over: touched {gt} · closed at or above after a touch {gh} · hold median {ga}. "
              "Under ${line:.2f}: touched {ut} · closed at or above after a touch {uh} · hold median {ua}. "
              "Counts only, no interval.")
ARM_TEXT = ("The hold: in at the next session's first regular 5-minute open only when it opens above the prior-day "
            "POC; out at the first regular 5-minute close under the latest prior-day POC, else at the close of day "
            "{H}. Cost: {bps:g} bps + ${slip:.2f} a share on each side (the house cost). A measurement, not a "
            "fillable trade.")
STOP_TEXT = ("The 🩳 card carries no stop — it is a list, not a plan — so there is no card-stop hold to compare this "
             "against.")
STATE_HEADS = [["what", "At the next open"], ["n", "Name-days"], ["ret_oc", "Median open to close"]]
STATE_RET = "{x} · before costs, not a trade"
VA_WORDS = {"above": "Opened above the value area", "inside": "Opened inside the value area",
            "below": "Opened below the value area"}
SIDE_WORDS = {"above": "Opened above the POC", "below": "Opened below the POC", "at": "Opened on the POC"}
RESULT_WORDS = {"held": "Touched from above, closed at or above — held",
                "lost": "Touched from above, closed below — lost",
                "reclaimed": "Touched from below, closed back above — reclaimed",
                "stayed_under": "Touched from below, stayed under",
                "untouched_above": "Never touched, opened above",
                "untouched_below": "Never touched, opened below",
                "at_open": "Opened on it"}
EXCLUDED_TEXT = ("Not in the numbers: {pending} pending · {unread} not read yet · {no_read} never read · {no_profile} "
                 "no profile · {split} split · {no_trade} did not trade")
HEADS = [["ticker", "Ticker"], ["close", "Close"], ["poc", "POC"], ["va", "Value area"], ["mid", "Middle"],
         ["next_open", "Next open"], ["touch", "Touched POC"], ["result", "Close vs POC"], ["hold", "Hold"]]
DAY_LABEL = "Listed {label}"
RULE_LABEL = "ⓘ how this is counted"
STATE_WORDS = {"pending": "pending", "unread": "not read yet", "no_read": "never read", "no_trade": "did not trade",
               "split": "split — not compared", "no_profile": "no profile"}
SHOWN_TEXT = "Showing the first {lim} of {n} charts for {label} — every name-day is counted above."
TABLE_CUT_TEXT = ". The table holds the newest {k} of {m} name-days."
REST_HEAD = "No chart: "
LIVE_TEXT = "so far today — counted after tonight's {at} ET record"
HEAD_TEXT = "POC {poc} · value area {val}–{vah} · from {day}"
VA_CHIP = {"above": "opened above the value area", "inside": "opened inside the value area",
           "below": "opened below the value area"}
RESULT_CHIP = {"held": ("closed at or above — held", "good"), "lost": ("closed below — lost", "warn"),
               "reclaimed": ("closed back above — reclaimed", "good"), "stayed_under": ("stayed under", "warn"),
               "at_open": ("opened on it", "muted")}
ARM_REASON = {"below_level": "closed under the POC", "horizon": "held to day {H}",
              "no_trade": "stopped trading — last close on file"}


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _num(x) -> Optional[float]:
    return SIT._f(x)


def _int(x) -> int:
    v = SIT._f(x)
    return int(v) if v is not None else 0


def _px(x) -> str:
    return SIT._px(x)


def _rate(x) -> str:
    return SIT._pct_text(_num(x))


def _sp(x, unit: str = "%") -> str:
    v = _num(x)
    return DASH if v is None else SIT._signed(v, unit)


def _ci(ci) -> Optional[tuple]:
    if not isinstance(ci, (list, tuple)) or len(ci) != 2:
        return None
    lo, hi = _num(ci[0]), _num(ci[1])
    return (lo, hi) if lo is not None and hi is not None else None


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _mmdd(iso) -> str:
    return str(iso)[5:10] if isinstance(iso, str) and len(iso) >= 10 else DASH


def _label(iso) -> str:
    return SIT._day_label(iso) if isinstance(iso, str) else DASH


def _hhmm(t) -> str:
    return SIT._hhmm(t)


def _M():
    from chart_maps.gajjala import si_poc_math as M
    return M


def _P():
    from chart_maps.gajjala import si_poc as P
    return P


def _GT():
    from chart_maps.gajjala import tab as GT
    return GT


# ── the fold's words ──────────────────────────────────────────────────────────────────────────────────────────────
def window_text() -> str:
    from orderflow import tape as TP
    P = _P()
    pw = P.PRIMARY_WINDOW
    ow = next(w for w in P.WINDOWS if w != pw)
    span = {"rth": (_hhmm(ET_RTH_OPEN), _hhmm(ET_RTH_CLOSE)),
            "ext": (_hhmm(ET_PREMARKET_OPEN), _hhmm(ET_AFTERHOURS_CLOSE))}
    return WINDOW_TEXT.format(pw=WINDOW_WORDS.get(pw, pw), plo=span[pw][0], phi=span[pw][1],
                              ow=WINDOW_WORDS.get(ow, ow), olo=span[ow][0], ohi=span[ow][1],
                              buckets=TP.PROFILE_BUCKETS, pct=int(round(TP.VALUE_AREA_PCT * 100)))


def arm_text() -> str:
    return ARM_TEXT.format(H=_P().HORIZON, bps=round(GC.DIVERGENCE_COST_BPS * 10000, 6), slip=GC.DIVERGENCE_SLIP_USD)


def rule_text() -> str:
    """Every number read from a constant at CALL time."""
    P = _P()
    return ("A name-day is one 🩳 name on one day the 🩳 sub listed it (every 🏁 row from %s on, names first listed that day "
            "included — the point of control is fixed at that day's close, so nothing looks ahead). Its levels come "
            "from that day's volume profile; the next session is read on its regular 5-minute bars. Touched = a "
            "5-minute bar traded at the level; a gap through it with no bar at it is not a touch. A close exactly on "
            "the POC counts as at or above. Comparison levels: (a) the middle of the prior day's regular range; "
            "(b) the next 🩳 name A–Z that day lends its POC's position relative to its close. A listing day is "
            "counted once none of its name-days still waits for a read; a name-day not read within %d market days "
            "is closed as never read and left out. The next %d sessions are followed. Recorded at %s ET."
            % (_label(P.COHORT_START), SIT.LOOKBACK_SESSIONS, P.HORIZON, GC.LEDGER_GRADE_AT_ET))


def honesty() -> str:
    return ("A record of what happened, not a test of a rule. One market regime; the same name repeats across days. "
            "A touch is read on 5-minute bars. The comparison levels are (a) the middle of the prior range and (b) "
            "another 🩳 name's POC position that day. About half the names trade under $1, where the cost of a "
            "side is large. A name that stops trading is kept and a hold that cannot exit is closed at its last "
            "close on file — the real loss can be larger. A hold that runs into a split or a day that could not be "
            "read is DROPPED, not counted as a loss — reverse splits tend to come with collapses, so the hold "
            "numbers can read better than the truth. Holding overnight is not Gajjala's rule. UNMEASURED. "
            "Not advice.")


def looks_text(sb: dict) -> str:
    M = _M()
    L = sb.get("looks") if isinstance(sb.get("looks"), int) and not isinstance(sb.get("looks"), bool) else M.LOOKS
    out = LOOKS_TEXT.format(L=L, m=len(M.READ_METRICS), p=len(M.PLACEBOS))
    k = sb.get("min_clusters")
    floor = isinstance(k, int) and not isinstance(k, bool)
    if floor:
        out += FLOOR_TEXT.format(k=k)
    out += COHORT_TEXT.format(label=_label(_P().COHORT_START))
    if floor:
        out += COHORT_WAIT.format(k=k, word=SIT.WORDS["too_few"])
    return out


# ── the scoreboard ────────────────────────────────────────────────────────────────────────────────────────────────
def _own_cell(m: str, x: dict, H: int) -> str:
    x = _dict(x)
    if m == "arm":
        return ARM_CELL.format(m=_sp(x.get("median")), a=_sp(x.get("mean")), n=_int(x.get("n")),
                               s=_int(x.get("stopped")), h=_int(x.get("horizon")), H=H)
    return RATE_CELL.format(k=_int(x.get("k")), n=_int(x.get("n")), rate=_rate(x.get("rate")))


def _ci_tail(r: dict) -> str:
    cn, cd = _ci(r.get("ci_names")), _ci(r.get("ci_days"))
    if cn is None or cd is None:
        return NO_CI_TAIL
    return CI_TAIL.format(nlo=SIT._num_text(cn[0]), nhi=SIT._num_text(cn[1]), dlo=SIT._num_text(cd[0]),
                          dhi=SIT._num_text(cd[1]))


def _diff_cell(m: str, r) -> str:
    r = _dict(r)
    if not r:
        return DASH
    if m == "arm":
        head = ARM_DIFF.format(a=_sp(r.get("poc")), b=_sp(r.get("other")), n=_int(r.get("n")),
                               d=_sp(r.get("diff"), " %"))
        tail = _ci_tail(r)
        md = r.get("mean_diff")
        md = md.get("diff") if isinstance(md, dict) else md
        if _num(md) is not None:
            tail += MEAN_TAIL.format(d=_sp(md, " %"))
        return head + tail
    head = TOUCH_DIFF.format(a=_rate(r.get("poc")), b=_rate(r.get("other")), n=_int(r.get("n")),
                             d=_sp(r.get("diff"), " pts"))
    return head + _ci_tail(r)


def _word(verdict, L) -> tuple:
    """(served word, verdict key for CSS)."""
    key = _M().VERDICT_WORD.get(verdict) if isinstance(verdict, str) else None
    key = key or "too_small"
    if key in ("separates", "inverted"):
        return WORD_TEXT[key] + LOOK_TAIL.format(L=L), key
    if key == "null":
        return WORD_TEXT["null"], key
    return SIT.WORDS["too_few"], "too_small"


def score_rows(sb: dict) -> list:
    M, P = _M(), _P()
    own, reads = _dict(sb.get("own")), _dict(sb.get("reads"))
    L = sb.get("looks") if isinstance(sb.get("looks"), int) and not isinstance(sb.get("looks"), bool) else M.LOOKS
    rows = []
    for m in M.METRICS:
        cells = {"what": WHAT.get(m, m)}
        om = _dict(own.get(m))
        for lv in M.LEVELS:
            cells[lv] = _own_cell(m, om.get(lv), P.HORIZON)
        verdicts = {}
        for p in M.PLACEBOS:
            if m in M.READ_METRICS:
                r = _dict(_dict(reads.get(m)).get(p))
                cells[p + "_diff"] = _diff_cell(m, r)
                cells[p + "_word"], verdicts[p] = _word(r.get("verdict"), L)
            else:
                cells[p + "_diff"] = DASH
                cells[p + "_word"] = NOT_COMPARED
                verdicts[p] = None
        rows.append({"key": m, "cells": cells, "verdicts": verdicts})
    return rows


def _price_part(x: dict, m: str) -> dict:
    """The price split's numbers of one metric (the POC's own): {"k", "n", "rate"} or the hold {"median", …}."""
    x = _dict(_dict(x).get(m))
    if "poc" in x and isinstance(x.get("poc"), dict):
        return x["poc"]
    return x


def split_text(sb: dict) -> str:
    pr = _dict(sb.get("price"))
    ge, un = _dict(pr.get("ge")), _dict(pr.get("under"))

    def rate(side, m):
        y = _price_part(side, m)
        return RATE_CELL.format(k=_int(y.get("k")), n=_int(y.get("n")), rate=_rate(y.get("rate")))

    def med(side):
        y = _price_part(side, "arm")
        return _sp(y.get("median"))
    return SPLIT_TEXT.format(line=_P().PRICE_SPLIT, gt=rate(ge, "touch"), gh=rate(ge, "held"), ga=med(ge),
                             ut=rate(un, "touch"), uh=rate(un, "held"), ua=med(un))


def state_rows(sb: dict) -> list:
    M = _M()
    stt = _dict(sb.get("states"))
    out = []
    for grp, keys, words in (("va", M.VA_STATES, VA_WORDS), ("side", M.SIDES, SIDE_WORDS)):
        g = _dict(stt.get(grp))
        for k in keys:
            x = _dict(g.get(k))
            r = _num(x.get("ret_oc"))
            out.append({"key": "%s:%s" % (grp, k), "cells": {"what": words.get(k, k), "n": str(_int(x.get("n"))),
                                                               "ret_oc": STATE_RET.format(x=SIT._signed(r, "%"))
                                                               if r is not None else DASH}})
    g = _dict(stt.get("result"))
    for k in M.RESULTS:
        x = _dict(g.get(k))
        out.append({"key": "result:%s" % k, "cells": {"what": RESULT_WORDS.get(k, k), "n": str(_int(x.get("n"))),
                                                        "ret_oc": DASH}})
    return out


def excluded_text(sb: dict) -> str:
    ex = _dict(sb.get("excluded"))
    return EXCLUDED_TEXT.format(**{k: _int(ex.get(k)) for k in ("pending", "unread", "no_read", "no_profile",
                                                                 "split", "no_trade")})


# ── the unit table ────────────────────────────────────────────────────────────────────────────────────────────────
def _touch_text(t) -> str:
    t = _dict(t)
    if t.get("touched") is True:
        return "%s" % t["touch_at"] if isinstance(t.get("touch_at"), str) else "touched"
    if t.get("touched") is False:
        return "no"
    return DASH


def _result_text(t) -> str:
    r = _dict(t).get("result")
    return RESULT_WORDS.get(r, DASH) if isinstance(r, str) else DASH


def _arm_short(a, H) -> str:
    a = _dict(a)
    st = a.get("state")
    if st == "trade":
        return _sp(a.get("net_pct"))
    if st == "no_entry":
        return "no hold"
    return STATE_WORDS.get(st, DASH) if isinstance(st, str) else DASH


def _unit_cells(u: dict, H: int) -> dict:
    lv = _dict(u.get("levels"))
    d1 = _dict(u.get("d1"))
    st = u.get("state")
    ok = st == "ok"
    word = STATE_WORDS.get(st, DASH) if isinstance(st, str) else DASH
    va = DASH
    if _num(lv.get("val")) is not None and _num(lv.get("vah")) is not None:
        va = "%s–%s" % (_px(lv.get("val")), _px(lv.get("vah")))
    return {"ticker": u.get("symbol") if isinstance(u.get("symbol"), str) else DASH,
            "close": _px(u.get("price")), "poc": _px(lv.get("poc")), "va": va, "mid": _px(lv.get("mid")),
            "next_open": _px(d1.get("open")) if ok else word,
            "touch": _touch_text(d1.get("poc")) if ok else word,
            "result": _result_text(d1.get("poc")) if ok else word,
            "hold": _arm_short(_dict(u.get("arm")).get("poc"), H)}


def _href(sym: str) -> Optional[str]:
    try:
        return _GT().chart_href(sym, "5m")
    except Exception:                                           # noqa: BLE001
        return None


def table_days(units: list, H: int) -> list:
    by: dict = {}
    for u in units:
        if not isinstance(u, dict) or u.get("state") == "no_profile" or not isinstance(u.get("date"), str):
            continue
        by.setdefault(u["date"], []).append(u)
    out = []
    for iso in sorted(by, reverse=True):
        rows = [{"symbol": u.get("symbol"), "href": _href(u.get("symbol") or ""), "cells": _unit_cells(u, H)}
                for u in sorted(by[iso], key=lambda x: str(x.get("symbol") or ""))]
        out.append({"date": iso, "label": DAY_LABEL.format(label=_label(iso)), "rows": rows})
    return out


# ── the cards ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _chips(va, touch) -> list:
    out = []
    if isinstance(va, str) and va in VA_CHIP:
        out.append({"key": "va", "text": VA_CHIP[va], "tone": "muted"})
    t = _dict(touch)
    if t.get("touched") is True and isinstance(t.get("touch_at"), str):
        out.append({"key": "touch", "text": "touched POC %s" % t["touch_at"], "tone": "muted"})
    elif t.get("touched") is False:
        out.append({"key": "touch", "text": "did not touch POC", "tone": "muted"})
    r = t.get("result")
    if isinstance(r, str) and r in RESULT_CHIP:
        out.append({"key": "result", "text": RESULT_CHIP[r][0], "tone": RESULT_CHIP[r][1]})
    return out


def _day_lines(u: dict) -> list:
    out = []
    for dd in u.get("days") or []:
        if not isinstance(dd, dict):
            continue
        k = dd.get("k")
        label = "D+%s %s" % (k if isinstance(k, int) else DASH, _mmdd(dd.get("date")))
        st = dd.get("state")
        if st == "ok":
            t = _dict(dd.get("poc"))
            tw = ("touched POC %s" % t["touch_at"]) if t.get("touched") is True and isinstance(t.get("touch_at"), str) \
                else ("did not touch POC" if t.get("touched") is False else "no POC in force")
            text = "opened %s · closed %s · %s" % (_px(dd.get("open")), _px(dd.get("close")), tw)
        else:
            text = STATE_WORDS.get(st, DASH) if isinstance(st, str) else DASH
        out.append({"label": label, "text": text})
    return out


def _other_text(u: dict) -> str:
    lv, d1 = _dict(u.get("levels")), _dict(u.get("d1"))
    op = _num(lv.get("other_poc"))
    ow = WINDOW_WORDS.get(next((w for w in _P().WINDOWS if w != _P().PRIMARY_WINDOW), ""), "other")
    if op is None:
        return "The %s POC was not read." % ow
    t = _dict(d1.get("other"))
    if t.get("touched") is True and isinstance(t.get("touch_at"), str):
        tw = "touched %s" % t["touch_at"]
    elif t.get("touched") is False:
        tw = "not touched"
    else:
        tw = "not read"
    return "The %s POC %s · next session: %s" % (ow, _px(op), tw)


def _exit_k(a: dict, u: dict):
    x = a.get("exit_day")
    if isinstance(x, int) and not isinstance(x, bool):
        return x
    if isinstance(x, str):
        for dd in u.get("days") or []:
            if isinstance(dd, dict) and dd.get("date") == x and isinstance(dd.get("k"), int):
                return dd["k"]
    return None


def _arm_text(u: dict, H: int) -> str:
    a = _dict(_dict(u.get("arm")).get("poc"))
    st = a.get("state")
    if st == "trade":
        k = _exit_k(a, u)
        reason = ARM_REASON.get(a.get("reason"), DASH).format(H=H) if isinstance(a.get("reason"), str) else DASH
        return "Hold from the D+1 open %s: out D+%s at %s · %s after costs (%s)" % (
            _px(a.get("entry")), k if k is not None else DASH, _px(a.get("exit")), _sp(a.get("net_pct")), reason)
    if st == "no_entry":
        return "No hold — the open was at or under the POC"
    return STATE_WORDS.get(st, DASH) if isinstance(st, str) else DASH


def _lines(lv: dict, d_iso: str) -> list:
    mm = _mmdd(d_iso)
    out = []
    for key, name, tone in (("poc", "POC", "poc"), ("vah", "VAH", "va"), ("val", "VAL", "va")):
        v = _num(lv.get(key))
        if v is not None:
            out.append({"price": v, "label": "%s %s %s" % (name, mm, _px(v)), "tone": tone})
    return out


def _tile(sym: str, bars: list, lv: dict, d_iso: str, v) -> dict:
    GT = _GT()
    href = _href(sym)
    try:
        axis = GT.card_axis({"tf": "5m", "bars": bars}, v, sym=sym)
    except Exception:                                           # noqa: BLE001 — display only
        axis = None
    return {"symbol": sym, "name": None, "href": href, "tf": "5m", "bars": bars, "bands": [],
            "lines": _lines(lv, d_iso), "markers": [], "stats": [], "why": "", "badges": [], "curves": [],
            "axis": axis}


def _card(u: dict, bars: list, v, H: int, *, live: bool = False, chips=None) -> dict:
    sym = u.get("symbol")
    lv = _dict(u.get("levels"))
    d1 = _dict(u.get("d1"))
    d_iso = u.get("date")
    c = dict.fromkeys(CARD_KEYS)
    c.update(symbol=sym, href=_href(sym), date=d_iso, next=u.get("next"),
             head_text=HEAD_TEXT.format(poc=_px(lv.get("poc")), val=_px(lv.get("val")), vah=_px(lv.get("vah")),
                                        day=_label(d_iso)),
             chips=chips if chips is not None else _chips(d1.get("va"), d1.get("poc")),
             days=_day_lines(u), other_text=_other_text(u),
             arm_text=_arm_text(u, H) if not live else STATE_WORDS["pending"],
             live=bool(live), live_text=LIVE_TEXT.format(at=GC.LEDGER_GRADE_AT_ET) if live else None,
             tile=_tile(sym, bars, lv, d_iso, v))
    return c


def _live_chips(u: dict, bars: list, session_iso: str) -> list:
    M, P = _M(), _P()
    lv = _dict(u.get("levels"))
    p = P.path_of(bars, session_iso)
    va = M.va_state(p.get("open"), lv.get("vah"), lv.get("val")) if p.get("open") is not None else None
    t = M.touch_of(p.get("path") or [], lv.get("poc"), p.get("open"), p.get("close"),
                   open_hhmm=_hhmm(ET_RTH_OPEN))
    return _chips(va, t)


def _has_levels(u: dict) -> bool:
    return _num(_dict(u.get("levels")).get("poc")) is not None


def _chartable(u: dict) -> bool:
    """A split name-day is never a card: its levels are in the pre-split unit, its bars are not — it joins the rest
    line as "split — not compared" (2026-11-28 refix)."""
    return u.get("state") != "split" and _has_levels(u)


def _rest(reasons: dict, live_missing: int = 0) -> Optional[str]:
    parts = []
    for key, word in (("no_trade", "did not trade"), ("split", "split — not compared"),
                      ("no_chart", "chart not kept"), ("live_fail", "chart not read")):
        syms = reasons.get(key) or []
        if syms:
            parts.append("%s %s" % (", ".join(syms), word))
    for key, word in (("unread", "not read yet"), ("no_read", "never read"), ("pending", "pending")):
        n = len(reasons.get(key) or [])
        if n:
            parts.append("%d %s" % (n, word))
    if live_missing:
        parts.append("%d not on today's board yet" % live_missing)
    return (REST_HEAD + " · ".join(parts)) if parts else None


def _reason_of(u: dict) -> str:
    st = u.get("state")
    if st in ("no_trade", "split", "unread", "no_read", "pending"):
        return st
    return "no_chart"


def cards_part(units: list, cards_doc: dict, *, session, lim: int, span, is_today: bool, reads_by, v, H: int) -> dict:
    """{"card_days", "card_day", "cards", "rest_text", "shown_text"} — ONE chart day [C2]."""
    s_iso = SIT._iso(session) if session is not None else None
    stored: dict = {}
    for dd in _dict(cards_doc).get("days") or []:
        if not isinstance(dd, dict) or SIT._d(dd.get("date")) is None:
            continue
        stored[SIT._iso(dd["date"])] = {c["symbol"]: c.get("bars") for c in dd.get("cards") or []
                                        if isinstance(c, dict) and isinstance(c.get("symbol"), str)
                                        and isinstance(c.get("bars"), list) and c.get("bars")}
    # [Ajay 11-28 cohort] a chart day is the session after a listing day, so a cohort chart day is after COHORT_START —
    # a stored day on or before it (a card from before the cohort) is never offered.
    recorded = sorted((x for x in stored if x > _P().COHORT_START), reverse=True)[:_P().CARD_DAYS]
    by_next: dict = {}
    for u in units:
        if isinstance(u, dict) and isinstance(u.get("next"), str) and u.get("state") != "no_profile":
            by_next.setdefault(u["next"], []).append(u)
    rb = reads_by if isinstance(reads_by, dict) else {}
    live_units = [u for u in by_next.get(s_iso, []) if u.get("state") == "pending"] if s_iso else []
    # Tonight's cards can land before the stats write: a day already recorded is never offered live too —
    # one button per day, and the recorded bars draw.
    live_ok = bool(is_today) and bool(live_units) and bool(rb) and s_iso not in recorded

    def charted(iso):
        bars = stored.get(iso) or {}
        return [u for u in by_next.get(iso, []) if bars.get(u.get("symbol")) and _chartable(u)]
    days = []
    if live_ok:
        n_live = sum(1 for u in live_units if isinstance(rb.get(str(u.get("symbol") or "").upper()), dict))
        days.append({"key": s_iso, "label": _label(s_iso), "n": n_live, "live": True, "on": False})
    for iso in recorded:
        days.append({"key": iso, "label": _label(iso), "n": len(charted(iso)), "live": False, "on": False})
    keys = [d["key"] for d in days]
    if isinstance(span, str) and span in keys:
        pick = span
    elif recorded:
        pick = recorded[0]
    elif live_ok:
        pick = s_iso
    else:
        pick = None
    for d in days:
        d["on"] = d["key"] == pick
    out = {"card_days": days, "card_day": pick, "cards": [], "rest_text": None, "shown_text": None}
    if pick is None:
        return out
    day_units = sorted(by_next.get(pick, []), key=lambda u: str(u.get("symbol") or ""))
    reasons: dict = {}
    cards = []
    if live_ok and pick == s_iso:
        missing = 0
        for u in day_units:
            sym = str(u.get("symbol") or "").upper()
            read = rb.get(sym)
            if not isinstance(read, dict) or not _has_levels(u):
                missing += 1
                continue
            try:
                bars = _GT()._tile_frame(read, "5m", v).get("bars") or []
                if not bars:
                    missing += 1
                    continue
                cards.append(_card(u, bars, v, H, live=True, chips=_live_chips(u, bars, pick)))
            except Exception as exc:                            # noqa: BLE001 — that name joins the rest line
                log.warning("si poc tab: live card %s failed: %s", sym, type(exc).__name__)
                reasons.setdefault("live_fail", []).append(sym)
        n_charted = len(cards)
        out["rest_text"] = _rest(reasons, missing)
    else:
        bars_by = stored.get(pick) or {}
        for u in day_units:
            sym = u.get("symbol")
            if bars_by.get(sym) and _chartable(u):
                try:
                    cards.append(_card(u, bars_by[sym], v, H))
                except Exception as exc:                        # noqa: BLE001
                    log.warning("si poc tab: card %s failed: %s", sym, type(exc).__name__)
                    reasons.setdefault("live_fail", []).append(sym)
            else:
                reasons.setdefault(_reason_of(u), []).append(sym)
        n_charted = len(cards)
        out["rest_text"] = _rest(reasons)
    label = _label(pick)
    if n_charted > lim:
        out["shown_text"] = SHOWN_TEXT.format(lim=lim, n=n_charted, label=label)
    out["cards"] = cards[:lim]
    return out


def table_cut_text(days: list, n_rows) -> Optional[str]:
    """The stats doc stores the newest `SIT.ROWS_MAX` units; `n_rows` is how many the table would hold uncut. A cut
    table says so ("newest k of m") rather than passing for every name-day; uncut, or no `n_rows` on file → None."""
    m = _num(n_rows)
    k = sum(len(d.get("rows") or []) for d in days or [] if isinstance(d, dict))
    if m is None or int(m) <= k:
        return None
    return TABLE_CUT_TEXT.format(k=k, m=int(m))


# ── the block ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _static(out: dict) -> dict:
    out.update(title=TITLE, ask_text=ASK_TEXT, held_text=HELD_TEXT, window_text=window_text(), arm_text=arm_text(),
               stop_text=STOP_TEXT, state_heads=[list(h) for h in STATE_HEADS], heads=[list(h) for h in HEADS],
               score_heads=[list(h) for h in SCORE_HEADS], rule_label=RULE_LABEL, rule_text=rule_text(),
               honesty=honesty())
    return out


def empty_block() -> dict:
    out = _static(dict.fromkeys(BLOCK_KEYS))
    out.update(summary_text=EMPTY_SUMMARY, empty_text=EMPTY_TEXT.format(label=_label(_P().COHORT_START), at=GC.LEDGER_GRADE_AT_ET), score_rows=[],
               state_rows=[], days=[], card_days=[], card_day=None, cards=[], n=0, n_names=0, n_days=0)
    return out


def block(st, session, now, *, lim, span, is_today, in_window, reads_by, v=None) -> dict:
    """The 🎯 board's `poc` key. RAISES si_track.ReadFault on a stats read fault (the tab serves FAULT_TEXT); nothing on
    file → the empty block; a cards read fault → no cards + `faults_text`."""
    if st is None:
        from chart_maps.gajjala import store as ST
        st = ST.default()
    doc = SIT.state_read(st, STATS_ID)
    if doc is None:
        raise SIT.ReadFault(STATS_ID)
    sb = doc.get("scoreboard")
    if not isinstance(sb, dict) or not sb:
        return empty_block()
    H = _P().HORIZON
    try:
        lim_i = max(1, int(lim))
    except (TypeError, ValueError):
        lim_i = GC.TILE_LIMIT_DEFAULT
    units = [u for u in doc.get("units") or [] if isinstance(u, dict) and _P().in_cohort(u.get("date"))]
    out = _static(dict.fromkeys(BLOCK_KEYS))
    summary = SUMMARY_TEXT.format(n=_int(sb.get("n")), names=_int(sb.get("names")), days=_int(sb.get("days")))
    if _int(sb.get("days_waiting")) > 0:
        summary += WAITING_TAIL.format(w=_int(sb.get("days_waiting")))
    through = doc.get("through") if isinstance(doc.get("through"), str) else DASH
    out.update(summary_text=summary, asof_text=ASOF_TEXT.format(at=GC.LEDGER_GRADE_AT_ET, date=through),
               score_rows=score_rows(sb), looks_text=looks_text(sb), split_text=split_text(sb),
               state_rows=state_rows(sb), excluded_text=excluded_text(sb), days=table_days(units, H),
               n=_int(sb.get("n")), n_names=_int(sb.get("names")), n_days=_int(sb.get("days")))
    cut = table_cut_text(out["days"], doc.get("n_rows"))
    if cut:
        out["excluded_text"] += cut
    cd = SIT.state_read(st, CARDS_ID)
    if cd is None:
        out.update(card_days=[], card_day=None, cards=[], faults_text=FAULTS_TEXT)
    else:
        out.update(cards_part(units, cd, session=session, lim=lim_i, span=span, is_today=is_today,
                              reads_by=reads_by, v=v, H=H))
    return out


__all__ = ["STATS_ID", "CARDS_ID", "BLOCK_KEYS", "CARD_KEYS", "FAULT_TEXT", "block", "empty_block", "cards_part",
           "score_rows", "state_rows", "split_text", "looks_text", "table_cut_text", "rule_text", "honesty",
           "window_text", "arm_text"]
