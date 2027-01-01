"""The three texts of the study: sizing.md, report.md, measured.json. Reads finished JSON only and decides nothing: every word
was written by verdict.py.
"""
from __future__ import annotations

from studies.st_cross import const as B
from studies.st_cross.controls import GATED, SHOWN
from studies.st_cross.report import _industries, ci, num, share, table, wide

from . import const as K
from . import formula as F

ENGINE_KEYS = ("vendor.py", "engine.py")
NAMES = {
    "S_bull_conf": "gap 1% or less and narrowing, confirmed up turn (PRIMARY)", "S_bull_early": "the same, early up turn",
    "S_bear_conf": "gap 1% or less and narrowing, confirmed down turn", "S_bear_early": "the same, early down turn",
    "S_watch_long": "compression watch, bought", "S_watch_short": "compression watch, shorted",
    "ND_bull_conf": "gap in daily ranges, narrowing, tight on 3 of 5 bars: a merge that lasts, confirmed up turn (PRIMARY)",
    "ND_bull_early": "the same, early up turn", "ND_bear_conf": "a merge that lasts, confirmed down turn",
    "ND_bear_early": "the same, early down turn", "ND_watch_long": "a merge that lasts, no direction, bought",
    "ND_watch_short": "a merge that lasts, no direction, shorted",
    "PT_bull_conf": "pass-through: tight on fewer than 3 of 5 bars, up", "PT_bear_conf": "pass-through, down",
    "N_bull_conf": "gap measured in daily ranges, up", "N_bear_conf": "gap measured in daily ranges, down",
    "D_bull_conf": "tight on 3 of 5 bars, up", "D_bear_conf": "tight on 3 of 5 bars, down",
    "W_bull_conf": "tight on any of the last 5 bars, up", "W_bear_conf": "tight on any of the last 5 bars, down",
    "R_bull": "the up turn with no gap test", "R_bear": "the down turn with no gap test", "x921": "plain EMA9 over EMA21 cross",
}
SEEN = ("\"Out-of-sample\" means the cut points only: they come from the earlier half. The later half was already read on 2026-12-30 "
        "for two neighbours, the plain 9/21 cross and a tight 9/21/50 filter on a cross.")
TWENTY = ("**Win shares.** Beside each stands the average win, in R, that it needs to break even when a loss is 1R, before costs: a 20% "
          "win share needs over 4R per win. The \"20% win rate\" quoted for Luk is not verified anywhere here.")
STOP_RULE = ("**Every word is read with equal stops (`stop_same`):** trade, control and random name all get a stop the same number of "
             "their own daily ranges from the entry. The 5-bar stop (`stop`: the lowest low, or for a short the highest high, of the last "
             f"{F.STOP_BARS} bars) is printed beside every cell as a description and gets no word: it is {K.BIAS}, because a signal's own stop "
             "is wider than its controls'. Both stops are ours, not Ajay's and not a book's.")


def _stop_gap(g):
    return "n/a" if not g or g["trade_median"] is None else \
        f"{num(g['trade_median'], 2, False)} / {num(g['control_median'], 2, False)} ({num(g['std_diff'])})"


def _wins(x):
    return "n/a" if x["win_share"] is None else f"{share(x['win_share'])} (needs {num(x['needs_r'], 1, False)}R)"


def _share_up(w):
    return _wins({"win_share": w, "needs_r": (1.0 - w) / w if w else None})


def balance_table(rows) -> str:
    head = ["arm", "hold", "trades", "matched", "20-session return", "price", "ADR", "dollar volume", "last 5 sessions", "EMA9 slope",
            "industry mix gap", "5-bar stop distance in ranges, trade / control (gap)", "verdict word?"]
    out = []
    for r in rows:
        d, g = r["std_diff"], r.get("stop_gap") or {}
        gap = _stop_gap(g) if "trade_median" in g else "; ".join(f"{side} {_stop_gap(x)}" for side, x in g.items())
        out.append([r["arm"], r["h"], r["trades"], share(r["matched_share"]), *(num(d[k]) for k in SHOWN), share(r["industry_gap"]), gap,
                    "no: " + "; ".join(r["no_word"]) if r["no_word"] else "yes"])
    return table(head, out)


