"""The three texts of the study: sizing.md, report.md, measured.json (spec rev 2 §3.5-§3.8). Reads finished JSON only and
decides nothing: every word was written by verdict.py.
"""
from __future__ import annotations

from . import const as K
from .controls import GATED, SHOWN

ENGINE_KEYS = ("vendor.py", "engine.py", "groups.json")
NAMES = {
    "x930": "EMA9 crosses over EMA30", "x921": "EMA9 crosses over EMA21", "rise": "+ both EMAs rising",
    "fast": "+ EMA9 slope in the top third", "macd": "+ EMA12 over EMA26", "rs_qqq": "+ stronger than QQQ",
    "rs_sector": "+ stronger than its industry", "pb": "entered after the first healthy pullback",
    "tight": "+ tight and shrinking 9/21/50", "all3": "+ 9, 21, 50 all rising", "tight_all3": "+ tight and all rising",
    "full": "all five filters, at the cross", "full_pb": "all five filters, then the pullback (HEADLINE)",
}


def num(x, dp=2, sign=True):
    return "n/a" if x is None else f"{x:{'+' if sign else ''}.{dp}f}"


def share(x, dp=0):
    return "n/a" if x is None else f"{100 * x:.{dp}f}%"


def ci(b, lo="lo", hi="hi"):
    if not b or b.get(lo) is None:
        return "no interval"
    return f"{num(b[lo])} to {num(b[hi])}"


def table(head, rows) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(out + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]) + "\n"


def wide(cell_series, side):
    """The end of the interval that is nearest to zero or past it, over the three clusterings."""
    v = [b.get(side) for b in cell_series.values()]
    return None if any(x is None for x in v) else (min(v) if side == "lo" else max(v))


def balance_table(rows) -> str:
    head = ["arm", "hold", "trades", "matched", "20-session return", "price", "ADR", "dollar volume", "last 5 sessions",
            "EMA9 slope", "industry mix gap", "gone: trades / controls", "verdict word?"]
    out = []
    for r in rows:
        d = r["std_diff"]
        gone = f"{share(r['vanished'], 1)} / {share(r['ctrl_vanished'], 1)}" if "vanished" in r else "not read"
        out.append([r["arm"], r["h"], r["trades"], share(r["matched_share"]), *(num(d[k]) for k in SHOWN),
                    share(r["industry_gap"]), gone, "no: " + "; ".join(r["no_word"]) if r["no_word"] else "yes"])
    return table(head, out)


