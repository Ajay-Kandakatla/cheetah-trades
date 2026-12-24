"""📐 SEPA Short Term — section 4, the alternate screens (`SST-S1M`, `SST-S5M`, `SST-S5W`), and the template read the
other detectors print (spec sepa_short_term v2.1 §1.6, WP-2).

"1-month" and "5-month" say how long the 200-day has been rising (V21 1:13, the presenter), NOT base widths. Both
reads are the live template's two-point reads (`trend_template.evaluate`: now against 21 and 109 sessions back), so
the screen says "higher than 5 months ago", not "rising for 5 months".

  1-month      the strict 8/8 with the 5-month read false or unknown (C9; the 1-month read is criterion 3 already)
  5-month      the strict 8/8 with the 5-month read true
  5-month wide the 5-month read true, every other template rule except RS ≥ 70 and price above the 50-day (the
               presenter's two removals, V21 3:22–3:37), and price no more than `below_ma50_max_pct` under the
               50-day (Minervini, V21 3:58–4:15; the last two points tagged). Keeping 50 > 150 > 200 is our inference.

THESE ARE POOLS: state `pool` or `none` / `unreadable`, never Watch, Ready or Buy-ready (C12); no pivot of their own.
`evaluate()` sets the RS check to True: it is always overwritten from the scan's RS (`ctx["rs"]`). RS unknown → the
row reads "7 of 7 known" and is not dropped.
"""
from __future__ import annotations

from typing import List, Optional

from sepa.short_term import cross as X
from sepa.short_term import rules as R

RS_CHECK = "rs_rank_at_least_70"
MA50_CHECK = "price_above_ma50"
ONE_MONTH_CHECK = "ma200_trending_up"
FIVE_MONTH = "ma200_trending_up_5mo"


def template(df, rs=None) -> dict:
    """The live Trend Template on `df` with the RS check set from `rs` (None = unknown). {known, pass_all, passed,
    of, checks, fails, five_month, one_month, rs, rs_known, text, ma50, price, below_ma50_pct}. Under the template's
    bar floor: known False."""
    from sepa import trend_template
    tmin = R.param("SST-STATE", "template_min_bars")
    five_min = R.param("SST-STATE", "five_month_min_bars")
    rs_min = R.param("SST-F3", "rs_min")
    out = {"known": False, "pass_all": None, "passed": None, "of": None, "checks": {}, "fails": [],
           "five_month": None, "one_month": None, "rs": X.num(rs), "rs_known": X.num(rs) is not None, "text": None,
           "ma50": None, "price": None, "below_ma50_pct": None}
    if df is None or len(df) < tmin:
        out["text"] = f"{0 if df is None else len(df)} bars: under {tmin}, no template read"
        return out
    tr = trend_template.evaluate("", df)
    if tr is None:
        out["text"] = "no template read"
        return out
    checks = dict(tr.checks)
    rsv = X.num(rs)
    checks[RS_CHECK] = None if rsv is None else bool(rsv >= rs_min)
    known = {k: v for k, v in checks.items() if v is not None}
    fails = [k for k, v in known.items() if not v]
    five = None if len(df) < five_min else bool(tr.preferred.get(FIVE_MONTH))
    out.update(known=True, checks=checks, fails=fails, passed=sum(1 for v in known.values() if v),
               of=len(checks), pass_all=(not fails), five_month=five, one_month=bool(checks[ONE_MONTH_CHECK]),
               ma50=tr.ma50, price=tr.price,
               below_ma50_pct=((1 - tr.price / tr.ma50) * 100) if tr.ma50 else None)
    if rsv is None:
        out["text"] = f"{out['passed']} of {len(known)} known" + (f", fails {', '.join(fails)}" if fails else "")
    else:
        out["text"] = f"{out['passed']}/{len(checks)}" + (f", fails {', '.join(fails)}" if fails else "")
    return out


def _setup(closed, ctx):
    ctx = ctx or {}
    df, _p, reason = X.unpack(closed)
    if df is None or len(df) == 0:
        return None, ctx, reason or "no closed bars"
    return X.Bars(df), ctx, None


def _pool(rid, sym, b, t, tags, facts=None):
    return X.row(rid, symbol=sym, b=b, state="pool", facts={"template": t, **(facts or {})}, tags=tags)


