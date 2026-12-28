"""🔬 The read-only words of the short research (spec §3.9). OFF: only chart_maps/api.py asks, behind `flags.DISPLAY_ON`
and the owner gate. A Report goes in, sentences come out: no R, mean or difference is worked out here except the mean of
the assumed-spread rows. Nothing is written or fetched.

Two parts are served and never pooled: the illustration (before HOLDOUT_FROM) and the forward part. The rule failures,
the spread rows, the replay check and the left-out counts are read over ONE part, named in `counts_text`: the forward one
once it holds a filled short, else the illustration. UNMEASURED."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from fractions import Fraction
from typing import Optional

from chart_maps.gajjala import tab as GT
from chart_maps.gajjala.ledger import ET, _D, _as_date, _num
from chart_maps.luk import bars as LB
from chart_maps.luk import charts as LCH
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from chart_maps.luk import short_ledger as SL
from chart_maps.luk.variant import LUK

from . import compare as CP
from . import context as CX
from . import costs as CO
from . import exits as EX
from . import flags as SF
from . import inputs as IN
from . import params as SP
from . import pipeline as PL
from .record import plain

PATH = LUK.api_base + "/short-research"
TITLE = "🔬 Short research"
FAULT_TEXT = "The short research could not be read this time. Close and open it again."
SAMPLE_TEXT = "Illustration: {n}, {d}, {w}. Not proof."
EXIT_HOLDOUT_TEXT = "Exit: forward from {md}, {n} so far"
CONTEXT_OFF_TEXT = "Context: not counting yet, the recorder is off"
CONTEXT_WAIT_TEXT = "Context: not counting yet, nothing recorded at a trigger"
CONTEXT_FROM_TEXT = "Context: forward from {md}, {n} so far"
BLOCK_TITLES = {"ledger": "As the ledger graded it", "replay": "Same bars, replayed"}
_LIQUID = f"${SP.LIQUID_MIN_USD / 1e6:,.0f}M a day"
_VARIANT = {k: label for k, label, *_rest in SP.EXIT_VARIANTS}
LINES = {"ledger": (("today", "Current rule"), ("liquid_only", _LIQUID + " only"), ("context", "Fits the context"),
                    ("any_volume", "Fits, any volume"), ("rejected", "Rejected"), ("unknown", "Not known")),
         "replay": ((SP.EXIT_BASE, _VARIANT[SP.EXIT_BASE]), ("exit", "Exit only"), ("both", "Both"))}
DIFFS = (("diff_exit", "Exit only less the current rule, replayed"), ("diff_context", "Fits the context less rejected"),
         ("diff_beyond_liquid", f"Fits the context less rejected over {_LIQUID}"),
         ("diff_both", "Both less the current rule, replayed"))
OVER_TEXT = "{m}R over {n}"
ARMS_TEXT = "{m}R, {a} against {b}"                           # two sets of shorts, each with its own count
MARK_TAIL = ", with open"                                      # the word over that column of the table
MARK_NOTE = "open shorts at the last close"
DIFF_NONE = "nothing to compare yet"
NONE_ACTED = "no early cover filled yet"
ACTED_TEXT = "an early cover filled on {k} of {n}"
CLOSED_TEXT = "closed only: {over}, {k} still open left out"
CLOSED_NONE = "none yet"
BLIND_TAIL = ", {b} not seen to the end left out"
UNSEEN_TEXT = "{u} can't be seen"
STOP_TEXT = "{k} of {n}"
LIST_CAP_TEXT = "The list below shows the newest {k} of {n} shorts; the counts cover all of them"
RANGE_TEXT = "{ci:g}% range {lo}R to {hi}R"
RANGE_THIN = "no range, one side is empty on too many redraws"
COST_NOTE = "after assumed costs, spread not included"
BORROW_NOTE = ", borrow not known"
PLACEBO_NOTE = "random picks of as many shorts: middle {m}R, {p:g}% of them under these"
VERDICTS = {"screen": "Screen only, not an entry", CP.QUALIFIED: "Fits the context", CP.REJECTED: "Rejected: {label}",
            CP.UNKNOWN: "Not known: {label}"}
NOT_JUDGED = "Not known"
BASIS = {CP.RECORDED: "recorded at the trigger", CP.REBUILT: "rebuilt later"}
RECORDED_LATE, OLD_RULES = "recorded late", "recorded under older numbers"
STILL_OPEN, CANT_BE_SEEN = "still open", "can't be seen: {why}"
FLAG_TEXT = {EX.F_ENTRY_ORDER: "same bar: counted as the stop", EX.F_TIE: "same bar: counted as the stop",
             EX.F_NO_LOW: "no prior low far enough under it"}
COUNT_WORDS = (("n_ungraded", "not graded yet"), ("n_no_target", "no prior low far enough"),
               ("n_rebuilt", "context rebuilt later"), ("n_late", "context recorded late"),
               ("n_old_rules", "context under older numbers"), ("n_unrecorded", "no context"))
PART_WORDS = {CP.PARTS[0]: "illustration", CP.PARTS[1]: "forward"}
LEG_WORDS = {EX.STOP: "at the stop", EX.STOP_GAP: "opened over the stop", EX.TARGET: "at the prior low",
             EX.GAP_COVER: "gap down, first bar's close", EX.EMA9_CLOSE: f"close over the {LC.LUK_PULLBACK_DAILY_EMA} EMA",
             EX.TIME_LIMIT: "time limit"}
LEG_MARKS = {EX.STOP: "stop", EX.STOP_GAP: "stop", EX.TARGET: "low", EX.GAP_COVER: "gap",
             EX.EMA9_CLOSE: f"{LC.LUK_PULLBACK_DAILY_EMA} EMA", EX.TIME_LIMIT: "time"}
AVWAP_TARGET, AVWAP_MARK = "at the AVWAP", "AVWAP"             # the cover level can be the AVWAP: never called a prior low
PARABOLIC_MARK = f"{LC.LUK_SHORT_PULLBACK_EMAS[1]} EMA"
PARABOLIC_TARGET = f"at the daily {PARABOLIC_MARK}"
FRACTIONS = {Fraction(1, 3): "⅓", Fraction(2, 3): "⅔", Fraction(1): "all"}
ENDS = (EX.GAP_COVER, EX.EMA9_CLOSE, EX.TIME_LIMIT)          # legs timed at a bar's END; the others at its start
LINE_TONES = {"short": "buy", "stop": "stop", "cover": "target", "vwap": "neutral"}
DAILY_ONLY_NOTE = "No intraday bars on file: {days}"
TAIL = " · UNMEASURED"

_LOCK = threading.Lock()
_MEMO: dict = {}


# ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _n(x, dp: int = 2) -> Optional[str]:
    """+1.25 / −1.25 (a true minus sign); None when it is not a number."""
    v = _num(x)
    if v is None:
        return None
    v = round(v, dp)
    return f"{'−' if v < 0 else '+'}{abs(v):.{dp}f}"


def _r(x) -> Optional[str]:
    t = _n(x)
    return None if t is None else t + "R"


def _over(mean, n) -> Optional[str]:
    t = _n(mean)
    return None if t is None else OVER_TEXT.format(m=t, n=n)


def _join(*parts) -> Optional[str]:
    return " · ".join(p for p in parts if p) or None


def _many(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _md(d) -> str:
    return LL._md(d)


def _tone(r) -> Optional[str]:
    v = _num(r)
    return None if v is None else "win" if v > 0 else "loss" if v < 0 else "flat"


def _db():
    from portfolio.store import _get_db
    return _get_db()


def _ro() -> IN.ReadOnlyDb:
    db = _db()
    if db is None:
        raise RuntimeError("no store")
    return IN.ReadOnlyDb(db)


# ── the tables ───────────────────────────────────────────────────────────────────────────────────────────────────
def _cell_row(key: str, label: str, c: dict) -> dict:
    left = ", ".join(f"{k} {w}" for k, w in ((c["n_open"], "open"), (c.get("n_unseen"), "can't be seen")) if k)
    return {"key": key, "label": label, "n_text": f"{c['n']}" + (f" ({left})" if left else ""), "mean_text": _over(c["mean"], c["n_closed"]),
            "marked_text": _over(c["marked_mean"], c["n_marked"]), "cost_text": _over(c["after_mean"], c["n_closed"]),
            "stop_text": STOP_TEXT.format(k=c["n_stopped"], n=c["n_closed"]) if c["n_closed"] else None}


def _diff_over(mean, n: int, arms: Optional[list]) -> Optional[str]:
    t = _n(mean)
    return None if t is None else ARMS_TEXT.format(m=t, a=arms[0], b=arms[1]) if arms else OVER_TEXT.format(m=t, n=n)


def _diff_row(key: str, label: str, d: dict) -> dict:
    """On the line: too few days first, one number, its closed-only partner with what that leaves out, and that no early
    cover filled when none did (a zero over pairs in which nothing happened says nothing about the exit). A difference is
    never served without the closed-only words. `more_text` = the rest, for the fold."""
    after, acted = _r(d["after_mean"]), d["n_acted"]
    few = d["n_dates"] < SP.CMP_MIN_DATES
    rng = None
    if d["lo"] is not None and d["hi"] is not None:
        rng = RANGE_TEXT.format(ci=SP.CMP_CI_PCT, lo=_n(d["lo"]), hi=_n(d["hi"]))
    elif not few:
        rng = RANGE_THIN
    text = _diff_over(d["mean"], d["n"], d["arms"])
    more = None
    if text is not None:
        text = _join(text + MARK_TAIL, NONE_ACTED if acted == 0 else None)
        more = [MARK_NOTE, ACTED_TEXT.format(k=acted, n=d["n"]) if acted else None, after and f"{after} {COST_NOTE}"]
    words = CLOSED_TEXT.format(over=_diff_over(d["closed_mean"], d["closed_n"], d["closed_arms"]) or CLOSED_NONE,
                               k=d["n_base_open"])
    return {"key": key, "label": label, "text": text or DIFF_NONE, "range_text": rng,
            "few_text": CP.TOO_FEW_TEXT.format(n=d["n_dates"], need=SP.CMP_MIN_DATES) if few else None,
            "closed_text": words + (BLIND_TAIL.format(b=d["n_blind"]) if d["n_blind"] else ""),
            "more_text": _join(*(more or []), UNSEEN_TEXT.format(u=d["n_unseen"]) if d["n_unseen"] else None)}


def _table(c: dict, borrow: bool) -> dict:
    pl = c["placebo"] if c["diff_context"]["n_dates"] >= SP.CMP_MIN_DATES else None
    note = _join(c["note"], COST_NOTE + (BORROW_NOTE + " when held overnight" if borrow else ""),
                 pl and PLACEBO_NOTE.format(m=_n(pl["median"]), p=pl["pctile"]))
    return {"blocks": [{"title": BLOCK_TITLES[b], "rows": [_cell_row(k, lab, c[b][k]) for k, lab in LINES[b]]}
                       for b in ("ledger", "replay")],
            "diffs": [_diff_row(k, lab, c[k]) for k, lab in DIFFS], "note": note}


def _variants() -> list:
    """The exits he can pick; the replay of today's exit is their partner, not one of them."""
    return [{"key": k, "label": lab, "primary": k == SP.EXIT_PRIMARY} for k, lab, *_rest in SP.EXIT_VARIANTS
            if k != SP.EXIT_BASE]