# ── sizing.md ───────────────────────────────────────────────────────────────────────────────────────────────────
def sizing_md(s) -> str:
    smoke = f" SMOKE: every {s['stride']}th name; counts are not the study's." if s["stride"] else ""
    c, sh = s["cutpoints"], s["shares"]
    L = [f"# LUK-MODIFIED: sizes before any outcome{smoke}", "",
         "Counts, cut points and match balance. No forward return is read by this stage.", "",
         f"**Tests: {len(K.PRIMARIES)} primary at {K.LEVEL_PRIMARY}%, {s['n_other_cells']} others** ({len(K.ARMS)} arms × {len(K.HORIZONS)} "
         f"holds less {len(K.PRIMARIES)}, and "
         f"{len(K.FB_SPLIT) + len(K.FB_BETWEEN)} Family B rows × {len(K.HORIZONS)}), each other one at {s['level_others']:.3f}%.", "",
         "## Cut points (earlier half only)", "",
         table(["what", "value"], [
             ["τ, gap in daily ranges", f"{num(c['tau'], 3, False)} (probe: about {K.PROBE_TAU})"],
             ["earlier-half bars with a gap of 1% or less", share(c["zone_share"], 1)],
             *([f"`stop_same` k, {n}", f"{num(v, 2, False)} ranges"] for n, v in c["stop_k"].items()),
             *([f"a run came first, {a}", f"{num(v, 1)}% or more"] for a, v in c["run_first_min"].items()),
             *([f"cross-through, {a}", f"{num(v, 2, False)}% a bar or more"] for a, v in c["cross_through_min"].items()),
             ["price bands $", " / ".join(num(x, 2, False) for x in c["price_bands"])],
             ["match SDs", ", ".join(f"{k} {v:.3f}" for k, v in sorted(c["match_sd"].items()))]]),
         "## Signals", ""]
    rows = []
    for a in F.SIGNALS:
        r, want = s["signals"][a], K.PROBE_COUNTS.get(a, (None, None))
        t10 = r["thinned_later"]["10"]
        ok = "" if want[0] is None or s["stride"] else ("same" if (r["later"], t10) == (want[0], want[1] or t10) else "DIFFERENT")
        rows.append([a, r["earlier"], r["later"], want[0] or "", t10, want[1] or "", ok, r["later_dates"], r["later_names"],
                     " / ".join(num(r["detectable"][h], 2, False) for h in ("5", "10", "20"))])
    L += [table(["signal", "earlier half", "later half", "critique's probe", "thinned at 10", "probe", "check", "dates", "names",
                 "could see, % at 5/10/20"], rows),
          "\"Could see\" uses the insider study's spread with no stop.\n",
          "## What the signals are made of, later half", "",
          table(["what", "share"], [
              *([f"{k}: confirmed on the same bar", share(v, 1)] for k, v in sh["early_confirmed_same_bar"].items()),
              *([f"{k}: the direction is new on that bar too", share(v, 1)] for k, v in sh["true_turn"].items()),
              *([f"{k}: the same arm fired in the 20 sessions before", share(v, 1)] for k, v in sh["same_arm_in_20_sessions_before"].items()),
              *([f"{k}: out of the zone on the turn bar", share(v, 1)] for k, v in sh["window_out_of_zone_on_the_turn_bar"].items()),
              *([f"{k}: opened more than one range from the close before", share(v, 1)] for k, v in sh["opened_over_one_range_away"].items()),
              *([f"{k}: the normalized zone and the turn were already on the bar before", share(v, 1)]
                for k, v in sh["zone_was_already_on"].items()),
              ["S_watch: no direction in the 5 bars before", share(sh["watch_quiet"], 1)]]),
          "S_bull_conf signals a day, later half: " + " / ".join(num(x, 0, False) for x in sh["headline_signals_a_day"])
          + " (10th, 50th, 90th percentile, most).\n",
          "## Family B splits, later-half signals before thinning", "",
          table(["split", "pass", "fail", "unknown"], [[k, v["pass"], v["fail"], v["unknown"]] for k, v in s["splits_later"].items()]),
          "## Match balance (standardised gap, trade minus the mean of its controls), later half", "",
          f"Any of the first four over {B.BALANCE_MAX}, or under two thirds matched, and the cell gets no verdict word. Stop distance here is "
          "from the signal close; it is printed, never a gate.", "",
          balance_table([b for b in s["balance"] if b["half"] == "later"]),
          "## The same, earlier half", "", balance_table([b for b in s["balance"] if b["half"] == "earlier"]),
          "## Funnel", "", table(["what", "count"], sorted(s["funnel"].items())),
          f"Cohort names a day, later half: {num(s['cohort_names_a_day_later'], 0, False)}. No industry on file: "
          f"{share(s['no_industry_share'], 1)} of name-days. ADRs: {share(s['adr_share'], 1)}. Seconds: {s['seconds']}."]
    return "\n".join(L) + "\n"


