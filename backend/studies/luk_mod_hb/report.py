"""The three texts: sizing.md, lean.md, report.md. Reads finished JSON only and decides nothing."""
from __future__ import annotations

from studies.luk_mod import const as PK
from studies.st_cross import const as B
from studies.st_cross.controls import GATED, SHOWN
from studies.st_cross.report import ci, num, share, table, wide

from . import const as K

LABEL = {r.key: r.label for r in K.HEADLINES}
WHAT = {"B15": f"beta ≥ {K.B15_MIN:g}", "B20": f"beta ≥ {K.B20_MIN:g}", "BT20": f"top {K.TOP_PCT:g}% by beta of the names rated that session",
        "ADR5": f"average daily range ≥ {K.ADR_MIN:g}%"}
ARM_WHAT = {"S": "gap 1% or less and narrowing", "W": "tight on any of the last 5 bars", "N": "gap measured in daily ranges", "D": "gap 1% or less, tight on 3 of 5 bars",
            "ND": "gap in daily ranges, narrowing, tight on 3 of 5 bars: a merge that lasts", "PT": "pass-through: tight on fewer than 3 of 5 bars"}
NOT_COPIED = "; the made-up prices do not copy the range contraction"
NO_LARGER = "**No larger than what this test reads on random prices.**"
SECOND = "(exploratory; second look at seen data)"
TWICE = {"parent": "parent's limits", "ret30": LABEL["H2"]}


def who(key):
    """A headline row never stands without its label."""
    return f"{key} ({LABEL[key]})"


def pm(x, se):
    """A lean and two standard errors of it."""
    return f"{num(x)}% ± {num(None if se is None else K.LEAN_SE * se, 2, False)}%"


def lean_line(result, x, copied) -> str:
    """"Random prices read …", and whether the result is any larger than that. `x` = one line of a cell in lean.json."""
    if not x or x["xn"] is None:
        return "Random prices were not read here."
    text = f"Random prices read {pm(x['xn'], x['xn_se'])} here{'' if copied else NOT_COPIED}."
    inside = result is not None and x["xn_se"] is not None and round(abs(result - x["xn"]) - K.LEAN_SE * x["xn_se"], 9) <= 0
    if inside or (result is not None and abs(result) <= abs(x["xn"])):
        text += " " + NO_LARGER
    return text


def _range(x):
    return f"{num(x['date']['mean'])} ({num(wide(x, 'lo'))} to {num(wide(x, 'hi'))})"


def _wins(x):
    return "n/a" if x["win_share"] is None else f"{share(x['win_share'])} (needs {num(x['needs_r'], 1, False)}R)"


def _pair(x, dp=2):
    return f"{num(x[0], dp, False)} / {num(x[1], dp, False)}"


def _gap(g, text, kind="mean"):
    """Trades, controls, standardised gap, and the mark when it is over the limit."""
    if not g or g["std_diff"] is None:
        return "n/a"
    return f"{num(g['trade_' + kind], 2, False)} / {num(g['control_' + kind], 2, False)} ({num(g['std_diff'])})" + (f" **{text}**" if g["marked"] else "")


def _beta(g):
    return _gap(g, "beta not balanced") if not g or g["std_diff"] is None else \
        f"{_gap(g, 'beta not balanced')}; median {num(g['trade_median'], 2, False)} / {num(g['control_median'], 2, False)}"


def _stop(g):
    return _gap(g, "stop width not balanced")


def _borrow(row):
    return ", before borrow" if row["side"] == "short" else ""


def reads(row, matched) -> str:
    """An exploratory word as it is printed."""
    if row["word"] is None:
        return f"{row['reads']}. Numbers describe {share(matched)} of trades."
    if row["word"] in ("not shown", "too_small"):
        return row["reads"]
    return f"{row['word']} {SECOND}{_borrow(row)}"


def _arm(a):
    return {K.TQ: "TQ", K.TQ20: "TQ20"}.get(a, a)


# ── sizing.md ───────────────────────────────────────────────────────────────────────────────────────────────────
BAL_HEAD = ["cohort", "arm", "match", "hold", "trades", "names", "matched", "one control only", "20-session return", "price", "ADR%", "dollar volume", "last 5 sessions",
            "EMA9 slope", "beta, mean, trade / control (gap); median", "equal stop in % of price, trade / control (gap)"]


