"""What is counted on a cohort's trades beyond the parent's own cell (prereg §5-§9). The arithmetic is the parent's, called. `outcomes`
and `verdict` are loaded inside functions only, so that `size` can use the counts here without them.
"""
from __future__ import annotations

import copy
import math

import numpy as np

from short_term_cross import vendor as V
from studies.luk_mod import const as PK
from studies.luk_mod import events as EV
from studies.luk_mod import run as R
from studies.luk_mod import stats as PS
from studies.st_cross import const as B
from studies.st_cross import run as BR
from studies.st_cross import stats as BS

from . import cohort as CO
from . import const as K

mean = BS._mean


# ── counts, no outcome ──────────────────────────────────────────────────────────────────────────────────────────
def equal_stop_pct(pool, cuts, side) -> np.ndarray:
    """The equal stop in % of price, read from the signal close: known before the entry."""
    with np.errstate(all="ignore"):
        return 100.0 * cuts["stop_k"][PK.SIDE_NAME[side]] * pool["atr"].astype(np.float64) / pool["px"].astype(np.float64)


def range_over_adr(pool) -> np.ndarray:
    """The 14-bar range in % of price over the 20-bar ADR%: under 1 when the range has just shrunk."""
    with np.errstate(all="ignore"):
        return 100.0 * pool["atr"].astype(np.float64) / pool["px"].astype(np.float64) / np.exp(pool["ladr"].astype(np.float64))


def shape_figures(bk, of, vw, tab, cuts) -> dict:
    """The six figures of SHAPE_REAL, later half. `vw` = the B15 view, `tab` = its BASE controls under the parent's limits."""
    later = bk.pool["t"].astype(np.int64) + 1 >= bk.split
    rows = vw.sig[K.BASE]["row"]
    at = BR._halves(vw, rows, K.HEAD_H)["later"]["at"]
    wide = equal_stop_pct(bk.pool, cuts, PK.LONG)[later & of["B15"]]
    return {"b15": 100.0 * mean(of["B15"][later]), "b20": 100.0 * mean(of["B20"][later]), "adr5": 100.0 * mean(of["ADR5"][later]),
            "stop_b15": float(np.nanmedian(wide)) if wide.size else None,
            "range_gap": CO.gap(range_over_adr(vw.pool), rows[at], tab[at])["std_diff"],
            "stop_gap": CO.gap(equal_stop_pct(vw.pool, cuts, PK.LONG), rows[at], tab[at])["std_diff"]}


def detectable(n_matched, ctrl, level, h):
    """What a cell could see, 8 times in 10, with the controls it really has: k = 1 / the mean of 1 / controls over matched trades."""
    n = (np.asarray(ctrl) >= 0).sum(axis=1)
    n = n[n > 0]
    return BS.mde(n_matched, B.INSIDER_SD[h], level, k=1.0 / float(np.mean(1.0 / n))) if n.size else None


def one_control(ctrl):
    """The share of matched trades with a single control."""
    n = (np.asarray(ctrl) >= 0).sum(axis=1)
    return mean(n[n > 0] == 1)


# ── outcome tables ──────────────────────────────────────────────────────────────────────────────────────────────
def cut_tables(tables, rows) -> dict:
    """The full outcome tables cut to a view's rows."""
    return {line: {f: x[rows] for f, x in t.items()} for line, t in tables.items()}


def worst_same(market, h, side, same) -> dict:
    """The stress row of the equal stop: the exits of `stop_same`, but a stopped trade or control leaves at that bar's low (long) or
    high (short). The parent's rule does it, handed the equal stop in the place of the 5-bar stop."""
    from studies.luk_mod import outcomes as O
    bk, pool, k_same = market.bk, market.bk.pool, market.cuts["stop_k"][PK.SIDE_NAME[side]]
    P = pool["m"].size
    out = {f: (np.full(P, np.nan, dtype=np.float32) if f in O.FIELDS else np.zeros(P, dtype=np.int8 if f == "held" else bool))
           for f in O.FIELDS + O.FLAGS + ("held",)}
    for t in range(bk.t0, bk.t1 + 1):
        a, z = int(bk.day_at[t]), int(bk.day_at[t + 1])
        if a == z:
            continue
        idx, j, atr = pool["m"][a:z], t + 1, pool["atr"][a:z].astype(np.float64)
        at = market.table.rows(idx)
        turn = market.table.fac[at, j] / market.table.fac[at, t]
        entry = np.asarray(market.panel["o"][idx, j], dtype=np.float64)
        got = O.hold_day(market.panel, idx, j, h, market.table, market.last, PK.RULES, side=side, stop5=entry * turn - side * k_same * atr,
                         atr=atr, k_same=k_same, lines=(PK.WORST_LINE,))[PK.WORST_LINE]
        ok = got["ok"] & same["ok"][a:z]
        for f, x in out.items():
            x[a:z][ok] = got[f][ok]
    out["no_stop"] = same["no_stop"].copy()
    return out