def _by_rule(rules: list) -> list:
    return [{"label": x["label"], "failed_text": f"failed {x['failed']} of {x['n']}",
             "unknown_text": f"not known {x['unknown']}",
             "only_text": f"only this one {x['only_failed']}" + (", the entry rule already asks it" if x["implied"] else "")}
            for x in rules]


def _grid(rows: list, key: str) -> list:
    """The variant's mean at each assumed full spread, over the shorts whose costs are known (open ones at their last
    close)."""
    got = [(r.get("costs") or {}).get(key) for r in rows]
    got = [g["grid"] for g in got if g and all(_num(x["after_r"]) is not None for x in g["grid"])]
    out = []
    for i, s in enumerate(SP.COST_SPREAD_GRID_PCT):
        xs = [g[i]["after_r"] for g in got]
        if xs:
            out.append({"spread_text": f"assumed spread {s:g}%", "mean_text": _over(sum(xs) / len(xs), len(xs))})
    return out


def _counts_text(cells: dict, part: str, errors: list) -> str:
    c = cells["counts"]
    unseen = c["n_not_observable"]
    parts = [f"{c[k]} {word}" for k, word in COUNT_WORDS if c[k]]
    if unseen:
        parts.append(f"{sum(unseen.values())} can't be seen ({', '.join(f'{w} {n}' for w, n in sorted(unseen.items()))})")
    if errors:
        parts.append(f"{len(errors)} could not be read")
    return f"Counts over the {PART_WORDS[part]} part: " + (", ".join(parts) or "nothing left out")