def _bal(c):
    return [c["cohort"], _arm(c["arm"]), TWICE[c["match"]], c["h"], c["trades"], c["names"], share(c["matched_share"], 1), share(c["one_control"]),
            *(num(c["std_diff"][k]) for k in SHOWN), _beta(c["beta"]), _stop(c["stop_pct"])]


def _cohort_tables(f) -> list:
    rows = [[c, WHAT[c], h, x["name_days"], share(x["share"], 1), num(x["names_a_day"], 0, False), share(f["jump252"][h][c], 1)]
            for c in K.COHORTS for h, x in ((h, f["sizes"][h][c]) for h in ("earlier", "later"))]
    over = [[h, a, *(share(f["overlap"][h][a][b]) for b in K.COHORTS)] for h in ("earlier", "later") for a in K.COHORTS]
    cut = [[y, *(num(v, 2, False) for v in x)] for y, x in [*f["top_cut"].items(), *sorted(f["top_cut_by_year"].items())]]
    return [table(["cohort", "rule at the close of the signal day", "half", "name-days", "of all name-days", "names a day, median",
                   "with a one-day move to double or more, or half or less, behind the beta"], rows),
            f"Names rated a day, median: {num(f['rated_a_day']['earlier'], 0, False)} earlier, {num(f['rated_a_day']['later'], 0, False)} later. Name-days with no beta: {f['unrated']}. "
            "The big one-day moves are counted, not filtered: the app does not filter them.", "",
            "Overlap: the share of the row's name-days that are also in the column's cohort. The four are not four independent looks.", "",
            table(["half", "cohort", *K.COHORTS], over), "The beta a name needed to be in the top 20%, by entry day:", "", table(["when", "lowest", "median", "highest"], cut)]


def _shape_rows(real, reached=None):
    names = {"b15": "name-days with beta ≥ 1.5, %", "b20": "name-days with beta ≥ 2, %", "adr5": "name-days with ADR ≥ 5%, %", "stop_b15": "median equal stop, B15 name-days, % of price",
             "range_gap": "14-bar range over ADR%, trades against controls, SD", "stop_gap": "equal stop in % of price, trades against controls, SD"}
    return [[t, num(K.SHAPE_REAL[k], 2, False), num(real[k], 2, False)] + ([num(reached[k], 2, False)] if reached else []) for k, t in names.items()]


def sizing_md(s) -> str:
    smoke = f" SMOKE: every {s['stride']}th name; counts are not the study's." if s["stride"] else ""
    L = [f"# LUK-MODIFIED on high-beta stocks: sizes before any outcome{smoke}", "", "Counts only. No forward return is read by this stage.", "",
         "**Signals equal the parent's saved table, column by column.**" if s["same_as_parent"] else "**Not compared with the parent's saved table: this is a smoke.**", "",
         "## The two headline rows", ""]
    rows = []
    for key, x in s["headlines"].items():
        ok = x["matched_share"] is not None and x["matched_share"] >= B.MATCHED_MIN
        rows.append([who(key), x["trades"], x["names"], share(x["matched_share"], 1), share(x["one_control"]), num(x["could_see"], 2, False), _beta(x["beta"]), _stop(x["stop_pct"]),
                     "; ".join(f"{k} {share(v)}" for k, v in x["robust_matched"].items()), "yes" if ok and not x["no_word"] else "**no**: " + "; ".join(x["no_word"])])
    L += [table(["row", "trades", "names", "matched", "one control only", "could see, %", "beta", "equal stop, % of price", "matched under each row", "word possible?"], rows),
          f"{K.BASE}, B15, {K.HEAD_H} sessions, later half, each at {s['level_headline']}%. \"Could see\" uses the insider study's spread and the controls each trade really has.", "",
          "## Against the planning counts", ""]
    rows = []
    for c, want in K.PLAN.items():
        n, x = s["signals"][c][K.BASE], next(x for x in s["cells"] if (x["cohort"], x["arm"], x["match"], x["h"], x["half"]) == (c, K.BASE, "parent", K.HEAD_H, "later"))
        have = (n["earlier"], n["later"], x["trades"])
        rows.append([c, *have, " / ".join(str(v) for v in want[:3]), "" if s["stride"] else ("same" if have == want[:3] else "**DIFFERENT**"), share(x["matched_share"], 1), share(want[3], 1)])
    L += [table(["cohort", "signals earlier", "later", "later, thinned", "planned", "check", "matched", "planned"], rows),
          "## Cohorts", "", *_cohort_tables(s["cohorts"]),
          "## What the made-up market must look like", "", table(["figure, later half", "critic's count", "this count"], _shape_rows(s["shape"])),
          "## Market regime, sessions", "", table(["half", "SPY over its 200-session average on the signal day", "at or under", "not known"],
                                                  [[h, x["over"], x["under"], x["unknown"]] for h, x in s["regime"].items()]),
          "## Every cell: coverage and balance", "",
          f"Standardised gaps, trades minus the mean of their controls. Any of the first four ({', '.join(GATED)}) over {B.BALANCE_MAX}, or under two thirds matched: no word. Beta and stop width over "
          f"{K.MARK_MAX} are marked and keep the word. {s['n_other_cells']} cells besides the headline rows, each at {s['level_others']:.3f}%.", ""]
    for half in ("later", "earlier"):
        L += [f"### {half.capitalize()} half", "", table(BAL_HEAD + ["could see, %", "word possible?"],
              [_bal(c) + [num(c["could_see"], 2, False), "no: " + "; ".join(c["no_word"]) if c["no_word"] else "yes"] for c in s["cells"] if c["half"] == half])]
    return "\n".join([*L, "## Funnel", "", table(["what", "count"], sorted(s["funnel"].items())), f"Seconds: {s['seconds']}."]) + "\n"