# ── sizing.md ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def sizing_md(s) -> str:
    smoke = f" SMOKE: every {s['stride']}th name; counts are not the study's." if s["stride"] else ""
    L = [f"# Short-Term Cross: sizes before any outcome{smoke}", "",
         "Counts, cut points and match balance. No forward return is read by this stage.", "",
         "## Cut points (earlier half only)", ""]
    c = s["cutpoints"]
    L.append(table(["what", "now", "spec §1.5"], [
        *([f"{p} {k}", num(c[p][k], 3, False), K.SPEC_CUTS[p][k]] for p in ("x930", "x921") for k in ("slope_min", "spread_max")),
        ["x930 EMA30 slope, top third", num(c["x930_slope_slow_min"], 3, False), ""],
        ["price bands $", " / ".join(num(x, 2, False) for x in c["price_bands"]), ""],
        ["match SDs", ", ".join(f"{k} {v:.3f}" for k, v in sorted(c["match_sd"].items())), "lr20 0.095, ladr 0.578"],
    ]))
    L += ["## Signals", ""]
    rows = []
    for a in K.ARMS + K.SIDE_FILTERS:
        r = s["arms"][a]
        want = K.SPEC_COUNTS.get(a, (None, None))
        t10 = r["thinned_later"]["10"]
        ok = "" if want[0] is None or s["stride"] else ("same" if (r["later"], t10) == (want[0], want[1] or t10) else "DIFFERENT")
        rows.append([a, r["earlier"], r["later"], want[0] or "", t10, want[1] or "", ok, r.get("unknown_later", ""), r["later_dates"],
                     r["later_names"], " / ".join(num(r["detectable"][h], 2, False) for h in ("5", "10", "20"))])
    L.append(table(["arm", "earlier half", "later half", "spec", "thinned at 10", "spec", "check", "unknown (later)", "dates", "names",
                    "could see, % at 5/10/20"], rows))
    L.append(f"Spec, earlier half: x930 {K.SPEC_X930_EARLIER}, x921 {K.SPEC_X921_EARLIER}. \"Could see\" uses the insider study's "
             f"spread; the headline at {K.PRIMARY_H} sessions at 95%, every other cell corrected for {K.N_OTHER_CELLS}.\n")
    L += ["## First pullback after a 9×30 cross, later half", ""]
    rows = []
    for v, r in s["pullbacks"].items():
        want = K.SPEC_PULLBACKS[v]
        got = (r["plain"]["later"], r["full"]["later"])
        rows.append([v, got[0], want[0], got[1], want[1], "" if s["stride"] else ("same" if got == want else "DIFFERENT"),
                     r["full"]["dates"], r["full"]["names"], num(r["full"]["median_sessions_after_cross"], 0, False)])
    L.append(table(["version", "plain", "spec", "full", "spec", "check", "full: dates", "full: names", "sessions after cross"], rows))
    L += ["## Match balance (standardised gap, trade minus the mean of its controls), later half", "",
          f"Any of the first four over {K.BALANCE_MAX}, or under two thirds matched, and the cell gets no verdict word.", "",
          balance_table([b for b in s["balance"] if b["half"] == "later"]),
          "## The same, earlier half", "", balance_table([b for b in s["balance"] if b["half"] == "earlier"]),
          "## Funnel", "", table(["what", "count"], sorted(s["funnel"].items())),
          f"Cohort names a day, later half: {num(s['cohort_names_a_day_later'], 0, False)}. No industry on file: "
          f"{share(s['no_industry_share'], 1)} of name-days. An unfiled jump of 2 to 5 times in the 60 bars before: "
          f"{s['unfiled_x2_later']} later-half crosses. Seconds: {s['seconds']}."]
    return "\n".join(L) + "\n"


# ── report.md ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _cell_line(c):
    b = c["later"]
    if not b["trades"]:
        return [c["arm"], c["h"], 0] + ["n/a"] * 9 + [c["reads"]]
    return [c["arm"], c["h"], b["trades"], num(b.get("realised_size"), 2, False),
            f"{num(b['XN']['date']['mean'])} ({num(wide(b['XN'], 'lo'))} to {num(wide(b['XN'], 'hi'))})",
            f"{num(b['XG']['date']['mean'])} ({num(wide(b['XG'], 'lo'))} to {num(wide(b['XG'], 'hi'))})",
            f"{num(b['net_mean'])} ({num(wide(b['AN'], 'lo'))} to {num(wide(b['AN'], 'hi'))})", num(b["stress_mean"]),
            share(b["win_rate"]), share(b["touch10_rate"]), f"{num(b['mae_mean'])} / {num(b['mfe_mean'])}",
            num(c["earlier"]["XN"]), c["reads"]]


CELL_HEAD = ["arm", "hold", "trades", "could see %", "net over controls % (widest interval)", "gross over controls %",
             "own net %", "stress net %", "share up", "traded 10% under", "worst / best on the way %", "earlier half, net over", "reads"]


def _detail(c) -> str:
    b, p = c["later"], c["placebo"]
    if not b["trades"]:
        return "No trades.\n"
    L = [table(["", "mean %", "by date", "by block", "by name"],
               [[lab, num(b[k]["date"]["mean"]), *(ci(b[k][q]) for q in ("date", "block", "name"))]
                for k, lab in (("XN", "net over controls"), ("XG", "gross over controls"), ("AN", "own net"))]),
         f"Trades {b['trades']} ({b['matched']} with a twin) in {b['names']} names on {b['dates']} dates, {b['blocks']} blocks. "
         f"Signals {b['signals']}, no entry bar {b['no_entry']}, flagged jump {b['flagged']}, inside an open hold {b['overlap_skipped']}.",
         f"Trimmed net over controls {num(b['xn_trim'])}%. Name halves {num(b['halves_xn'][0])}% / {num(b['halves_xn'][1])}%. "
         f"P2: beats {share(p['beat_net'], 1)} of random same-day sets net, {share(p['beat_gross'], 1)} gross.",
         f"Gone during the hold: trades {share(b['vanished'], 1)}, controls {share(b['ctrl_vanished'], 1)}.", "",
         table(["robust row", "trades", "net over controls %", "95% by date", "keeps the sign"],
               [[k, r["n"], num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"), "yes" if r["keeps_sign"] else
                 ("no" if r["testable"] else "not testable")] for k, r in c["robust"]["rows"].items()])]
    return "\n".join(L)