def _parity_text(items: list) -> Optional[str]:
    if not items:
        return None
    why: dict = {}
    for x in items:
        if x["why"]:
            why[x["why"]] = why.get(x["why"], 0) + 1
    if not why:
        return f"Replay and ledger agree on all {len(items)}"
    return (f"Replay and ledger differ on {sum(why.values())} of {len(items)}: "
            + ", ".join(f"{w} {n}" for w, n in sorted(why.items())))


# ── the claims ───────────────────────────────────────────────────────────────────────────────────────────────────
def verdict_text(ctx: Optional[dict]) -> str:
    """The one line: the first failed rule in its failed form, else the first one not known."""
    if not ctx or ctx.get("verdict") not in VERDICTS:
        return NOT_JUDGED
    keys = ctx.get("failed" if ctx["verdict"] == CP.REJECTED else "unknown") or [None]
    label = next((c.get("label") for c in ctx.get("criteria") or [] if c.get("key") == keys[0]), None)
    if ctx["verdict"] == CP.REJECTED and label:
        label = CX.failed_words(keys[0], label)
    return VERDICTS[ctx["verdict"]].format(label=label or "a rule")


def _basis_text(row: dict) -> Optional[str]:
    if row["context_basis"] == CP.RECORDED and row["old_rules"]:
        return OLD_RULES
    return RECORDED_LATE if row["context_basis"] == CP.RECORDED and row["late"] else BASIS.get(row["context_basis"])