# ── lean.md ─────────────────────────────────────────────────────────────────────────────────────────────────────
LINES = (("stop_same", "equal stops"), ("hold", "no stop"), ("stop", "the 5-bar stop"))


def _lean_head(x) -> list:
    rows = [[who(k), f"{r['count']} of {len(x['seeds'])}", "**yes: no word**" if r["no_word"] else "no", *(pm(r["lines"][q]["xn"], r["lines"][q]["xn_se"]) for q, _ in LINES),
             pm(r["xg"], r["xg_se"])] for k, r in x["rows"].items()]
    return [table(["row", "worlds that gave a word", "takes the word away?", *(f"net over controls, {t}" for _, t in LINES), "gross over controls, equal stops"], rows),
            f"Mean ± two standard errors over the worlds. LEAD, EDGE and INVERTED all count; {K.LEAN_NO_WORD} or more take the word of that row away, and the freeze goes ahead.", "",
            table(["figure", "critic's count", "real, from `size`", "made-up, mean of the worlds"], _shape_rows(x["shape"]["real"], x["shape"]["reached"])),
            "The made-up prices copy the range contraction." if x["contraction_copied"] else "**The made-up prices do not copy the range contraction.**", ""]


def lean_md(x) -> str:
    cells = [[c["cohort"], _arm(c["arm"]) if c["arm"] != "TQ_adds" else "TQ pass - fail", c["h"], *(pm(c["lines"][q]["xn"], c["lines"][q]["xn_se"]) if q in c["lines"] else "" for q, _ in LINES),
              pm(c["lines"]["stop_same"]["xg"], c["lines"]["stop_same"]["xg_se"])] for c in x["cells"]]
    return "\n".join(["# What this test reads on random prices", "", f"{len(x['seeds'])} made-up markets with no signal in them, seeds {x['seeds'][0]} to {x['seeds'][-1]}. Run once; it is not "
                      "run again with other seeds. Not a number to subtract.", "", *_lean_head(x), "## Every cell, net over controls, both halves", "",
                      table(["cohort", "arm", "hold", *(t for _, t in LINES), "gross, equal stops"], cells)])


# ── report.md ───────────────────────────────────────────────────────────────────────────────────────────────────
def _said(x) -> str:
    """One row's part of the headline sentence."""
    if x["word"] is None:
        return ("no word: the test leans in this cohort" if x["held"]["lean"] and not x["held"]["coverage"] else "no word") + f" ({share(x['balance']['matched_share'])} matched)"
    return x["word"]


def headline_sentence(res) -> str:
    part = {"H1": "With Ajay's limits: ", "H2": "With the relaxed match: "}
    return " ".join(f"{part[k]}{_said(res['headlines'][k])}." for k in order(res))


def order(res) -> list:
    return [res["primary_row"]] + [k for k in LABEL if k != res["primary_row"]]