# ── report.md ───────────────────────────────────────────────────────────────────────────────────────────────────
def _range(x):
    return f"{num(x['date']['mean'])} ({num(wide(x, 'lo'))} to {num(wide(x, 'hi'))})"


CELL_HEAD = ["arm", "side", "hold", "trades", "could see %", "net over controls % (widest interval)", "gross over controls %",
             "own net %", "cost %", "median net %", "R net, mean / median", "win share", "mean win R / loss R",
             "stopped out: trade / control", "no-stop line: net over controls % (95% by date)", "earlier half", "reads",
             f"`stop`, the 5-bar stop, no word, {K.BIAS}: net over controls % (95% by date)", "`stop`: own net %, mean R",
             "`stop`: win share", "`stop`: stopped out, trade / control", "`stop`: distance in ranges, trade / control (gap)"]


def _cell_line(c):
    b = c["later"]
    if not b["trades"]:
        return [c["arm"], c["side"], c["h"], 0] + ["n/a"] * 12 + [c["reads"]] + ["n/a"] * 5
    hold, own = c["hold_line"]["XN"], c["own_stop"]
    return [c["arm"], c["side"], c["h"], b["trades"], num(b.get("realised_size"), 2, False), _range(b["XN"]), _range(b["XG"]),
            _range(b["AN"]), num(b["cost_mean"], 2, False), num(b["net_median"]), f"{num(b['r_mean'])} / {num(b['r_median'])}",
            _wins(b), f"{num(b['win_r'])} / {num(b['loss_r'])}", f"{share(b['stopped_rate'])} / {share(b['ctrl_stopped_rate'])}",
            f"{num(hold['mean'])} ({ci(hold, 'lo95', 'hi95')})", num(c["earlier"]["XN"]), c["reads"],
            f"{num(own['XN']['mean'])} ({ci(own['XN'], 'lo95', 'hi95')})", f"{num(own['net_mean'])}, {num(own['r_mean'])}R", _wins(own),
            f"{share(own['stopped_rate'])} / {share(own['ctrl_stopped_rate'])}", _stop_gap(own["stop_gap"])]


def _beside(name, x):
    return [name, x["trades"], x["matched"], num(x["XN"]["mean"]), ci(x["XN"], "lo95", "hi95"), num(x["net_mean"]), num(x["net_median"]),
            num(x["r_mean"]), share(x["stopped_rate"]), share(x["ctrl_stopped_rate"])]


