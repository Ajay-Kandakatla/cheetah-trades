"""Research context — market context (WP-2, spec 2026-12-24 §2.3). PURE: no I/O, no fetch, no write.

RESEARCH ONLY, UNMEASURED. Context, never a gate: nothing here is a filter, a score, a grade or an A+ rule, and
`mkt.*` is never joined to an outcome until the 30-week read of the shadow day tags is done (§2.3, C6).

    read(sym, D, T, frames, stores) -> {field name: rc1 field object}

`frames`  {SYMBOL: `sepa.prices.cached_frame_meta` shape {"frame": df, "cached_at": epoch s}} for the stock, SPY /
          QQQ / IWM, the mapped sector ETF and the peers. A missing symbol is a missing frame, never a fetch.
`stores`  every key optional (a missing key = that source was not read → `not_covered`):
  "companies"           {SYMBOL: `companies.store.get_many_cached` doc} — sector / industry labels (today's)
  "splits"              {SYMBOL: [{execution_date, split_from, split_to}]} (Massive split shape, `tvc_bars`). The
                        store or a symbol absent = the split list was NOT read → value kept with `split: "unchecked"`
  "scan_runs"           [scan_runs docs] — `market_context` copied, stamp `generated_at`
  "candidate_snapshots" [candidate_snapshots docs] — the above-200-day share of ONE scan run, `generated_at`
  "rotation_history"    [rotation_history docs] — the sectors grain, stamp `as_of` (a session day)
  "peer_pool"           {"symbols": [...], "source": str, "as_of": ...} — the already liquidity-filtered pool

Rules (spec §2.2, §2.3):
  * Daily fields use only bars dated BEFORE `D` (`sessions.closed_daily`); `end` = prev_market_day(D), `anchor` =
    add_market_days(end, -n) (`sessions.window`). Both dates must exist on BOTH legs; a missing date is null, never a
    shifted window. Both legs and both dates are stored.
  * Price return, not total return. A split inside the window whose jump matches the split ratio (the frame is NOT
    adjusted), or that cannot be judged → `split_suspect`.
  * Unknown sector → `sector_unmapped`. NEVER a fallback to QQQ (`portfolio/drop_attribution.py` does; not reused).
  * Until entry-quality lands `etf_basis` is only ever `sector` (`rotation.tracker.SECTOR_ETF`); `rs.weekly_1w` is
    `engine_not_landed`. WP-4 wires `chart_maps.luk.weekly.relative` / `sector_etf_for` and deletes `_ret` below.
  * A stored value is used only when its own stamp is known by `T` (`sessions.known_by`); else `stale`.
  * `breakout_breadth.failure_rate` / `ft_rate` are filled 5 bars later: never read (copies are key allow-lists).
  * Peers: same industry when the stock's industry is known, else same sector; the signal name is never its own
    peer; under `C.PEERS_MIN` usable peers → `peers_thin`. Labels and peer lists are TODAY's (`C.AS_OF_TODAY`).
"""
from __future__ import annotations

import math
import statistics
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from research_context import constants as C
from research_context import schema as S
from research_context import sessions as SS

SRC_PRICE = "price_cache via sepa.prices.cached_frame_meta"
SRC_COMPANIES = "companies.store.get_many_cached"
SRC_SCAN_RUNS = "scan_runs.market_context"
SRC_SNAPSHOTS = "candidate_snapshots via sepa.market_regime._breadth_score"
SRC_ROTATION = "rotation_history.grains.sectors"
SRC_PEERS = "peer_pool + companies + price_cache"
SRC_WEEKLY = "EQ chart_maps.luk.weekly.relative"
ETF_BASIS_SECTOR = "sector"                       # the only basis before EQ lands (spec §2.3, C30)

SPLIT_UNCHECKED = "unchecked"                     # spec §2.3 wording
SPLIT_NONE = "none_in_window"
SPLIT_ADJUSTED = "adjusted"
SPLIT_SUSPECT = "suspect"

# copied keys — allow-lists, so a later-filled key (breakout_breadth.failure_rate / ft_rate) can never ride in
REGIME_KEYS = ("label", "safe_to_long")
BREADTH_KEYS = ("pct_above_200ma", "above", "total")
ROTATION_ROW_KEYS = ("group", "rank", "rel_1d", "rel_5d", "rel_21d", "n")
BANNED_INPUT_KEYS = ("failure_rate", "ft_rate")