def let_go(bk, vws):
    """Once the controls are picked, the outcome tables need four columns of the full table and nobody needs the signal matrix."""
    bk.pool, bk.own = {k: bk.pool[k] for k in ("m", "atr", "lo5", "hi5")}, None
    for vw in vws.values():
        vw.own = None


def loaded(market, vws, cxs, *, stress):
    """(h, side) after (h, side), with the full tables computed once and every context standing on its cohort's cut of them. Only one
    hold and side is in memory. `stress` = also the worst fill of the equal stop, where the headline rows stand."""
    for h in PK.HORIZONS:
        for side in (PK.LONG, PK.SHORT):
            every = [cx for group in cxs.values() for cx in group.values()]
            for cx in every:
                cx.load(h, side, {})
            full = market.tables(h, side)
            if stress and (h, side) == (K.HEAD_H, PK.ARM[K.BASE].side):
                full[K.WORST_SAME] = worst_same(market, h, side, full[PK.WORD_LINE])
            for c, vw in vws.items():
                cut = cut_tables(full, vw.rows)
                for cx in cxs[c].values():
                    cx.load(h, side, cut)
            del full
            yield h, side


def tq_context(cx, flag) -> PS.Context:
    """`cx` with only the BASE signals whose flag is YES, and their controls. Filter first, then thin. Made again after each load."""
    out, rows = copy.copy(cx), cx.sig[K.BASE]["row"]
    keep = flag[rows] == EV.YES
    out.sig = {**cx.sig, K.BASE: {**cx.sig[K.BASE], "row": rows[keep]}}
    out.ctrl = {**cx.ctrl, K.BASE: {r: x[keep] for r, x in cx.ctrl[K.BASE].items()}}
    return out


# ── the columns beside a cell ───────────────────────────────────────────────────────────────────────────────────
def _down(T) -> dict:
    """Downside while open, median and 90th percentile, in % and in R."""
    far = np.maximum(-T["mae"], 0.0)
    got = {}
    for name, x in (("down_pct", far), ("down_r", far / T["risk"])):
        x = x[np.isfinite(x)]
        got[name] = [float(np.percentile(x, p)) for p in (50, 90)] if x.size else [None, None]
    return got


def more(cx, T) -> dict:
    """What prereg §8 asks of every cell and the parent's cell lacks. `cx` stands on the line of the word. A mark is printed beside a
    row; it never removes a word."""
    hit = np.isfinite(T["XN"])
    beta, stop = (CO.gap(x, T["row"], T["ctrl"]) for x in (cx.pool["beta"], cx.out[cx.h]["risk"]))
    marks = [text for g, text in ((beta, "beta not balanced"), (stop, "stop width not balanced")) if g["marked"]]
    return {"own_net_matched": mean(T["AN"][hit]), "control_net": mean(T["AN"][hit] - T["XN"][hit]), "own_net_unmatched": mean(T["AN"][~hit]),
            "unmatched": int((~hit).sum()), "one_control": one_control(T["ctrl"]), **_down(T), "beta": beta, "stop_pct": stop, "marks": marks,
            "R_block": cx.boot([T["R"]], BS.clusters(cx, T, "block"), B.CI_PCT)[0]}


def matched_beside_unmatched(cx, T) -> dict:
    """H1 and H2 only: the trades with a control beside the trades with none."""
    hit, risk = np.isfinite(T["XN"]), T["risk"]
    out = {}
    for name, at in (("matched", hit), ("unmatched", ~hit)):
        S = PS.subset(T, at)
        by = {q: cx.boot([S["AN"]], BS.clusters(cx, S, q), B.CI_PCT)[0] for q in ("date", "block")}
        out[name] = {"trades": int(at.sum()), "AN": by, **PS.win_loss(S["R"]), "stopped_rate": mean(S["stopped"]),
                     "beta": mean(cx.pool["beta"][S["row"]]), "adr_pct": mean(cx.pool["adr_pct"][S["row"]]), "stop_pct": mean(risk[at])}
    return out


def headline_word(cell, held, lean) -> tuple:
    """(word or None, why) of H1 or H2. First what the freeze already said of the row, then the parent's word with its own gates, then
    the lean leg: EDGE and LEAD also need the widest lower bound of net over controls above the lean + LEAN_SE standard errors."""
    from studies.luk_mod import verdict as W
    reasons = [held[k] for k in ("coverage", "lean") if held.get(k)]
    if reasons:
        return None, "no word: " + "; ".join(reasons)
    word, why = cell["word"], cell["why"]
    if word not in (W.EDGE, W.LEAD):
        return word, why
    low = min(cell["later"]["XN"][q]["lo"] for q in PS.CLUSTERINGS)
    if lean["xn"] is None or lean["xn_se"] is None or not low > lean["xn"] + K.LEAN_SE * lean["xn_se"]:
        return W.NOT_SHOWN, NOT_OF_LEAN
    return word, why