def _detail(c) -> str:
    b, p, own = c["later"], c["placebo"], c["own_stop"]
    if not b["trades"]:
        return "No trades.\n"
    return "\n".join([
        table(["", "mean %", "by date", "by block", "by name"],
              [[lab, num(b[k]["date"]["mean"]), *(ci(b[k][q]) for q in ("date", "block", "name"))]
               for k, lab in (("XN", "net over controls"), ("XG", "gross over controls"), ("AN", "own net"))]),
        f"Trades {b['trades']} ({b['matched']} with a twin) in {b['names']} names on {b['dates']} dates, {b['blocks']} blocks. Signals "
        f"{b['signals']}, no entry bar {b['no_entry']}, no stop distance {b['no_stop']}, flagged jump {b['flagged']}, inside an open "
        f"hold {b['overlap_skipped']}.",
        f"Stopped out: trades {share(b['stopped_rate'])}, controls {share(b['ctrl_stopped_rate'])}. Win share {_wins(b)}: mean "
        f"win {num(b['win_r'])}R, mean loss {num(b['loss_r'])}R. R net: mean {num(b['r_mean'])} (95% by date {ci(b['R'], 'lo95', 'hi95')}), "
        f"median {num(b['r_median'])}. These are with equal stops, in ranges. Round trip cost {num(b['cost_mean'], 2, False)}%. Stop-outs on "
        f"a spike bar (a low 20% under, or a high 25% over, the body): {b['spike_stops']}.",
        f"Trimmed net over controls {num(b['xn_trim'])}%. Name halves {num(b['halves_xn'][0])}% / {num(b['halves_xn'][1])}%. P2: beats "
        f"{share(p['beat_net'], 1)} of random same-day sets net, {share(p['beat_gross'], 1)} gross.",
        f"Gone while open: trades {share(b['vanished'], 1)}, controls {share(b['ctrl_vanished'], 1)}.", "",
        table(["robust row", "trades", "net over controls %", "95% by date", "keeps the sign"],
              [[k, r["n"], num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"), "yes" if r["keeps_sign"] else
                ("no" if r["testable"] else "not testable")] for k, r in c["robust"]["rows"].items()]),
        table(["beside it, no word", "trades", "matched", "net over controls %", "95% by date", "own net %", "median %", "mean net R",
               "stopped out", "controls stopped out"],
              [_beside("no stop (`hold`)", c["hold_line"]), _beside("the 5-bar stop (`stop`), see below", own)]
              + ([_beside("worst fill (`stop_low`): `stop`, but a stopped trade or control leaves at that bar's low", c["worst_fill"])]
                 if c["worst_fill"] else [])
              + ([_beside("equal stops, last 5 sessions matched too (`match5`)", c["match5"])] if c["match5"] else [])),
        f"**The 5-bar stop is a description with no word: {K.BIAS}.** Its win share {_wins(own)}: mean win {num(own['win_r'])}R, mean loss "
        f"{num(own['loss_r'])}R, median {num(own['r_median'])}R; a stop one or two cents away makes an R very large. Distance in daily "
        f"ranges, trade / control: {_stop_gap(own['stop_gap'])}.",
        f"House stress costs (the entry side doubled), own net: {num(b['stress_mean'])}% with equal stops, {num(own['stress_mean'])}% with "
        "the 5-bar stop."])


def _family_line(f):
    d = f["later"]
    n = f"{d['a']['trades']} / {d['b']['trades']}"
    if d["XN"]["diff"] is None or "date" not in d["XN"]:
        return [f["row"], f["side"], f["h"], n, "n/a", "n/a", "n/a", "n/a", f["reads"]]
    q = {s: {k: d[s][k] for k in ("date", "block", "name")} for s in ("XN", "XG")}
    return [f["row"], f["side"], f["h"], n, num(d.get("realised_size"), 2, False),
            *(f"{num(d[s]['diff'])} ({num(wide(q[s], 'lo'))} to {num(wide(q[s], 'hi'))})" for s in ("XN", "XG")),
            num(f["earlier"]["XN"]["diff"]), f["reads"]]