_BENCH_FIELD = {s: s.lower() for s in C.INDEX_BENCHMARKS}     # SPY → spy


# ── small pure helpers ────────────────────────────────────────────────────────────────────────────────────────────
def _num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _pos(v: Any) -> Optional[float]:
    f = _num(v)
    return f if f is not None and f > 0 else None


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d is not None else None


def _sessions(anchor: date, end: date) -> List[date]:
    """Every session from `anchor` to `end`, inclusive, by the app's calendar."""
    from catalysts.medical.reaction import next_market_day
    out = [anchor]
    while out[-1] < end:
        out.append(next_market_day(out[-1]))
    return out


class _Leg:
    """One symbol's closed daily bars before `D`: {day: close}, the closed basis and the reason when unusable."""

    def __init__(self, sym: str, meta: Optional[dict], D: date):
        self.sym = sym
        cd = SS.closed_daily(meta, D)
        self.reason: Optional[str] = cd["reason"]
        self.closed_basis: Optional[str] = cd["closed_basis"]
        self.frame = cd["frame"]
        self.cached_at = meta.get("cached_at") if isinstance(meta, dict) else None
        self.closes: Dict[date, float] = {}
        if self.frame is not None:
            for ts, c in zip(self.frame.index, self.frame["close"]):
                d = SS.stored_day(ts)
                v = _pos(c)
                if d is not None and v is not None:
                    self.closes[d] = v
        self.days = sorted(self.closes)

    @property
    def ok(self) -> bool:
        return self.reason is None and bool(self.closes)

    def last_day(self) -> Optional[date]:
        return self.days[-1] if self.days else None


def _ret(leg: _Leg, anchor: date, end: date) -> Tuple[Optional[float], Optional[str]]:
    """(close(end) / close(anchor) − 1, None) or (None, reason). The LOCAL copy of the EQ `relative` leg maths
    (EQ chart_maps/luk/weekly.py `_leg_pct`, without its rounding); removed by WP-4 once EQ lands."""
    if not leg.ok:
        return None, leg.reason or "no_cached_frame"
    e = leg.closes.get(end)
    if e is None:
        return None, "missing_end"
    a = leg.closes.get(anchor)
    if a is None:
        return None, "missing_anchor"
    return e / a - 1.0, None


def ratio_matches_split(ratio: Any, expected: Any) -> Optional[bool]:
    """True when `ratio` sits nearer `expected` than 1 (abs(log(ratio / expected)) < abs(log(ratio))) — the
    `chart_maps.tvc_bars.adjusted_check` test as a pure function (EQ has the same one, `weekly.ratio_matches_split`).
    None on a non-finite / non-positive input or expected == 1."""
    r, e = _pos(ratio), _pos(expected)
    if r is None or e is None or math.log(e) == 0.0:
        return None
    return bool(abs(math.log(r / e)) < abs(math.log(r)))


def split_status(leg: _Leg, splits: Optional[dict], anchor: date, end: date) -> dict:
    """{"split": unchecked | none_in_window | adjusted | suspect, "events": [...]} for the window (anchor, end].

    A split executing inside the window is judged on the leg's own closes across its execution date: the jump
    close(first bar on / after E) / close(last bar before E) matching split_from / split_to means the frame is NOT
    adjusted → suspect. A split that cannot be judged (no bar either side, bad ratio) → suspect too."""
    if not isinstance(splits, dict) or leg.sym not in splits or splits.get(leg.sym) is None:
        return {"split": SPLIT_UNCHECKED, "events": []}
    events = []
    status = SPLIT_NONE
    for sp in splits.get(leg.sym) or []:
        try:
            e = date.fromisoformat(str((sp or {}).get("execution_date"))[:10])
        except (TypeError, ValueError):
            return {"split": SPLIT_SUSPECT, "events": [{"execution_date": None, "why": "unreadable split row"}]}
        if not (anchor < e <= end):
            continue
        frm, to = _pos((sp or {}).get("split_from")), _pos((sp or {}).get("split_to"))
        expected = (frm / to) if frm is not None and to is not None else None
        before = [d for d in leg.days if d < e]
        after = [d for d in leg.days if d >= e]
        jump = (leg.closes[after[0]] / leg.closes[before[-1]]) if before and after else None
        m = ratio_matches_split(jump, expected)
        verdict = SPLIT_ADJUSTED if m is False else SPLIT_SUSPECT
        events.append({"execution_date": e.isoformat(), "split_from": frm, "split_to": to, "jump": jump,
                       "split": verdict})
        if verdict == SPLIT_SUSPECT:
            status = SPLIT_SUSPECT
        elif status != SPLIT_SUSPECT:
            status = SPLIT_ADJUSTED
    return {"split": status, "events": events}