def _fill_text(row: dict) -> str:
    """The fill, and what the ledger itself says of it."""
    led = row["ledger"]
    if led["state"] not in CP.LEDGER_FILLED:
        return LL.NO_ENTRY_TEXT if led["state"] == LL.NO_ENTRY else LL.NO_PLAN_TEXT.get(led["state"], LL.PENDING_TEXT)
    fill = SL.WORDS["fill"].format(px=GT._px(row["fill_px"]), hhmm=LL._hhmm(row["fill_t"]) or "—")
    if led["state"] in CP.LEDGER_CLOSED:
        words = _r(led["r"])
    else:
        words = _join(STILL_OPEN, _r(led["r_now"])) if led["graded"] else LL.PENDING_TEXT
    return f"{fill} · ledger: {words}"


def _exit_words(x: dict) -> dict:
    if x["state"] == EX.CLOSED:
        r, text = x["gross_r"], _r(x["gross_r"])
    elif x["state"] == EX.OPEN:
        r = x["marks"][-1][1] if x["marks"] else None
        text = STILL_OPEN if r is None else f"{STILL_OPEN}, {_r(r)} at the last close"
    else:
        r, text = None, CANT_BE_SEEN.format(why=x["why"])
    flags = list(dict.fromkeys(FLAG_TEXT[f] for f in x["flags"] if f in FLAG_TEXT))
    return {"text": text, "tone": _tone(r) if x["state"] == EX.CLOSED else x["state"], "flags_text": _join(*flags)}