def _walk_md(res) -> list:
    w, rows, conf = res["walk"], [], []
    of = lambda n, d: "n/a" if not d else f"{n} ({100 * n / d:.0f}%)"                            # noqa: E731
    for side, x in w.items():
        n = x["early_signals"]
        rows.append([side, n, *(of(x[k], n) for k in ("same_bar", "confirmed_later", "invalidated_first", "neither", "too_few_bars")),
                     f"{num(x['waiting_cost_close_mean'])} / {num(x['waiting_cost_close_median'])}"])
        for bars, b in sorted(x["conf"].items(), key=lambda kv: int(kv[0])):
            total = sum(b.values())
            conf.append([side, bars, total, *(of(b[k], total) for k in ("invalidated", "expired", "valid", "too_few_bars"))])
    return ["## State walk (reads later bars; no word)", "",
            f"Every fresh early signal: confirmed within {K.WALK_CONFIRM} bars, or ended first by a close past both lines. Waiting cost = "
            "how much worse the confirmed close was.", "",
            table(["side", "early signals", "confirmed on the same bar", "confirmed later", "ended first", "neither", "too few bars",
                   "waiting cost %, mean / median"], rows),
            f"Every fresh confirmed signal. Invalidated = a close past both lines. Expired = a gap over {F.EXPIRED_PCT:g}% and not "
            "invalidated.", "",
            table(["side", "by bar", "confirmed signals", "invalidated", "expired", "still valid", "too few bars"], conf),
            "## Early or confirmed: the same episodes, bought both ways (no word)", "",
            "Only episodes that were confirmed on a later bar. Each trade is held its own full hold from its own entry, 5-bar stop. Above "
            "zero = the early entry did better. It leaves out the early signals that were never confirmed, so the early side is favoured by "
            "construction: the wait ended in a move its way. It is above zero on random prices too.", "",
            table(["side", "hold", "episodes", "both traded", "entry price, cost of waiting %: mean / median", "early net %",
                   "confirmed net %", "early minus confirmed, net %", "95% by date"],
                  [[p["side"], p["h"], p["episodes"], p["both_traded"], f"{num(p['entry_cost_mean'])} / {num(p['entry_cost_median'])}",
                    num(p["early_net"]), num(p["conf_net"]), num(p["net_diff"]["mean"]), ci(p["net_diff"], "lo95", "hi95")]
                   for p in res["paired"]])]


def _years_md(res) -> list:
    L = ["## Year by year (no word)", "",
         f"Entry year, {K.YEAR_H} sessions, both halves, with equal stops (`stop_same`) and with the 5-bar stop (`stop`). The cells are thinned the same way, so the "
         f"years add up to them. Against controls the `stop` tables are {K.BIAS}; the columns about the trades themselves (stopped out, win "
         "share, R, own net) carry no such bias on either line. "
         f"A signal needs {F.MIN_BARS} bars, so the first year of the panel has none. Downside excursion = the furthest against the trade "
         "while it was open. \"Cut points were learned here\": not evidence, those years set the limits.", "", TWENTY, ""]
    plain = ["year", "trades", "stopped out", "win share", "mean win R", "mean loss R", "mean net R", "95% by date", "own net %",
             "net over controls %", "95% by date", "downside %, median / 90th", "downside R, median / 90th"]
    for arm in K.YEAR_ARMS:
        L += [f"### {arm}: {NAMES[arm]}" + (", before borrow" if K.ARM[arm].side == K.SHORT else ""), ""]
        for line in (K.WORD_LINE, K.OWN_LINE):
            L += _year_table([r for r in res["years"] if (r["arm"], r["line"]) == (arm, line)], line, plain)
    return L


def _year_table(rows, line, plain) -> list:
    extra, body = any("worst_net" in r for r in rows), []
    for r in rows:
        note = {"yes": "cut points were learned here", "in part": f"cut points were learned here up to {K.SPLIT_ENTRY}"}.get(
            r["learned_here"], "")
        if not r["trades"]:
            body.append([r["year"], 0] + ["n/a"] * (len(plain) - 2 + (3 if extra else 0)) + [note])
            continue
        pair = lambda x: f"{num(x[0], 2, False)} / {num(x[1], 2, False)}"                    # noqa: E731
        body.append([r["year"], r["trades"], share(r["stopped_rate"]), _wins(r), num(r["win_r"]), num(r["loss_r"]), num(r["r_mean"]),
                     ci(r["R"], "lo95", "hi95"), num(r["net_mean"]), num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"),
                     pair(r["down_pct"]), pair(r["down_r"]),
                     *([f"{num(r['stress_net'])} / {num(r['stress_r'])}", f"{num(r['worst_net'])} / {num(r['worst_r'])}",
                        num(r["worst_xn"])] if extra else []), note])
    what = "Equal stops (`stop_same`)" if line == K.WORD_LINE else f"The 5-bar stop (`stop`), against controls {K.BIAS}"
    return [what + ":", "",
          table(plain + (["stress costs: net % / R", "worst fill: net % / R", "worst fill, over controls %"] if extra else []) + [""], body)]