def _ema_last(leg: _Leg, span: int) -> Optional[float]:
    """The house EMA (`orderflow.signals.ema`) through the leg's last close; None under `span` closes (the
    `chart_maps/luk/daily.py` warm-up convention: n >= span)."""
    if len(leg.days) < span:
        return None
    import pandas as pd
    from orderflow.signals import ema
    series = pd.Series([leg.closes[d] for d in leg.days], dtype=float)
    return _num(ema(series, span).iloc[-1])


def _latest_known(docs: Any, stamp_key: str, T: Any) -> Tuple[Optional[dict], Optional[str]]:
    """(the latest doc whose own `stamp_key` is known by T, None) | (None, not_covered | stale)."""
    if not isinstance(docs, (list, tuple)):
        return None, "not_covered"
    rows = [d for d in docs if isinstance(d, dict)]
    if not rows:
        return None, "not_covered"
    known = [d for d in rows if SS.known_by(d.get(stamp_key), T)]
    if not known:
        return None, "stale"

    def key(d):
        p = SS.parse_ts(d.get(stamp_key))
        if p is not None:
            return (1, p.timestamp())
        dd = SS._date_only(d.get(stamp_key))
        return (0, dd.toordinal() if dd else 0)
    return max(known, key=key), None


# ── field builders ────────────────────────────────────────────────────────────────────────────────────────────────
def _leg_inputs(leg: _Leg, anchor: date, end: date, split: dict) -> dict:
    return {"sym": leg.sym, "anchor_close": leg.closes.get(anchor), "end_close": leg.closes.get(end),
            "closed_basis": leg.closed_basis, "cached_at": leg.cached_at, "split": split["split"],
            "split_events": split["events"]}


def _excess(name: str, stock: _Leg, bench: Optional[_Leg], bench_reason: Optional[str], w: int, D: date,
            splits: Optional[dict], extra: Optional[dict] = None) -> dict:
    try:
        anchor, end = SS.window(D, w)
    except SS.CalendarError as exc:
        return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=None, reason="short_history",
                       inputs={"window": w, "calendar": str(exc), **(extra or {})})
    base = {"window": w, "anchor": _iso(anchor), "end": _iso(end), **(extra or {})}
    if bench is None:
        return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end), reason=bench_reason,
                       inputs=base)
    sp_s = split_status(stock, splits, anchor, end)
    sp_b = split_status(bench, splits, anchor, end)
    inputs = {**base, "stock": _leg_inputs(stock, anchor, end, sp_s), "bench": _leg_inputs(bench, anchor, end, sp_b)}
    rs, why_s = _ret(stock, anchor, end)
    rb, why_b = _ret(bench, anchor, end)
    inputs["stock"]["ret_pct"] = None if rs is None else rs * 100.0
    inputs["bench"]["ret_pct"] = None if rb is None else rb * 100.0
    reason = why_s or why_b
    if reason is None and SPLIT_SUSPECT in (sp_s["split"], sp_b["split"]):
        reason = "split_suspect"
    if reason is not None:
        return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end), reason=reason, inputs=inputs)
    return S.field(name, (rs - rb) * 100.0, kind="measured", source=SRC_PRICE, as_of=_iso(end), inputs=inputs)