NOT_OF_LEAN = "clear of zero, but not of what this test reads on random prices"


def tq_rows(cx, level) -> dict:
    """Does TQ add? Pass minus fail inside the same BASE trades, thinned once and then split. An unknown flag is on neither side."""
    from studies.luk_mod import verdict as W
    same = cx.on(PK.WORD_LINE)
    base = R._table(same, K.BASE)
    a, b = ({q: PS.subset(T, cx.pool["tq"][T["row"]] == want) for q, T in base.items()} for want in (EV.YES, EV.NO))
    later, earlier = (PS.difference(same, a[q], b[q], level) for q in ("later", "earlier"))
    fails = [f"{side}: {w}" for side, T in (("pass", a["later"]), ("fail", b["later"])) for w in BR._balance(same, T)["no_word"]]
    word, why = W.family_word(later, balance_fails=fails, earlier=earlier, limits=BR.limits())
    return {"row": f"TQ: pass - fail inside {K.BASE}", "h": cx.h, "side": PK.SIDE_NAME[cx.side], "later": later, "earlier": earlier, "word": word,
            "why": why, "reads": W.sentence(word, why, later.get("realised_size"), cx.side)}


def slice_rows(cx, T, codes, labels) -> list:
    """Years and regimes, no word. `codes` = one number per entry session; `labels` = {code: what it is called}. The by-date interval is
    the parent's `year_row`. A slice of ONE half also gets the block interval, which is empty under V.MIN_CLUSTERS blocks."""
    on, out = copy.copy(cx), []
    on.year_of = np.asarray(codes)
    for code, name in labels.items():
        at = on.year_of[T["j"]] == code
        hit = at & np.isfinite(T["XN"])
        row = {**PS.year_row(on, T, code), "slice": name, "control_net": mean(T["AN"][hit] - T["XN"][hit]), "own_net_unmatched": mean(T["AN"][at & ~hit])}
        del row["year"]
        if "half" in T:
            row["half"], row["learned_here"] = T["half"], "no" if T["half"] == "later" else "yes"
            block = BS.clusters(cx, T, "block")
            row["blocks"] = int(np.unique(block[hit]).size)
            row["XN_block"] = cx.boot([T["XN"][hit]], block[hit], B.CI_PCT)[0]
        out.append(row)
    return out


# ── chart cases ─────────────────────────────────────────────────────────────────────────────────────────────────
CASE_EXTRA = ("stop_pct", "stop_ranges", "stop5", "stop5_pct", "stop5_ranges", "beta", "adr_pct")
DP = 4                                                                # panel prices are float32, as luk_mod.outcomes.ROUND


def floor_ok(case) -> bool:
    """Both stops at least MIN_STOP_ATR daily ranges, over FLOOR_USD and at least FLOOR_PCT of price from the entry. Picks charts only."""
    for stop, pct, ranges in (("stop", "stop_pct", "stop_ranges"), ("stop5", "stop5_pct", "stop5_ranges")):
        far = abs(case["entry"] - case[stop])
        x = [round(v, DP) if v is not None and math.isfinite(v) else -math.inf for v in (case[ranges], far, case[pct])]
        if not (x[0] >= K.MIN_STOP_ATR and x[1] > K.FLOOR_USD and x[2] >= K.FLOOR_PCT):
            return False
    return True


def case_rows(cx, market) -> list:
    """The parent's headline rows of BASE on the line of the word, each with its second stop, beta and ADR%."""
    rows, T, own = R.headline_rows(cx, market, K.BASE, PK.WORD_LINE), R._table(cx.on(PK.WORD_LINE), K.BASE)["later"], cx.tables[PK.OWN_LINE]
    for x, r in zip(rows, T["row"].tolist()):
        far = float(own["risk"][r])
        x.update({"beta": float(cx.pool["beta"][r]), "adr_pct": float(cx.pool["adr_pct"][r]), "stop_ranges": x["dist_a"],
                  "stop_pct": 100.0 * (x["entry"] - x["stop"]) / x["entry"],
                  "stop5": x["entry"] * (1.0 - far / 100.0), "stop5_pct": far, "stop5_ranges": float(own["dist_a"][r])})
    return rows


def cases(rows) -> dict:
    """The parent's choice of charts from the trades with two sane stops, and how many were left out."""
    kept = [x for x in rows if floor_ok(x)]
    at = {(x["symbol"], x["entry_day"]): x for x in kept}
    got = {part: [{**x, **{k: at[x["symbol"], x["entry_day"]][k] for k in CASE_EXTRA}} for x in xs] for part, xs in R.chart_cases(kept).items()}
    return {"cases": got, "kept": len(kept), "left_out": len(rows) - len(kept)}


def enough(c) -> bool:
    """Are the trades there that the parent's words need (30 matched trades and names, 20 dates and blocks)?"""
    return min(c["matched"], c["names"]) >= V.MIN_BUCKET_N and min(c["dates"], c["blocks"]) >= V.MIN_CLUSTERS