def _beside(name, x):
    return [name, x["trades"], x["matched"], num(x["XN"]["mean"]), ci(x["XN"], "lo95", "hi95"), num(x["net_mean"]), num(x["r_mean"]), share(x["stopped_rate"]), share(x["ctrl_stopped_rate"])]


def _three(x):
    return [num(x["date"]["mean"]), *(ci(x[q]) for q in ("date", "block", "name"))]


OVER = (("XN", "net over controls"), ("XG", "gross over controls"), ("AN", "own net, all trades"))


def _headline(x, copied, primary) -> list:
    b, m, low = x["later"], x["more"], x["stress"]
    title = f"### {who(x['key'])}" + (": the primary" if primary else "")
    if not b["trades"]:
        return [title, "", "No trades.", ""]
    size = b.get("realised_size")
    L = [title, "", "**This test has no interval, so no size it could see.**" if size is None else f"**This test could only see about {num(size, 1, False)}% a trade or more.**", "",
         f"**Result: {x['reads'] if x['word'] else 'no word'}**", "", f"Why: {x['why']}.", "", lean_line(b["XN"]["date"]["mean"], x["lean"]["stop_same"], copied)
         + f" {x['lean_words']['count']} of {len(x['lean_words']['words'])} random worlds gave this row a word.", ""]
    if x["word"] is None:
        L += [f"Numbers describe {share(x['balance']['matched_share'])} of trades.", ""]
    L += [table([f"two-sided {b['level']:g}%", "mean %", "by date", "by block", "by name"], [[t, *_three(b[k])] for k, t in OVER]),
          table([f"no word: two-sided {x['at_98_75']['level']:g}%, the level if the four LUK-MODIFIED headline tests shared one 5%", "mean %", "by date", "by block", "by name"],
                [[t, *_three(x["at_98_75"][k])] for k, t in OVER]),
          table(["what", "value"], [
              ["trades / names / dates / blocks", f"{b['trades']} / {b['names']} / {b['dates']} / {b['blocks']}"],
              ["matched; of these with one control only", f"{share(x['balance']['matched_share'], 1)}; {share(m['one_control'])}"],
              ["win share, and the average win it needs to break even", _wins(b)], ["mean win R / mean loss R", f"{num(b['win_r'])} / {num(b['loss_r'])}"],
              ["R net, mean / median", f"{num(b['r_mean'])} / {num(b['r_median'])}"],
              ["mean R, 95% by date; by block", f"{ci(b['R'], 'lo95', 'hi95')}; {ci(m['R_block'], 'lo95', 'hi95')}"],
              ["stopped out, trades / controls", f"{share(b['stopped_rate'])} / {share(b['ctrl_stopped_rate'])}"],
              ["own net of matched trades / their controls' own net", f"{num(m['own_net_matched'])}% / {num(m['control_net'])}%"],
              ["own net of the trades with no control", f"{num(m['own_net_unmatched'])}% ({m['unmatched']} trades)"],
              ["downside while open, median / 90th percentile", f"{_pair(m['down_pct'])}%; {_pair(m['down_r'])}R"],
              ["stop distance in % of price, median, trades / controls (gap of the means)", _gap(m["stop_pct"], "stop width not balanced", "median")],
              ["beta, mean, trades / controls (gap); median", _beta(m["beta"])],
              ["earlier half: net over controls / own net", f"{num(x['earlier']['XN'])}% / {num(x['earlier']['AN'])}%"],
              ["1%-trimmed net over controls; name halves", f"{num(b['xn_trim'])}%; {num(b['halves_xn'][0])}% / {num(b['halves_xn'][1])}%"],
              ["beats random same-day sets, net / gross", f"{share(x['placebo']['beat_net'], 1)} / {share(x['placebo']['beat_gross'], 1)}"],
              ["flagged jump / no stop distance / no entry bar / inside an open hold", f"{b['flagged']} / {b['no_stop']} / {b['no_entry']} / {b['overlap_skipped']}"]]),
          "The \"own net\" leg of EDGE is read over all trades; net over controls over matched trades only.", "", "Matched trades beside unmatched trades:", "",
          table(["", "trades", "own net %", "95% by date", "95% by block", "win share", "mean win R / loss R", "stopped out", "beta", "ADR%", "stop % of price"],
                [[k, s["trades"], num(s["AN"]["date"]["mean"]), *(ci(s["AN"][q], "lo95", "hi95") for q in ("date", "block")), _wins(s), f"{num(s['win_r'])} / {num(s['loss_r'])}",
                  share(s["stopped_rate"]), *(num(s[q], 2, False) for q in ("beta", "adr_pct", "stop_pct"))] for k, s in x["split"].items()]),
          "Robust rows, each on this row's own match. `above` = the control already has its EMA9 over its EMA21; `ge20m` = $20M a day or more; `no_fin` = no banks or funds; `hold` = no stop; `vanish_m100` = a "
          "name that vanished counts as −100%:", "",
          table(["row", "trades with a control", "net over controls %", "95% by date", "keeps the sign"],
                [[k, r["n"], num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"), "yes" if r["keeps_sign"] else ("no" if r["testable"] else "not testable")] for k, r in x["robust"]["rows"].items()])]
    own, worst = x["lean"]["stop"], low["worst_same"]
    L += ["Beside it, no word:", "",
          table(["line", "trades", "matched", "net over controls %", "95% by date", "own net %", "mean net R", "stopped out", "controls stopped out"], [
              _beside("no stop", x["hold_line"]), _beside("the 5-bar stop", x["own_stop"]), _beside("worst fill, equal stops: a stopped trade or control leaves at that bar's low", worst),
              _beside("worst fill, the 5-bar stop (`stop_low`)", low["worst_own"])]),
          f"The 5-bar stop is a description with no word; on random prices this row reads {pm(own['xn'], own['xn_se'])}.", "",
          "`stop_low` is not an edge: the parent's audit read about +0.25% on that row on random prices, because the controls' nearer stops are hit more often. With equal stops the worst fill "
          f"here is {num(worst['XN']['mean'])}% over controls, and the trades themselves make {num(worst['net_mean'])}%.", "",
          f"Stress costs (the entry side doubled), own net: {num(low['costs_net'])}%.", "",
          table(["side row", "trades", "matched", "net over controls %", "95% by date", "own net %", "20-session gap"],
                [[r["row"], r["trades"], r["matched"], num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"), num(r["AN_mean"]), num(r["std_diff"]["ret20"])] for r in x["side_rows"]])]
    five = next(r for r in x["side_rows"] if r["row"] == "match5")
    d = x["date_shift"]
    return L + [f"`match5` keeps {share(five['matched'] / five['trades'] if five['trades'] else None)} of these trades, so it cannot settle anything. Date shift, gates nothing: score {num(d.get('score_net'))}%, "
                f"shifted {num(d.get('shifted_net'))}%, beats {share(d['beat_net'], 1)} of the shifts.", ""]


CELL_HEAD = ["cohort", "arm", "side", "hold", "trades / names / dates / blocks", "matched; one control only", "could see %", "net over controls % (widest interval)", "gross over controls %",
             "own net %", "controls' own net %", "own net, no control %", "win share", "mean win R / loss R", "R net, mean / median", "stopped out: trade / control",
             "downside %, median / 90th", "downside R", "stop % of price, median, trade / control (gap)", "beta, mean, trade / control (gap); median", "no stop: net over controls %", "earlier half",
             "reads", "random prices", "5-bar stop, no word: net over controls %; on random prices"]


def _cell(c, copied):
    b, m = c["later"], c["more"]
    head = [c["cohort"], _arm(c["arm"]), c["side"] + _borrow(c), c["h"]]
    if not b["trades"]:
        return head + ["0"] + ["n/a"] * (len(CELL_HEAD) - 7) + [c["reads"], "n/a"]
    lean = c["lean"] or {}
    own = lean.get("stop") or {"xn": None, "xn_se": None}
    return head + [f"{b['trades']} / {b['names']} / {b['dates']} / {b['blocks']}", f"{share(c['balance']['matched_share'])}; {share(m['one_control'])}", num(b.get("realised_size"), 2, False),
                   _range(b["XN"]), _range(b["XG"]), _range(b["AN"]), num(m["control_net"]), num(m["own_net_unmatched"]), _wins(b), f"{num(b['win_r'])} / {num(b['loss_r'])}",
                   f"{num(b['r_mean'])} / {num(b['r_median'])}", f"{share(b['stopped_rate'])} / {share(b['ctrl_stopped_rate'])}", _pair(m["down_pct"]), _pair(m["down_r"]),
                   _gap(m["stop_pct"], "stop width not balanced", "median"), _beta(m["beta"]), num(c["hold_line"]["XN"]["mean"]), num(c["earlier"]["XN"]),
                   c["reads_as"], lean_line(b["XN"]["date"]["mean"], lean.get("stop_same"), copied), f"{num(c['own_stop']['XN']['mean'])}; {pm(own['xn'], own['xn_se'])}"]


def _adds(a, copied):
    d = a["later"]
    n = f"{d['a']['trades']} / {d['b']['trades']}"
    both = min((d[q]["matched"] / d[q]["trades"] for q in ("a", "b") if d[q]["trades"]), default=None)
    if d["XN"]["diff"] is None or "date" not in d["XN"]:
        return [a["cohort"], a["h"], n, "n/a", "n/a", "n/a", "n/a", reads(a, both), "n/a"]
    q = {s: {k: d[s][k] for k in ("date", "block", "name")} for s in ("XN", "XG")}
    return [a["cohort"], a["h"], n, num(d.get("realised_size"), 2, False), *(f"{num(d[s]['diff'])} ({num(wide(q[s], 'lo'))} to {num(wide(q[s], 'hi'))})" for s in ("XN", "XG")),
            num(a["earlier"]["XN"]["diff"]), reads(a, both), lean_line(d["XN"]["diff"], (a["lean"] or {}).get("stop_same"), copied)]


SLICE = ["trades", "matched", "stopped out", "win share", "mean win R / loss R", "mean net R", "95% by date", "own net %", "controls' own net %", "net over controls %", "95% by date"]


def _slice(r):
    return [r["trades"], r["matched"], share(r["stopped_rate"]), _wins(r), f"{num(r['win_r'])} / {num(r['loss_r'])}", num(r["r_mean"]), ci(r["R"], "lo95", "hi95"), num(r["net_mean"]),
            num(r["control_net"]), num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95")]


def _groups(rows):
    """The slices of one list of trades side by side, in the order they were written."""
    out = {}
    for r in rows:
        out.setdefault((r["cohort"], r["arm"], r["match"], r["side"]), []).append(r)
    return out.items()


def _slice_title(key):
    c, arm, match, side = key
    return f"### {c}, {_arm(arm)}, {TWICE[match]}" + (", before borrow" if side == "short" else "")


def _years(res) -> list:
    L = ["## Year by year (no word)", "", f"Entry year, {K.HEAD_H} sessions, equal stops. Intervals are by date only; blocks would be 2 to 3 times wider. No signal exists before 2018. \"Cut points were "
         "learned here\" is not evidence: those years set the limits.", ""]
    note = {"yes": "cut points were learned here", "in part": f"cut points were learned here up to {PK.SPLIT_ENTRY}", "no": ""}
    for key, rows in _groups(res["years"]):
        L += [_slice_title(key), "", table(["year", *SLICE, ""], [[r["slice"], *_slice(r), note[r["learned_here"]]] for r in rows])]
    return L


def _regimes(res) -> list:
    L = ["## Market regime (no word)", "", f"SPY's close on the signal day over, or at or under, its own {K.REGIME_BARS}-session average through that day. {K.HEAD_H} sessions, equal stops. The halves are "
         f"never joined. A block interval needs {B.V.MIN_CLUSTERS} blocks.", ""]
    for key, rows in _groups(res["regimes"]):
        L += [_slice_title(key), "", table(["half", "SPY", *SLICE, "blocks", "95% by block"], [[r["half"], r["slice"], *_slice(r), r["blocks"], ci(r["XN_block"], "lo95", "hi95")] for r in rows])]
    return L


def report_md(res, sizing, lean, frozen, deviations) -> str:
    copied, heads = lean["contraction_copied"], res["headlines"]
    cells = [{**c, "reads_as": reads(c, c["balance"]["matched_share"])} for c in res["cells"]]
    first = order(res)
    plain = next(iter(heads.values()))
    ret5 = heads["H1"]["balance"]["std_diff"]["ret5"]
    at10 = [c for c in cells if c["h"] == K.HEAD_H and c["arm"] in (K.BASE, K.TQ)]
    L = ["# LUK-MODIFIED on high-beta stocks: what the backtest shows", "", f"**{headline_sentence(res)}**", "",
         f"The primary is {who(first[0])}. Ajay could swap it until the freeze by one line in prereg.md; both rows are worked out in full either way. Two agreeing rows are one fact seen twice: the trades are the same.", "",
         "Research only; outside Gajjala's and Luk's own methods. Not advice, not an alert, not a rank. Nothing here changes a gate.", "",
         "## What was already seen", "", f"- The parent's result, every arm, is known: not shown. Its two headline arms made {K.PARENT_SEEN}. This is a second look at a part of the same trades, after a null.",
         "- The parent had also shown that looser matching moves this arm down: its `match_bin` row, 99% matched, read −0.09% (−0.18 to −0.01), and its trades with no matched name made −1.45%.",
         "- The 0.30 SD of the relaxed match was chosen on counts, by someone who had seen these figures. No outcome inside a beta cohort had been read.",
         "- These are the third and fourth headline tests of LUK-MODIFIED on this panel. \"Out-of-sample\" means the cut points only.",
         f"- {res['n_other_cells']} other cells share another 5%, each at {res['level_others']:.3f}%. With the headline rows, the chance that something here clears zero by luck is up to about 10%.", "",
         f"Entry the next open; exit at the stop, or at the close {' / '.join(str(h) for h in PK.HORIZONS)} sessions later. Every word is read with equal stops, in each name's own daily ranges. Read on entries "
         f"{PK.SPLIT_ENTRY} to {PK.LAST_ENTRY}; cut points, the parent's, from {PK.SPAN_START} to the day before. Frozen {frozen['frozen_at']}. `lean` was started {frozen['lean_starts']} times.", "",
         "## Changes after a freeze", "", *(deviations or ["None."]), ""]
    if frozen.get("earlier"):
        L += [f"Earlier freezes: {', '.join(f['frozen_at'] for f in frozen['earlier'])}.", ""]
    if frozen.get("outcomes_seen"):
        L += ["**Results already existed when this freeze was made: outcomes had been seen.**", ""]
    L += ["## The cohorts, and are the controls like the trades? (read before any result)", "", *_cohort_tables(res["cohorts"]),
          f"Standardised gaps, later half. Any of the first four ({', '.join(GATED)}) over {B.BALANCE_MAX}, or under two thirds matched: no word. Beta and stop width over {K.MARK_MAX} are marked; a mark does not remove a word.", "",
          table(BAL_HEAD + ["word possible?"], [_bal({**c["balance"], "cohort": c["cohort"], "arm": c["arm"], "match": c["match"], "h": c["h"], "names": c["later"]["names"], **{k: c["more"][k] for k in ("one_control", "beta", "stop_pct")}})
                                                + ["no: " + "; ".join(c["balance"]["no_word"]) if c["balance"]["no_word"] else "yes"] for c in [heads[k] for k in first] + cells]),
          f"Trades rose more than their controls over the last 5 days ({num(ret5)} SD); not gated, as in the parent.", "",
          "## The two headline rows", "", f"{K.BASE}, cohort B15 ({WHAT['B15']}), {K.HEAD_H} sessions, equal stops, next-open entry, net of costs, against names of the same cohort on the same morning. Each at {res['level_headline']}%.", "",
          table(["", *(who(k) for k in first)], [
              ["could see, % a trade", *(num(heads[k]["later"].get("realised_size"), 2, False) for k in first)], ["word", *(heads[k]["word"] or "no word" for k in first)],
              ["matched", *(share(heads[k]["balance"]["matched_share"], 1) for k in first)],
              ["net over controls % (widest interval)", *(_range(heads[k]["later"]["XN"]) if heads[k]["later"]["trades"] else "n/a" for k in first)],
              ["own net %", *(num(heads[k]["later"].get("net_mean")) for k in first)], ["stopped out", *(share(heads[k]["later"].get("stopped_rate")) for k in first)]]),
          "Own net, R, win share and stop-outs are the same in both rows, because the trades are the same. Only the figures over controls differ.", ""]
    for k in first:
        L += _headline(heads[k], copied, k == first[0])
    L += ["## Random prices", "", *_lean_head(lean), "## The four cohorts side by side", "",
          f"{K.BASE} and TQ at {K.HEAD_H} sessions, parent's limits, beside the parent's known figure for all names: {K.PARENT_SEEN}. This does not test \"high beta beats the rest\". BT20 and B15 are mostly the same names in the "
          "later half: two agreeing rows are one fact. TQ = close over the EMA50 and the 9, 21 and 50 EMA each over its own value 5 bars earlier; its controls are not asked to be in an uptrend, so a gain may be the trend and not the merge.", "",
          table(CELL_HEAD, [_cell({**heads["H1"], "reads_as": f"{who('H1')}: {heads['H1']['reads'] if heads['H1']['word'] else heads['H1']['why']}"}, copied)] + [_cell(c, copied) for c in at10]), "### Does TQ add?", "",
          f"TQ pass minus fail inside the same thinned {K.BASE} trades.", "",
          table(["cohort", "hold", "trades, pass / fail", "could see %", "net difference % (widest interval)", "gross difference %", "earlier half, net", "reads", "random prices"], [_adds(a, copied) for a in res["tq_adds"]]),
          "### TQ in B15 with the relaxed match (side row, no word)", "",
          table(["row", "trades", "matched", "net over controls %", "95% by date", "own net %"],
                [[f"{_arm(r['arm'])}, {TWICE[r['match']]}", r["trades"], r["matched"], num(r["XN"]["mean"]), ci(r["XN"], "lo95", "hi95"), num(r["AN_mean"])] for r in res["side_rows"]]),
          "### TQ20: the EMA50 over its value 20 bars earlier (no word)", "", *_tq20(res["tq20"]),
          "## The other arms", "", f"Each at {res['level_others']:.3f}%. None can lift a headline row; an exploratory word is a reason for a new test on new data, nothing more. Short rows are before borrow and LEAD at most.", "",
          table(["arm", "what"], [[a, f"{ARM_WHAT[a.split('_')[0]]}, confirmed {'up' if 'bull' in a else 'down'} turn"] for a in K.ARMS]),
          table(CELL_HEAD, [_cell(c, copied) for c in cells if c not in at10]), *_years(res), *_regimes(res),
          "## Chart cases", "", f"By rule, from all later-half {K.BASE} trades in B15 at {K.HEAD_H} sessions, matched or not, the same list for both rows: the {PK.CHART_CASES} lowest and {PK.CHART_CASES} highest net R and {PK.CHART_CASES} "
          f"random ones, losers with winners. A trade can be a case only if both its stops are at least {K.MIN_STOP_ATR} daily ranges, over {100 * K.FLOOR_USD:g} cents and at least {K.FLOOR_PCT}% of price from the entry: "
          f"{res['floor']['kept']} kept, {res['floor']['left_out']} left out. No table above drops a trade for it. The 30 random are the picture of the rule; the extremes are not. Check each overnight gap in the 30 lowest "
          "for a spin-off or cash deal before showing them.", "",
          "## Limits", "", "- Daily bars only. A stop is assumed filled at the stop, or at the open when the bar opens through it.",
          "- Beta is measured on the past year; over the next 10 sessions it can be quite different.",
          "- Prices as printed, dividends not counted, type lists quarterly, one industry snapshot per name. The panel stops 2026-12-15.",
          f"- It speaks for trades with a similar high-beta name that morning: {share(heads['H1']['balance']['matched_share'])} in {who('H1')}, {share(heads['H2']['balance']['matched_share'])} in {who('H2')}. The most extreme names mostly have none.",
          f"- An effect under about {num(plain['later'].get('realised_size'), 1, False)}% a trade would most likely be missed.", "",
          "## Future research, not run and not an assumed edge", "", "- Sector confluence (the name's industry turning with it) and support confluence (the merge sitting on a support zone). No rule was defined and none was tried.",
          "- High beta against the rest of the market; intraday triggers; borrow cost; earnings and news dates.", "",
          "## Counts", "", table(["what", "count"], sorted(res["funnel"].items())),
          "30 random headline trades with both control sets: `hand_check` in results.json; all of them: headline_trades.json; charts: chart_cases.json.", ""]
    return "\n".join(L)


def _tq20(x) -> list:
    c = x["counts"]
    if not x["run"]:
        return [f"Not run: {c['matched']} matched trades, {c['names']} names, {c['dates']} dates, {c['blocks']} blocks; it needs 30, 30, 20 and 20.", ""]
    return [table(["line", "trades", "matched", "net over controls %", "95% by date", "own net %", "mean net R", "stopped out", "controls stopped out"], [_beside("TQ20, B15, 10 sessions, parent's limits", x["row"])]),
            "A sensitivity. It never replaces TQ or a headline row.", ""]