def _beta(stock: _Leg, bench: _Leg, D: date, splits: Optional[dict]) -> dict:
    name, n = "rs.beta_60", int(C.BETA_SESSIONS)
    try:
        anchor, end = SS.window(D, n)
    except SS.CalendarError as exc:
        return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=None, reason="short_history",
                       inputs={"sessions": n, "bench": C.BETA_BENCH, "calendar": str(exc)})
    inputs = {"sessions": n, "bench": C.BETA_BENCH, "anchor": _iso(anchor), "end": _iso(end)}
    for leg in (stock, bench):
        if not leg.ok:
            return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end),
                           reason=leg.reason or "no_cached_frame", inputs={**inputs, "leg": leg.sym})
    sp = {"stock": split_status(stock, splits, anchor, end), "bench": split_status(bench, splits, anchor, end)}
    inputs["split"] = {k: v["split"] for k, v in sp.items()}
    days = _sessions(anchor, end)
    for leg in (stock, bench):
        if end not in leg.closes:
            return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end), reason="missing_end",
                           inputs={**inputs, "leg": leg.sym})
        if anchor not in leg.closes:
            return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end), reason="missing_anchor",
                           inputs={**inputs, "leg": leg.sym})
        gaps = [d for d in days if d not in leg.closes]
        if gaps:
            return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end), reason="short_history",
                           inputs={**inputs, "leg": leg.sym, "missing_sessions": len(gaps)})
    if SPLIT_SUSPECT in inputs["split"].values():
        return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end), reason="split_suspect",
                       inputs=inputs)
    rs = [stock.closes[b] / stock.closes[a] - 1.0 for a, b in zip(days, days[1:])]
    rb = [bench.closes[b] / bench.closes[a] - 1.0 for a, b in zip(days, days[1:])]
    mb, ms = statistics.fmean(rb), statistics.fmean(rs)
    var = sum((x - mb) ** 2 for x in rb)
    inputs["n_returns"] = len(rb)
    if not var > 0:
        return S.field(name, None, kind="measured", source=SRC_PRICE, as_of=_iso(end), reason="zero_range",
                       inputs=inputs)
    cov = sum((x - mb) * (y - ms) for x, y in zip(rb, rs))
    return S.field(name, cov / var, kind="measured", source=SRC_PRICE, as_of=_iso(end), inputs=inputs)


def _trend(name: str, leg: _Leg, D: date) -> dict:
    """Last close before D against its 9 / 21 / 50 EMA (`C.MKT_TREND_EMAS`): values and distances in %."""
    end = SS.check_covered(SS.as_day(D))
    from catalysts.medical.reaction import prev_market_day
    end = prev_market_day(end)
    inputs = {"sym": leg.sym, "end": _iso(end), "closed_basis": leg.closed_basis, "cached_at": leg.cached_at,
              "n_bars": len(leg.days)}
    if not leg.ok:
        return S.field(name, None, kind="derived", source=SRC_PRICE, as_of=None, reason=leg.reason or "no_cached_frame",
                       inputs=inputs)
    if leg.last_day() != end:
        return S.field(name, None, kind="derived", source=SRC_PRICE, as_of=_iso(leg.last_day()), reason="missing_end",
                       inputs={**inputs, "last_bar": _iso(leg.last_day())})
    close = leg.closes[end]
    value: Dict[str, Any] = {"close": close, "date": end.isoformat()}
    for span in C.MKT_TREND_EMAS:
        e = _ema_last(leg, int(span))
        if e is None or e <= 0:
            return S.field(name, None, kind="derived", source=SRC_PRICE, as_of=_iso(end), reason="ema_warmup",
                           inputs={**inputs, "span": int(span)})
        value[f"ema{int(span)}"] = e
        value[f"dist{int(span)}_pct"] = (close / e - 1.0) * 100.0
    return S.field(name, value, kind="derived", source=SRC_PRICE, as_of=_iso(end), inputs=inputs)