def report_md(res, sizing, frozen, deviations) -> str:
    cells = res["cells"]
    top = next(c for c in cells if c["primary"])
    others = [c for c in cells if not c["primary"]]
    b = top["later"]
    L = ["# Short-Term Cross: what the backtest shows", "",
         f"**1 primary test, {res['n_other_cells']} others.** Research only; outside Gajjala's method. Not advice, not an alert, not a "
         "rank. Nothing here changes a gate.", "",
         f"Entry the next open, exit the close {' / '.join(str(h) for h in K.HORIZONS)} sessions later, no stop. Read on entries "
         f"{K.SPLIT_ENTRY} to {K.LAST_ENTRY}; cut points from {K.SPAN_START} to the day before. Frozen {frozen['frozen_at']}.", "",
         "## Changes after a freeze", "", *(deviations or ["None."]), ""]
    if frozen.get("earlier"):
        L += [f"Earlier freezes: {', '.join(f['frozen_at'] for f in frozen['earlier'])}.", ""]
    if frozen.get("outcomes_seen"):
        L += ["**Results already existed when this freeze was made: outcomes had been seen.**", ""]
    L += ["## Are the controls like the trades? (read before any result)", "",
          f"Standardised gaps. Any of the first four ({', '.join(GATED)}) over {K.BALANCE_MAX}, or under two thirds matched: no verdict "
          "word. The last 5 sessions and the slope are NOT matched: a cross is a recent jump, so the controls had the same month, "
          "not the same week.", "",
          balance_table([dict(c["balance"], arm=c["arm"], h=c["h"]) for c in cells]),
          "Industry codes that differ most, headline: " + _industries(top["balance"], res["group_codes"]) + ".", "",
          "## The primary test", "",
          f"{NAMES[top['arm']]}, {top['h']} sessions, two-sided 95%.", "",
          "**This test has no interval, so no size it could see.**" if b.get("realised_size") is None else
          f"**This test could only see about {num(b['realised_size'], 1, False)}% or more.**", "",
          f"**Result: {top['reads']}**", "", f"Why: {top['why']}.", "", _detail(top),
          f"It speaks for the {share(top['balance']['matched_share'])} of trades that have a twin; the hottest names mostly have none. "
          "`match_bin` in the side rows keeps them.", "",
          f"## The other {len(others)} arm × hold cells", "",
          f"Each at {res['level_others']:.2f}% (corrected for {res['n_other_cells']}). An EDGE here never lifts the headline.", "",
          table(CELL_HEAD, [_cell_line(c) for c in others]),
          "## Does a filter add to the plain cross?", "",
          "Difference in net and gross over controls. The nine filter rows split the same thinned plain crosses.", "",
          table(["row", "hold", "trades", "could see %", "net difference % (widest interval)", "gross difference %",
                 "earlier half, net", "reads"], [_family_line(f) for f in res["family_b"]]),
          "## Side rows (no verdict word, 95% by date, not corrected)", "",
          table(["row", "arm", "hold", "half", "trades", "matched", "net over controls %", "95%", "own net %", "share up",
                 "20-session gap"], [_side_line(r) for r in res["side_rows"]]),
          "## Date shift (gates nothing)", "",
          "The same names bought 21 to 252 sessions later, forward only. Score = net minus the mean of the same day, price band and "
          "dollar-volume tier.", "",
          table(["arm", "hold", "score %", "shifted score %", "beats", "dropped"],
                [[d["arm"], d["h"], num(d.get("score_net")), num(d.get("shifted_net")), share(d["beat_net"], 1),
                  share(d.get("dropped_share"))] for d in res["date_shift"]]),
          "## Limits", "",
          "- No market cap of the day; one industry snapshot per name (first two SIC digits); type lists quarterly; dividends not counted.",
          "- Two earlier studies (insider buys, 50/200 cross) read this price panel, for other signals.",
          "- ADRs and names with no industry are out of `rs_sector`, `full` and `full_pb`: unknown, not failed "
          f"({sizing['arms']['full'].get('unknown_later')} later-half crosses).",
          "- A name that stopped printing leaves at its last close; `vanish_m100` values it at -100%, mergers included, also after a flagged "
          "jump.",
          f"- Forward check: a log only. {K.PRIMARY_H} sessions readable from about {K.FORWARD_READABLE[K.PRIMARY_H]} "
          f"(5: {K.FORWARD_READABLE[5]}, 20: {K.FORWARD_READABLE[20]}); before that every EDGE or LEAD is \"forward check not "
          f"readable before {K.FORWARD_READABLE[K.PRIMARY_H]}\".", "",
          "## Counts", "", table(["what", "count"], sorted(res["funnel"].items())),
          "30 random headline trades for a check by hand: `hand_check` in results.json; all of them: headline_trades.json.", ""]
    return "\n".join(L)