def _day_text(as_of) -> Optional[str]:
    """A stored time with its zone → its ET date; anything else (a date, a bar's own stamp) as it is."""
    at = LL._parse_at(as_of) if "T" in str(as_of or "") else None
    return at.astimezone(ET).date().isoformat() if at else as_of


def _why(ctx: Optional[dict]) -> list:
    return [{"label": c["label"], "ok": None if c.get("ok") is None else bool(c["ok"]), "value": c.get("value"),
             "need": c.get("need"), "src_text": c.get("src_text"), "as_of": _day_text(c.get("as_of")),
             "required": bool(c.get("required"))}
            for c in (ctx or {}).get("criteria") or [] if c.get("label")]


def _row(row: dict) -> dict:
    d, ctx = _as_date(row["date"]), row["context"]
    return {"id": row["id"], "symbol": row["symbol"], "date_text": f"{d:%a} {_md(d)}",
            "verdict": (ctx or {}).get("verdict"), "verdict_text": verdict_text(ctx), "basis_text": _basis_text(row),
            "fill_text": _fill_text(row), "exits": {k: _exit_words(x) for k, x in row["exits"].items()}, "why": _why(ctx)}


# ── the rules ────────────────────────────────────────────────────────────────────────────────────────────────────
def rules() -> list:
    """[{label, text, src_text}] — built from the numbers in force; whose rule each one is sits beside it."""
    third = FRACTIONS.get(SP.EXIT_TARGET_FRAC["pullback_short"], str(SP.EXIT_TARGET_FRAC["pullback_short"]))
    para = FRACTIONS.get(SP.EXIT_TARGET_FRAC["parabolic_short"], str(SP.EXIT_TARGET_FRAC["parabolic_short"]))
    days = " or ".join(str(n) for n in SP.EXIT_TIME_SESSIONS)
    grid = ", ".join(f"{s:g}" for s in SP.COST_SPREAD_GRID_PCT)
    ema = LC.LUK_PULLBACK_DAILY_EMA
    out = [
        ("Every exit", f"keeps the original stop and the first daily close over the {ema} EMA", "HOUSE: the current exit"),
        ("Prior low or AVWAP", f"{third} out at the nearest prior low or AVWAP known before the entry, at least "
                               f"{SP.EXIT_L1_MIN_R:g}R under the fill",
         "IDEA LUK, RULE MINE enPWrvGoE60 2:29:54: about a third on a gap-down into prior swing lows, one "
         "recalled trade; the resting level is ours. On another short about 15% first (QGPxe8TH27Y 29:48). The distance and "
         "the AVWAP are ours too"),
        ("Parabolic", f"{para} out {PARABOLIC_TARGET}", "MINE, a reading of LUK 0:11:48"),
        ("Gap down", "opens under the prior day's low: the rest out at the first bar's close, never at the open",
         "IDEA LUK, RULE MINE enPWrvGoE60 2:30:30: the rest out near the open of a later gap down, the same one trade; "
         "the test is ours"),
        ("Time limit", f"out at the close of session {days}, entry day counted",
         "IDEA LUK, RULE MINE 0:12:33: he said maybe"),
        ("Same bar", "the stop and a cover in one bar count as the stop", "MINE"),
        ("Costs", f"house fees; slippage assumed {SP.ENTRY_SLIP_PCT:g}% in, {SP.EXIT_SLIP_PCT:g}% out; spread not on file, "
                  f"shown at {grid}%; borrow overnight not known. {CO.NOT_MODELLED_TEXT}", "HOUSE and MINE, assumed"),
        ("Context", "an unknown rule never fits; a screen is never an entry; no short leaves the ledger's own count. "
                    "\"Fits, any volume\" passes every needed rule but the volume one, so it also holds shorts counted under "
                    "Fits the context, Rejected or Not known", "MINE"),
        ("Forward part", f"exits from {_md(SP.HOLDOUT_FROM)}; context only when recorded at the trigger, on time; a range "
                         f"from {SP.CMP_MIN_DATES} entry days; no verdict before {SP.CMP_FLOOR_WEEKS} entry weeks", "MINE"),
        ("Times", "a video time with no id beside it is in -XRflzsd2H0; the other videos are his own streams, captions read "
                  "2026-12-27, in our words", "LUK")]
    return [{"label": a, "text": b, "src_text": c + TAIL} for a, b, c in out]