def _below_50(etf_leg: Optional[_Leg], etf_reason: Optional[str], D: date, sector_inputs: dict) -> dict:
    name, span = "sector.below_50", int(C.SECTOR_EMA)
    if etf_leg is None:
        return S.field(name, None, kind="derived", source=SRC_PRICE, as_of=None, reason=etf_reason,
                       inputs=sector_inputs)
    from catalysts.medical.reaction import prev_market_day
    end = prev_market_day(SS.check_covered(SS.as_day(D)))
    inputs = {**sector_inputs, "end": _iso(end), "closed_basis": etf_leg.closed_basis, "cached_at": etf_leg.cached_at,
              "n_bars": len(etf_leg.days), "span": span}
    if not etf_leg.ok:
        reason = "etf_missing" if etf_leg.reason == "no_cached_frame" else (etf_leg.reason or "etf_missing")
        return S.field(name, None, kind="derived", source=SRC_PRICE, as_of=None, reason=reason, inputs=inputs)
    if etf_leg.last_day() != end:
        return S.field(name, None, kind="derived", source=SRC_PRICE, as_of=_iso(etf_leg.last_day()),
                       reason="missing_end", inputs={**inputs, "last_bar": _iso(etf_leg.last_day())})
    e = _ema_last(etf_leg, span)
    if e is None:
        return S.field(name, None, kind="derived", source=SRC_PRICE, as_of=_iso(end), reason="ema_warmup",
                       inputs=inputs)
    close = etf_leg.closes[end]
    inputs.update({"close": close, f"ema{span}": e})
    return S.field(name, bool(close < e), kind="derived", source=SRC_PRICE, as_of=_iso(end), inputs=inputs)


def _sector(sym: str, stores: dict) -> Tuple[Dict[str, dict], Optional[str], Optional[str], dict]:
    """(sector fields, etf | None, reason when None, sector inputs)."""
    companies = stores.get("companies")
    doc = companies.get(sym) if isinstance(companies, dict) else None
    sec = str((doc or {}).get("sector") or "").strip() or None
    ind = str((doc or {}).get("industry") or "").strip() or None
    as_of = (doc or {}).get("refreshed_at")
    base = {"sector_label_as_of": C.AS_OF_TODAY, "refreshed_at": as_of if as_of is None else str(as_of),
            "companies_read": isinstance(companies, dict)}
    from rotation.tracker import SECTOR_ETF
    etf = SECTOR_ETF.get(sec) if sec else None
    out = {
        "sector.sector": S.field("sector.sector", sec, kind="copied", source=SRC_COMPANIES, as_of=None,
                                 reason=None if sec else "sector_unmapped", inputs=base),
        "sector.industry": S.field("sector.industry", ind, kind="copied", source=SRC_COMPANIES, as_of=None,
                                   reason=None if ind else "sector_unmapped", inputs=base),
        "sector.etf": S.field("sector.etf", etf, kind="copied", source="rotation.tracker.SECTOR_ETF", as_of=None,
                              reason=None if etf else "sector_unmapped", inputs={**base, "sector": sec}),
        "sector.etf_basis": S.field("sector.etf_basis", ETF_BASIS_SECTOR if etf else None, kind="copied",
                                    source="rotation.tracker.SECTOR_ETF", as_of=None,
                                    reason=None if etf else "sector_unmapped", inputs={**base, "sector": sec}),
    }
    return out, etf, (None if etf else "sector_unmapped"), {**base, "sector": sec, "etf": etf,
                                                            "etf_basis": ETF_BASIS_SECTOR if etf else None}