def _common(rid, closed, ctx):
    """(bars, ctx, template, tags, early_row) — the unreadable / split checks every screen shares."""
    b, ctx, why = _setup(closed, ctx)
    sym = ctx.get("symbol")
    if b is None:
        return None, ctx, None, [], X.row(rid, symbol=sym, b=None, state="unreadable", reasons=[why])
    stale = X.stale_reason(b, ctx)
    if stale:
        return b, ctx, None, [], X.row(rid, symbol=sym, b=b, state="unreadable", reasons=[stale])
    t = template(b.df, ctx.get("rs"))
    if not t["known"]:
        return b, ctx, t, [], X.row(rid, symbol=sym, b=b, state="unreadable", facts={"template": t},
                                    reasons=[t["text"]])
    span = R.param("SST-STATE", "five_month_min_bars")
    split = X.split_read(b, b.n - span, ctx.get("splits"))
    if split["unreadable"]:
        return b, ctx, t, [], X.row(rid, symbol=sym, b=b, state="unreadable", facts={"template": t},
                                    reasons=[split["reason"]])
    tags = [] if t["rs_known"] else ["RS unknown"]
    if split["possible"]:
        tags.append("possible split")
    return b, ctx, t, tags, None


def read_s1m(closed, ctx: Optional[dict] = None) -> dict:
    rid = "SST-S1M"
    b, ctx, t, tags, early = _common(rid, closed, ctx)
    if early is not None:
        return early
    sym = ctx.get("symbol")
    if not t["pass_all"]:
        return X.row(rid, symbol=sym, b=b, state="none", facts={"template": t}, reasons=[f"not 8/8: {t['text']}"])
    if t["five_month"] is True:
        return X.row(rid, symbol=sym, b=b, state="none", facts={"template": t},
                     reasons=["200-day higher than 5 months ago: the 5-month screen"])
    if t["five_month"] is None:
        tags.append(f"5-month read unknown (under {R.param('SST-STATE', 'five_month_min_bars')} bars)")
    return _pool(rid, sym, b, t, tags + ["subset of 8/8"])


def read_s5m(closed, ctx: Optional[dict] = None) -> dict:
    rid = "SST-S5M"
    b, ctx, t, tags, early = _common(rid, closed, ctx)
    if early is not None:
        return early
    sym = ctx.get("symbol")
    if not t["pass_all"]:
        return X.row(rid, symbol=sym, b=b, state="none", facts={"template": t}, reasons=[f"not 8/8: {t['text']}"])
    if t["five_month"] is not True:
        why = "5-month read unknown" if t["five_month"] is None else "200-day not higher than 5 months ago"
        return X.row(rid, symbol=sym, b=b, state="none", facts={"template": t}, reasons=[why])
    return _pool(rid, sym, b, t, tags + ["subset of 8/8"])


def read_s5w(closed, ctx: Optional[dict] = None) -> dict:
    rid = "SST-S5W"
    b, ctx, t, tags, early = _common(rid, closed, ctx)
    if early is not None:
        return early
    sym = ctx.get("symbol")
    lim = R.param(rid, "below_ma50_max_pct")
    tag_at = R.param(rid, "below_ma50_tag_pct")
    if t["five_month"] is not True:
        why = "5-month read unknown" if t["five_month"] is None else "200-day not higher than 5 months ago"
        return X.row(rid, symbol=sym, b=b, state="none", facts={"template": t}, reasons=[why])
    kept = [k for k, v in t["checks"].items() if k not in (RS_CHECK, MA50_CHECK)]
    fails = [k for k in kept if t["checks"][k] is False]
    if fails:
        return X.row(rid, symbol=sym, b=b, state="none", facts={"template": t},
                     reasons=["fails " + ", ".join(fails)])
    below = t["below_ma50_pct"]
    if below is not None and not X.le(below, lim):
        return X.row(rid, symbol=sym, b=b, state="none", facts={"template": t},
                     reasons=[f"{below:.1f}% under the 50-day, over {lim:g}%"])
    t2 = list(tags)
    if below is not None and below > tag_at:
        t2.append(f"{below:.1f}% under the 50-day ({tag_at:g}–{lim:g}%)")
    if t["rs"] is not None:
        t2.append(f"RS {t['rs']:g}")
    in_strict = bool(t["pass_all"]) if t["rs_known"] else None
    return _pool(rid, sym, b, t, t2, facts={"in_strict": in_strict, "rs_relaxed": True})


def read(closed, ctx: Optional[dict] = None) -> List[dict]:
    """[1-month row, 5-month row, 5-month wide row]."""
    return [read_s1m(closed, ctx), read_s5m(closed, ctx), read_s5w(closed, ctx)]


__all__ = ["template", "read", "read_s1m", "read_s5m", "read_s5w"]