def report_md(res, sizing, frozen, deviations) -> str:
    cells = res["cells"]
    tops, others = [c for c in cells if c["primary"]], [c for c in cells if not c["primary"]]
    L = ["# LUK-MODIFIED: what the backtest shows", "",
         f"**{len(tops)} primary tests, {res['n_other_cells']} others.** Research only; outside Gajjala's and Luk's own methods. Not advice, not an "
         "alert, not a rank. Nothing here changes a gate.", "", SEEN, "",
         f"Entry the next open; exit at the stop, or at the close {' / '.join(str(h) for h in K.HORIZONS)} sessions later. Read on "
         f"entries {K.SPLIT_ENTRY} to {K.LAST_ENTRY}; cut points from {K.SPAN_START} to the day before. Short rows are before borrow: no "
         f"fee, no locate, no dividend owed is counted, and a short arm is LEAD at most. Frozen {frozen['frozen_at']}.", "",
         STOP_RULE, "", "## Changes after a freeze", "", *(deviations or ["None."]), ""]
    if frozen.get("earlier"):
        L += [f"Earlier freezes: {', '.join(f['frozen_at'] for f in frozen['earlier'])}.", ""]
    if frozen.get("outcomes_seen"):
        L += ["**Results already existed when this freeze was made: outcomes had been seen.**", ""]
    L += ["## Are the controls like the trades? (read before any result)", "",
          f"Standardised gaps. Any of the first four ({', '.join(GATED)}) over {B.BALANCE_MAX}, or under two thirds matched: no verdict "
          "word. The last 5 sessions, the slope and the stop distance are NOT matched: a turn is a recent move, so the controls had the "
          "same month, not the same week, and a nearer 5-bar stop (last column but one).", "",
          balance_table([dict(c["balance"], arm=c["arm"], h=c["h"], stop_gap=c["own_stop"]["stop_gap"]) for c in cells]),
          "## The primary tests", "", TWENTY, ""]
    for top in tops:
        size = top["later"].get("realised_size")
        L += [f"### {top['arm']}", "", f"{NAMES[top['arm']]}, {top['h']} sessions, equal stops, two-sided {res['level_primary']}%.", "",
              "**This test has no interval, so no size it could see.**" if size is None else
              f"**This test could only see about {num(size, 1, False)}% or more.**", "",
              f"**Result: {top['reads']}**", "", f"Why: {top['why']}.", "", _detail(top),
              f"It speaks for the {share(top['balance']['matched_share'])} of trades that have a twin; the hottest names mostly have none. "
              "`match_bin` in the side rows keeps them. Industry codes that differ most: "
              + _industries(top["balance"], res["group_codes"]) + ".", ""]
    L += [*_years_md(res),
          f"## The other {len(others)} arm × hold cells", "",
          f"Each at {res['level_others']:.3f}% (corrected for {res['n_other_cells']}). An EDGE here never lifts a primary. The two rows of a "
          "watch arm are one fact read from both sides. They speak only for the trades that have a twin.", "",
          table(["arm", "what"], [[a, NAMES[a]] for a in K.ARM]), table(CELL_HEAD, [_cell_line(c) for c in others]),
          "## Does a part of the rule add anything?", "",
          "Difference in net and gross over controls, equal stops (`stop_same`). A \"pass - fail\" row splits the same thinned trades. ND and PT split "
          "the N state bar by bar; a pass-through that stays tight can become an ND signal a bar or two later, so the two lists can hold "
          "one episode twice.", "",
          table(["row", "side", "hold", "trades", "could see %", "net difference % (widest interval)", "gross difference %",
                 "earlier half, net", "reads"], [_family_line(f) for f in res["family_b"]]),
          *_walk_md(res),
          "## Side rows (no verdict word, equal stops, 95% by date, not corrected)", "",
          table(["row", "arm", "hold", "half", "trades", "matched", "net over controls %", "95%", "own net %",
                 "win share", "20-session gap"],
                [[r["row"], r["arm"], r["h"], r["half"], r["trades"], r["matched"], num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"),
                  num(r["AN_mean"]), _share_up(r["win_rate"]), num(r["std_diff"]["ret20"])] for r in res["side_rows"]]),
          "## Date shift (gates nothing)", "",
          "The same names traded 21 to 252 sessions later, forward only. Score = net minus the mean of the same day, price band and "
          "dollar-volume tier. It needs the name to be still listed and liquid then, which favours the shifted dates.", "",
          table(["arm", "hold", "score %", "shifted score %", "beats", "dropped"],
                [[d["arm"], d["h"], num(d.get("score_net")), num(d.get("shifted_net")), share(d["beat_net"], 1),
                  share(d.get("dropped_share"))] for d in res["date_shift"]]),
          "## Limits", "",
          "- Daily bars only. Nothing here tests a 1-minute trigger or a 5-minute confirmation. For those bars the gap limit would be the gap in ranges "
          f"that the same {share(sizing['cutpoints']['zone_share'])} of bars are under, each from its own history: calibrated by frequency, "
          "not tested.",
          "- A stop on daily bars assumes the fill at the stop, or at the open when the bar opens through it; a fast market fills worse.",
          "- No news or earnings dates: a gap on news is in trades and controls alike. No market cap of the day; dividends not counted; one "
          "industry snapshot per name; type lists quarterly.",
          "- A name that stopped printing while the trade was open leaves at its last close, long or short; `vanish_m100` values a long at "
          "-100%.",
          "- The panel stops 2026-12-15. Three earlier studies read it, for other signals.", "",
          "## Counts", "", table(["what", "count"], sorted(res["funnel"].items())),
          "30 random trades of each primary for a check by hand: `hand_check` in results.json; all of them: headline_trades.json. Charts, "
          f"with the 5-bar stop: chart_cases.json, by rule the {K.CHART_CASES} lowest and {K.CHART_CASES} highest net R and {K.CHART_CASES} random trades of "
          "each, failures with winners.", ""]
    return "\n".join(L)