def _peers(sym: str, D: date, frames: dict, stores: dict, splits: Optional[dict]) -> Dict[str, dict]:
    names = ("peers.group", "peers.n", "peers.dropped") + tuple(
        f"peers.{k}_{w}" for k in ("median", "share_up") for w in C.EXCESS_WINDOWS)
    pool = stores.get("peer_pool")
    companies = stores.get("companies")
    me = companies.get(sym) if isinstance(companies, dict) else None
    ind = str((me or {}).get("industry") or "").strip() or None
    sec = str((me or {}).get("sector") or "").strip() or None
    base = {"peer_list_as_of": C.AS_OF_TODAY, "sector_label_as_of": C.AS_OF_TODAY,
            "pool_label": C.PEER_POOL_LABEL_GG}

    def all_null(reason, inputs):
        kinds = {"peers.group": "copied"}
        return {n: S.field(n, None, kind=kinds.get(n, "measured"), source=SRC_PEERS, as_of=None, reason=reason,
                           inputs=inputs) for n in names}

    if not isinstance(pool, dict) or not isinstance(companies, dict):
        return all_null("not_covered", base)
    base.update({"pool_source": pool.get("source"), "pool_as_of": None if pool.get("as_of") is None
                 else str(pool.get("as_of"))})
    if ind:
        basis, label, key = "industry", ind, "industry"
    elif sec:
        basis, label, key = "sector", sec, "sector"
    else:
        return all_null("sector_unmapped", base)
    members = sorted({str(s).strip().upper() for s in (pool.get("symbols") or [])
                      if str(s).strip() and str(s).strip().upper() != sym
                      and str(((companies.get(str(s).strip().upper()) or {}).get(key)) or "").strip() == label})
    group = {"basis": basis, "label": label}
    out = {"peers.group": S.field("peers.group", group, kind="copied", source=SRC_PEERS, as_of=None, inputs=base),
           "peers.n": S.field("peers.n", len(members), kind="measured", source=SRC_PEERS, as_of=None,
                              inputs={**base, "members": members})}
    legs = {m: _Leg(m, frames.get(m) if isinstance(frames, dict) else None, D) for m in members}
    dropped: Dict[str, Dict[str, int]] = {}
    per_w: Dict[int, dict] = {}
    for w in C.EXCESS_WINDOWS:
        try:
            anchor, end = SS.window(D, int(w))
        except SS.CalendarError:
            per_w[w] = {"rets": [], "anchor": None, "end": None}
            dropped[str(w)] = {"short_history": len(members)}
            continue
        rets, why = [], {}
        for m, leg in legs.items():
            r, reason = _ret(leg, anchor, end)
            if reason is None and split_status(leg, splits, anchor, end)["split"] == SPLIT_SUSPECT:
                reason, r = "split_suspect", None
            if r is None:
                why[reason] = why.get(reason, 0) + 1
            else:
                rets.append(r * 100.0)
        per_w[w] = {"rets": rets, "anchor": _iso(anchor), "end": _iso(end)}
        dropped[str(w)] = why
    out["peers.dropped"] = S.field("peers.dropped", {w: sum(v.values()) for w, v in dropped.items()},
                                   kind="measured", source=SRC_PEERS, as_of=None,
                                   inputs={**base, "by_reason": dropped})
    for w in C.EXCESS_WINDOWS:
        rets = per_w[w]["rets"]
        inp = {**base, "group": group, "window": int(w), "anchor": per_w[w]["anchor"], "end": per_w[w]["end"],
               "n_used": len(rets), "min_peers": int(C.PEERS_MIN)}
        thin = len(rets) < int(C.PEERS_MIN)
        med = None if thin else statistics.median(rets)
        up = None if thin else sum(1 for r in rets if r > 0) / len(rets)
        out[f"peers.median_{w}"] = S.field(f"peers.median_{w}", med, kind="measured", source=SRC_PEERS,
                                           as_of=per_w[w]["end"], reason="peers_thin" if thin else None, inputs=inp)
        out[f"peers.share_up_{w}"] = S.field(f"peers.share_up_{w}", up, kind="measured", source=SRC_PEERS,
                                             as_of=per_w[w]["end"], reason="peers_thin" if thin else None,
                                             inputs=inp)
    return out


def _stored(stores: dict, T: Any) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    # regime: scan_runs.market_context, stamp generated_at
    doc, why = _latest_known(stores.get("scan_runs"), "generated_at", T)
    mc = (doc or {}).get("market_context") if doc else None
    if doc is not None and not isinstance(mc, dict):
        doc, why = None, "not_covered"
    val = {k: mc.get(k) for k in REGIME_KEYS if k in mc} if isinstance(mc, dict) else None
    out["mkt.regime"] = S.field("mkt.regime", val or None, kind="copied", source=SRC_SCAN_RUNS,
                                as_of=None if doc is None else str(doc.get("generated_at")),
                                reason=None if val else (why or "not_covered"),
                                inputs={"generated_at": None if doc is None else doc.get("generated_at")})
    # breadth: the above-200-day share of ONE scan run (the latest known by T)
    snaps = stores.get("candidate_snapshots")
    first, why = _latest_known(snaps, "generated_at", T)
    val, inputs = None, {}
    if first is not None:
        ts = first.get("generated_at")
        rows = [d for d in snaps if isinstance(d, dict) and d.get("generated_at") == ts]
        from sepa.market_regime import _breadth_score
        b = _breadth_score(rows)
        inputs = {"generated_at": ts, "rows": len(rows)}
        if b.get("pct_above_200ma") is not None:
            val = {k: b.get(k) for k in BREADTH_KEYS}
        else:
            why = "not_covered"
    out["mkt.breadth_above_200"] = S.field("mkt.breadth_above_200", val, kind="copied", source=SRC_SNAPSHOTS,
                                           as_of=None if first is None else str(first.get("generated_at")),
                                           reason=None if val else (why or "not_covered"), inputs=inputs)
    # rotation: the sectors grain of the latest session row known by T
    doc, why = _latest_known(stores.get("rotation_history"), "as_of", T)
    rows = (((doc or {}).get("grains") or {}).get("sectors")) if doc else None
    val = None
    if isinstance(rows, list) and rows:
        val = [{k: r.get(k) for k in ROTATION_ROW_KEYS if k in r} for r in rows if isinstance(r, dict)]
    elif doc is not None:
        why = "not_covered"
    out["mkt.breadth_rotation"] = S.field(
        "mkt.breadth_rotation", val or None, kind="copied", source=SRC_ROTATION,
        as_of=None if doc is None else str(doc.get("as_of")), reason=None if val else (why or "not_covered"),
        inputs={} if doc is None else {"benchmark": doc.get("benchmark"), "rank_key": doc.get("rank_key")})
    return out