# ── the payloads ─────────────────────────────────────────────────────────────────────────────────────────────────
def link_block() -> dict:
    """What the 🏁 shorts block carries while the display switch is on."""
    return {"path": PATH, "label": TITLE}


def fault_payload() -> dict:
    return {"title": TITLE, "fault": True, "fault_text": FAULT_TEXT}


def _holdout_text(cmp_: dict) -> str:
    c = cmp_[CP.PARTS[1]][SP.EXIT_PRIMARY]
    first = cmp_["context_from"]
    judged = sum(c["ledger"][k]["n"] for k in ("context", "rejected", "unknown"))
    ctx = (CONTEXT_FROM_TEXT.format(md=_md(first), n=judged) if first else
           CONTEXT_WAIT_TEXT if SF.RECORD_ON is True else CONTEXT_OFF_TEXT)
    return _join(EXIT_HOLDOUT_TEXT.format(md=_md(SP.HOLDOUT_FROM), n=c["ledger"]["today"]["n"]), ctx)


def payload_of(report: dict) -> dict:
    """The page payload of one Report. Pure."""
    cmp_, variants = report["compare"], _variants()
    past, ahead = (cmp_[p][SP.EXIT_PRIMARY] for p in CP.PARTS)
    part = CP.PARTS[1] if ahead["ledger"]["today"]["n"] else CP.PARTS[0]
    rows = [r for r in CP.filled(report["rows"]) if CP.part_of(r) == part]
    ids = {r["id"] for r in rows}
    listed = report["rows"][:SP.MAX_CLAIMS]                       # newest first; the tables above cover every row
    counts = _counts_text(cmp_[part][SP.EXIT_PRIMARY], part, report["errors"])
    if len(listed) < len(report["rows"]):
        counts = f"{counts}. {LIST_CAP_TEXT.format(k=len(listed), n=len(report['rows']))}"
    borrow = any(CO.BORROW in ((c or {}).get("unknown") or []) for r in report["rows"] for c in (r["costs"] or {}).values())
    return plain({
        "title": TITLE,
        "sample_text": SAMPLE_TEXT.format(n=_many(past["ledger"]["today"]["n"], "short"), d=_many(past["n_dates"], "day"),
                                          w=_many(past["n_weeks"], "week")),
        "holdout_text": _holdout_text(cmp_), "variants": variants, "variant_default": SP.EXIT_PRIMARY,
        "tables": {v["key"]: {p: _table(cmp_[p][v["key"]], borrow) for p in CP.PARTS} for v in variants},
        "by_rule": _by_rule(cmp_["by_rule"][part]), "rows": [_row(r) for r in listed],
        "screen": [{"symbol": c["symbol"], "verdict_text": verdict_text(c)} for c in report["screen"]],
        "grid": {v["key"]: _grid(rows, v["key"]) for v in variants},
        "parity_text": _parity_text([x for x in report["parity"] if x["id"] in ids]),
        "counts_text": counts, "rules": rules(),
        "fault": False, "fault_text": None})


def build(span: str, now: datetime, *, clock=time.monotonic) -> dict:
    """The page payload of `span` (an unknown or blank span = all), kept MEMO_SEC. One build at a time. A fault raises
    and is not kept."""
    key = span if span in LC.LUK_LEDGER_SPANS else PL.SPAN_ALL
    with _LOCK:
        held = _MEMO.get(key)
        if held is None or clock() - held[0] >= SP.MEMO_SEC:
            held = _MEMO[key] = (clock(), payload_of(PL.run(_ro(), now=now, span=key, with_screen=True)))
        return held[1]