def _industries(b, codes) -> str:
    name = lambda g: "none on file" if int(g) < 0 else f"SIC {codes[int(g)]}"                    # noqa: E731
    return ", ".join(f"{name(g)} {share(x[0])} vs {share(x[1])}" for g, x in b["industries"].items()) or "none"


def _family_line(f):
    d = f["later"]
    n = f"{d['a']['trades']} / {d['b']['trades']}"
    if d["XN"]["diff"] is None or "date" not in d["XN"]:
        return [f["row"], f["h"], n, "n/a", "n/a", "n/a", "n/a", f["reads"]]
    q = {s: {k: d[s][k] for k in ("date", "block", "name")} for s in ("XN", "XG")}
    return [f["row"], f["h"], n, num(d.get("realised_size"), 2, False),
            f"{num(d['XN']['diff'])} ({num(wide(q['XN'], 'lo'))} to {num(wide(q['XN'], 'hi'))})",
            f"{num(d['XG']['diff'])} ({num(wide(q['XG'], 'lo'))} to {num(wide(q['XG'], 'hi'))})",
            num(f["earlier"]["XN"]["diff"]), f["reads"]]


def _side_line(r):
    return [r["row"], r["arm"], r["h"], r["half"], r["trades"], r["matched"], num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"),
            num(r["AN_mean"]), share(r["win_rate"]), num(r["std_diff"]["ret20"])]


# ── measured.json ─────────────────────────────────────────────────────────────────────────────────────────────────────
def measured(res, frozen) -> dict:
    """What the view may show, with the sha256 of the four files it must be running (spec §3.8)."""
    files = frozen["files"]
    cell = lambda c: {"arm": c["arm"], "h": c["h"], "word": c["word"], "reads": c["reads"], "why": c["why"],            # noqa: E731
                      "trades": c["later"]["trades"], "could_see_pct": c["later"].get("realised_size"),
                      "net_over_controls": ((c["later"].get("XN") or {}).get("date") or {}).get("mean"),
                      "own_net": c["later"].get("net_mean"), "win_rate": c["later"].get("win_rate")}
    top = next(c for c in res["cells"] if c["primary"])
    text = f"Measured: {top['reads']}"
    if top["word"] in ("EDGE", "LEAD"):
        text += f". Forward check not readable before {K.FORWARD_READABLE[K.PRIMARY_H]}"
    return {"study": K.STUDY, "frozen_at": frozen["frozen_at"], "span": [K.SPAN_START, K.SPLIT_ENTRY, K.LAST_ENTRY],
            "shas": {**{k: files[f"short_term_cross/{k}"] for k in ENGINE_KEYS}, "cutpoints.json": files["cutpoints.json"]},
            "line": text, "headline": cell(top), "cells": [cell(c) for c in res["cells"]]}