# ── measured.json ───────────────────────────────────────────────────────────────────────────────────────────────
def measured(res, frozen) -> dict:
    """What a view may show, with the sha256 of the files it must be running."""
    files = frozen["files"]
    cell = lambda c: {"arm": c["arm"], "side": c["side"], "h": c["h"], "word": c["word"], "reads": c["reads"], "why": c["why"],         # noqa: E731
                      "trades": c["later"]["trades"], "could_see_pct": c["later"].get("realised_size"),
                      "net_over_controls": ((c["later"].get("XN") or {}).get("date") or {}).get("mean"),
                      "own_net": c["later"].get("net_mean"), "stopped_rate": c["later"].get("stopped_rate"),
                      "r_mean": c["later"].get("r_mean"), "win_share": c["later"].get("win_share"), "needs_r": c["later"].get("needs_r")}
    tops = [c for c in res["cells"] if c["primary"]]
    return {"study": K.STUDY, "frozen_at": frozen["frozen_at"], "span": [K.SPAN_START, K.SPLIT_ENTRY, K.LAST_ENTRY],
            "shas": {**{k: files[f"short_term_cross/{k}"] for k in ENGINE_KEYS}, "formula.py": files["studies/luk_mod/formula.py"],
                     "cutpoints.json": files["cutpoints.json"]},
            "word_line": K.WORD_LINE, "lines": {c["arm"]: f"Measured: {c['reads']}" for c in tops}, "primaries": [cell(c) for c in tops], "cells": [cell(c) for c in res["cells"]]}