# ── the frozen interface ──────────────────────────────────────────────────────────────────────────────────────────
def read(sym: str, D: Any, T: Any, frames: Optional[dict], stores: Optional[dict]) -> Dict[str, dict]:
    """{field name: rc1 field} — market context of `sym` for the signal at session `D`, entry-bar close `T` (§2.3).

    Raises on a bad symbol, a `D` that is not a session inside the calendar tables, or a `T` that is not a moment on
    `D` (ET). Never fetches, never writes; frames and stores are read as handed in."""
    s = str(sym or "").strip().upper()
    if not s:
        raise ValueError("sym must be a non-empty symbol")
    day = SS.check_covered(SS.as_day(D))
    if not SS.is_session(day):
        raise SS.CalendarError(f"{day.isoformat()} is not a session")
    t = SS.parse_ts(T)
    if t is None:
        raise ValueError(f"T must be a moment, not {T!r}")
    if t.astimezone(SS.ET).date() != day:
        raise ValueError(f"T {t.isoformat()} is not on session {day.isoformat()} (ET)")
    frames = frames if isinstance(frames, dict) else {}
    stores = stores if isinstance(stores, dict) else {}
    splits = stores.get("splits") if isinstance(stores.get("splits"), dict) else None

    out: Dict[str, dict] = {}
    stock = _Leg(s, frames.get(s), day)
    benches = {b: _Leg(b, frames.get(b), day) for b in C.INDEX_BENCHMARKS}

    for b in C.INDEX_BENCHMARKS:
        out[f"mkt.{_BENCH_FIELD[b]}.trend"] = _trend(f"mkt.{_BENCH_FIELD[b]}.trend", benches[b], day)
    out.update(_stored(stores, t))

    sec_fields, etf, etf_reason, sec_inputs = _sector(s, stores)
    out.update(sec_fields)
    etf_leg = None
    if etf:
        meta = frames.get(etf)
        etf_leg = _Leg(etf, meta, day)
        if meta is None:
            etf_leg, etf_reason = None, "etf_missing"

    for w in C.EXCESS_WINDOWS:
        for b in C.INDEX_BENCHMARKS:
            name = f"rs.excess_{int(w)}.{_BENCH_FIELD[b]}"
            out[name] = _excess(name, stock, benches[b], None, int(w), day, splits)
        name = f"rs.excess_{int(w)}.sector"
        if etf_leg is not None and not etf_leg.ok and etf_leg.reason == "no_cached_frame":
            out[name] = _excess(name, stock, None, "etf_missing", int(w), day, splits, extra=sec_inputs)
        else:
            out[name] = _excess(name, stock, etf_leg, etf_reason, int(w), day, splits, extra=sec_inputs)

    out["rs.beta_60"] = _beta(stock, benches[C.BETA_BENCH], day, splits)
    out["rs.weekly_1w"] = S.field("rs.weekly_1w", None, kind="measured", source=SRC_WEEKLY, as_of=None,
                                  reason="engine_not_landed", inputs={"wired_by": "WP-4"})
    out["sector.below_50"] = _below_50(etf_leg, etf_reason if etf_leg is None else None, day, sec_inputs)
    out.update(_peers(s, day, frames, stores, splits))
    return S.check_row(out)