# ── one claim's chart ────────────────────────────────────────────────────────────────────────────────────────────
def bar_stamp(t, at_end: bool) -> Optional[str]:
    """The CLOSE stamp (ET) of the 5-minute bar that holds a leg's time: `at_end` = the time is a bar's end."""
    at = LL._parse_at(t)
    if at is None:
        return None
    at = at.astimezone(ET)
    n = EX.RES_MINUTES[IN.RES_5M]
    start = at.replace(minute=at.minute // n * n, second=0, microsecond=0)
    return (start if at_end and start == at else start + timedelta(minutes=n)).strftime(LB.STAMP_FMT)


def _at_avwap(leg: dict, levels: Optional[dict]) -> bool:
    """Was this target leg the AVWAP? The replay covers at a level's own price; the first level there is the one it took."""
    if leg["why"] != EX.TARGET:
        return False
    kind = next((x["kind"] for x in (levels or {}).get("levels") or [] if _D(x["price"]) == _D(leg["px"])), None)
    return kind == PL.LV.KIND_AVWAP


def _leg(leg: dict, setup: str, levels: Optional[dict] = None) -> dict:
    frac = Fraction(leg["frac"]).limit_denominator(100)
    words, mark = LEG_WORDS[leg["why"]], LEG_MARKS[leg["why"]]
    if leg["why"] == EX.TARGET and setup == PL.LV.PARABOLIC:
        words, mark = PARABOLIC_TARGET, PARABOLIC_MARK
    elif _at_avwap(leg, levels):
        words, mark = AVWAP_TARGET, AVWAP_MARK
    at = LL._parse_at(leg["t"])
    when = f"{at.astimezone(ET):%m-%d %H:%M}" if at else "—"
    size = FRACTIONS.get(frac, f"{float(frac):.0%}")
    return {"text": f"{size} covered at {GT._px(leg['px'])}, {when}, {words}", "label": mark,
            "bar_t": bar_stamp(leg["t"], leg["why"] in ENDS), "px": leg["px"], "frac": leg["frac"], "why": leg["why"]}


def claim_payload(view: dict) -> dict:
    """The chart payload of one `pipeline.claim_view`. Pure. Lines: the short, the stop, the cover level frozen before the
    entry, his own averages for the setup (`luk.charts.levels`); the parabolic adds the open VWAP. The legs of every
    variant are served; the page marks one."""
    row, setup = view["row"], view["row"]["setup"]
    bars = [b for s in view["sessions"] for b in s["bars"]]
    lines = [{"price": x["price"], "label": f"{x['label']} {GT._px(x['price'])}", "tone": LINE_TONES[x["key"]],
              "text": GT._px(x["price"])} for x in view["lines"]]
    lines += LCH.levels(setup, view["facts"], tf=LB.FIVE_MIN, ref_close=LCH._last_close(bars))
    entry = bar_stamp(row["fill_t"], False)
    markers = [{"date": entry, "kind": "sell", "label": "short"}] if any(b.get("t") == entry for b in bars) else []
    bare = [_md(s["date"]) for s in view["sessions"] if not s["bars"]]
    return plain({"id": view["id"],
                  "tile": {"symbol": row["symbol"], "href": f"/sepa/{row['symbol']}", "bars": bars, "curves": [],
                           "lines": lines, "markers": markers},
                  "sessions": [{"date": s["date"], "res": s["res"], "through_t": s["through_t"]} for s in view["sessions"]],
                  "legs": {k: [_leg(x, setup, row["levels"]) for x in legs] for k, legs in view["legs"].items()},
                  "note": DAILY_ONLY_NOTE.format(days=", ".join(bare)) if bare else None})


def claim(claim_id: str, now: datetime) -> Optional[dict]:
    """One claim's chart payload; None for an id that is not on file."""
    view = PL.claim_view(_ro(), claim_id, now=now)
    return None if view is None else claim_payload(view)


__all__ = ["PATH", "TITLE", "build", "claim", "link_block", "fault_payload", "payload_of", "claim_payload", "rules",
           "verdict_text", "bar_stamp"]
