"""🥇 Luk ↓ shorts — how often each daily short test is TRUE (BUILD SPEC luk-shorts §3.9, 2026-12-22).

Ajay 2026-12-22: "Luk has a new video now can you check if he has any new fórmulas or updates and update our tab please
i think he is also shorting stocks now not just bullish"

COUNTS ONLY. This script prints how often a daily rule of the short section is TRUE; it is not a study, ranks nothing,
and says nothing about whether a short pays (no outcome is computed, so no CI or placebo applies). Every number of a
rule is read from `chart_maps.luk.constants` by name.

READ ONLY by construction: the Mongo price cache through `sepa.prices.bulk_cached_frames` (one find, never a fetch)
and the `luk_daily` docs of one session through a find. No provider call, no write anywhere, no push, no broker.

What it prints (one block each):
  1. ETFs — for every short-side ETF chart (LUK_SHORT_ETFS), its inverse vehicles (LUK_SHORT_VEHICLES) and the two
     index charts (LUK_INDEX_SYMBOLS): the sessions on which the parabolic size (% above the weekly LUK_WEEKLY_EMA EMA,
     the week in progress counted, ÷ the LUK_ADR_SESSIONS-session ADR, rounded 2) was at or over LUK_PARABOLIC_ADR_MULT,
     over the last --etf-sessions closed sessions, with the maximum and the last value.
  2. Names — over the names with daily facts stored for --session: the name-days at or over the mark over the last
     LUK_SHORT_BREAK_LOOKBACK_SESSIONS closes, the names at the mark at the last close, and the names at it on any of
     those days.
  3. The pullback daily test — lost the daily LUK_SHORT_BREAK_EMA EMA within LUK_SHORT_BREAK_LOOKBACK_SESSIONS
     sessions, the daily 9 EMA falling and under the 21 (LUK_SHORT_PULLBACK_EMAS) — TRUE for how many names at the
     last close.
  4. Tiers — the tier stored on file vs `tiers.tier_of` on the close vs the 50 / 150 EMA (LUK_TIER_EMAS), when the
     build's tiers module serves that rule.

Facts are re-derived here from closed daily bars with the house engines (`ema_frames.resample_ohlcv` / `ema_values`,
`orderflow.signals.ema`, `sepa.adr.adr_pct`, `daily.closed_before`) because the counts run over past sessions that the
stored facts do not hold. The main session pins this multiple equal to the built `ext_w9_adr` fact.

RUN (after the close, single run, never a loop):
  docker exec -i -w /app -e PYTHONPATH=/app cheetah-market-app-api-1 python scripts/luk_short_frequency.py --session 2026-12-22
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DEFAULT_ETF_SESSIONS = 400      # the report window per ETF chart (a window to print, not a rule)
DEFAULT_MIN_BARS = 60           # a name is counted only with this many closed daily bars (the report floor, not a rule)
TIER_KEYS = ("lead", "mediocre", "lag", None)


def params() -> dict:
    """Every number of a rule, read from the constants by name (never typed here)."""
    from chart_maps.luk import constants as LC
    e9, e21 = LC.LUK_SHORT_PULLBACK_EMAS
    return {
        "mult": LC.LUK_PARABOLIC_ADR_MULT,
        "weekly_ema": LC.LUK_WEEKLY_EMA,
        "adr_n": LC.LUK_ADR_SESSIONS,
        "look": LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS,
        "break_ema": LC.LUK_SHORT_BREAK_EMA,
        "ema_fast": e9,
        "ema_slow": e21,
        "etfs": tuple(dict.fromkeys(tuple(LC.LUK_SHORT_ETFS) + tuple(LC.LUK_SHORT_VEHICLES.values())
                                    + tuple(LC.LUK_INDEX_SYMBOLS))),
        "tier_emas": tuple(LC.LUK_TIER_EMAS),
        "tier_rule": LC.LUK_TIER_RULE,
    }


def cut(df, session):
    """Closed daily rows dated strictly before `session` (the package's own cut)."""
    from chart_maps.luk import daily as DA
    if df is None or len(df) == 0:
        return df
    return DA.closed_before(df.sort_index(), session)


def ext_mult(df, p: dict) -> Optional[float]:
    """((close / weekly EMA − 1) × 100) ÷ ADR at the frame's LAST row, rounded 2; None when either is missing or ≤ 0."""
    from chart_maps import ema_frames as EF
    from sepa.adr import adr_pct
    if df is None or len(df) == 0:
        return None
    w = EF.resample_ohlcv(df, "weekly")
    if w is None or len(w) < p["weekly_ema"]:
        return None
    vals = EF.ema_values([float(x) for x in w["close"]], span=p["weekly_ema"], min_periods=p["weekly_ema"])
    we = vals[-1] if vals else None
    adr = adr_pct(df, p["adr_n"])
    if we is None or adr is None or we <= 0 or adr <= 0:
        return None
    c = float(df["close"].iloc[-1])
    return round(float(((c / we - 1) * 100) / adr), 2)


def below_sessions(close, line, span: int) -> int:
    """Consecutive closes strictly under `line`, ending at the last close; only bars where the EMA has `span` closes."""
    n = 0
    for i in range(len(close) - 1, span - 2, -1):
        if close.iloc[i] < line.iloc[i]:
            n += 1
        else:
            break
    return n


def pullback_ctx(df, p: dict) -> Optional[bool]:
    """The pullback short's daily test at the frame's last row; None when the frame is too short to judge."""
    from orderflow.signals import ema
    if df is None or len(df) < max(p["break_ema"], p["ema_fast"] + 1, p["ema_slow"]):
        return None
    close = df["close"].astype(float)
    fast, slow, brk = ema(close, p["ema_fast"]), ema(close, p["ema_slow"]), ema(close, p["break_ema"])
    lost = 1 <= below_sessions(close, brk, p["break_ema"]) <= p["look"]
    return bool(lost and fast.iloc[-1] < slow.iloc[-1] and fast.iloc[-1] < fast.iloc[-2])


def new_tier(facts: dict, p: dict) -> tuple:
    """(ok, tier) — the build's `tiers.tier_of` on the close vs the 50 / 150 EMA; ok False when the tiers module does
    not serve that rule yet (keyword call, so the old 9 / 21 / 50 signature can never be fed the new inputs)."""
    from chart_maps.luk import tiers as TI
    lo, hi = p["tier_emas"]
    try:
        return True, TI.tier_of(close=facts.get("close"), ema50=facts.get(f"ema{lo}"), ema150=facts.get(f"ema{hi}"))
    except TypeError:
        return False, None


def tier_counts(facts_list: list, p: dict) -> dict:
    """Tier on file vs the build's rule over the same names; `lose` = had a tier on file and has none now."""
    on_file: Counter = Counter()
    rebuilt: Counter = Counter()
    ok_all, lose, lose_lead = True, 0, 0
    for f in facts_list:
        old = f.get("tier") if f.get("tier") in TIER_KEYS else None
        on_file[old] += 1
        ok, new = new_tier(f, p)
        ok_all = ok_all and ok
        rebuilt[new] += 1
        if old is not None and new is None:
            lose += 1
            lose_lead += 1 if old == "lead" else 0
    return {"n": len(facts_list), "on_file": dict(on_file), "rebuilt": dict(rebuilt) if ok_all else None,
            "lose": lose if ok_all else None, "lose_lead": lose_lead if ok_all else None}


def etf_block(frames: dict, p: dict, session: str, n_sessions: int, min_bars: int) -> list:
    rows = []
    for s in p["etfs"]:
        df = cut(frames.get(s), session)
        if df is None or len(df) == 0:
            rows.append({"symbol": s, "rows": 0, "judged": 0, "hits": [], "max": None, "last": None})
            continue
        vals = []
        for k in range(max(min_bars, len(df) - n_sessions), len(df) + 1):
            m = ext_mult(df.iloc[:k], p)
            if m is not None:
                vals.append((df.index[k - 1].date().isoformat(), m))
        rows.append({"symbol": s, "rows": len(df), "judged": len(vals),
                     "hits": [v for v in vals if v[1] >= p["mult"]],
                     "max": max(vals, key=lambda v: v[1]) if vals else None,
                     "last": vals[-1] if vals else None})
    return rows


def names_block(frames: dict, names: list, p: dict, session: str, min_bars: int) -> dict:
    out = {"stored": len(names), "framed": 0, "judged": 0, "name_days": 0, "hit_days": 0, "at_last": 0,
           "names_ever": 0, "pullback_true": 0, "pullback_judged": 0}
    for s in names:
        df = cut(frames.get(s), session)
        if df is None or len(df) == 0:
            continue
        out["framed"] += 1
        if len(df) < min_bars:
            continue
        out["judged"] += 1
        hit_any = False
        for k in range(len(df) - p["look"] + 1, len(df) + 1):
            m = ext_mult(df.iloc[:k], p)
            if m is None:
                continue
            out["name_days"] += 1
            if m >= p["mult"]:
                out["hit_days"] += 1
                hit_any = True
                out["at_last"] += 1 if k == len(df) else 0
        out["names_ever"] += 1 if hit_any else 0
        c = pullback_ctx(df, p)
        if c is not None:
            out["pullback_judged"] += 1
            out["pullback_true"] += 1 if c else 0
    return out


NO_HANDLE = "no Mongo handle — nothing counted"


def daily_handle(store):
    """The luk_daily handle, or None when there is no store or no Mongo (LukStore.coll answers None then)."""
    if store is None:
        return None
    from chart_maps.gajjala import store as GS
    return store.coll(GS.DAILY)


def stored_facts(store, session: str) -> Optional[dict]:
    """{SYM: facts} of the session's luk_daily docs holding real facts (a find; nothing written). None when there is
    no Mongo handle."""
    c = daily_handle(store)
    if c is None:
        return None
    out = {}
    for d in c.find({"date": session}, {"symbol": 1, "facts": 1}):
        sym = str(d.get("symbol") or "").upper()
        if sym and isinstance(d.get("facts"), dict):
            out[sym] = d["facts"]
    return out


def main(session: str, *, etf_sessions: int = DEFAULT_ETF_SESSIONS, min_bars: int = DEFAULT_MIN_BARS,
         p: Optional[dict] = None, store=None, frames_fn: Optional[Callable] = None,
         out: Callable = print) -> dict:
    """Print the four blocks for `session` and return them as a dict."""
    p = p or params()
    if frames_fn is None:
        from sepa import prices
        frames_fn = prices.bulk_cached_frames
    if store is None:
        from chart_maps.luk import store as LS
        store = LS.default()
    res = {"session": session, "params": {k: v for k, v in p.items() if k != "etfs"}}
    if daily_handle(store) is None:
        out(NO_HANDLE)
        res["error"] = NO_HANDLE
        return res

    out(f"== 🥇 Luk ↓ shorts — counts only, session {session} (closed daily bars before it); nothing here says a short "
        "pays")
    etf = etf_block(frames_fn(list(p["etfs"])), p, session, etf_sessions, min_bars)
    res["etfs"] = etf
    out(f"== 1. ETF charts: sessions at or over {p['mult']:g}x the ADR above the weekly {p['weekly_ema']} EMA "
        f"(last {etf_sessions} closed sessions)")
    for r in etf:
        out(f"{r['symbol']}: rows {r['rows']} · judged {r['judged']} · at or over {len(r['hits'])} {r['hits']} · "
            f"max {r['max']} · last {r['last']}")

    facts = stored_facts(store, session) or {}
    names = sorted(facts)
    nb = names_block(frames_fn(names), names, p, session, min_bars)
    res["names"] = nb
    out(f"== 2. Names with daily facts stored for {session}: {nb['stored']} · with a cached frame {nb['framed']} · "
        f"judged (≥ {min_bars} closed bars) {nb['judged']}")
    out(f"name-days over the last {p['look']} closes {nb['name_days']} · at or over {p['mult']:g}x {nb['hit_days']} · "
        f"at the last close {nb['at_last']} · names at it on any of those days {nb['names_ever']}")
    out(f"== 3. Pullback daily test (lost the daily {p['break_ema']} EMA within {p['look']} sessions, the "
        f"{p['ema_fast']} EMA falling and under the {p['ema_slow']}): TRUE for {nb['pullback_true']} of "
        f"{nb['pullback_judged']} names at the last close")

    tc = tier_counts([facts[s] for s in names], p)
    res["tiers"] = tc
    out(f"== 4. Tiers over the {tc['n']} stored names — on file: {tc['on_file']}")
    if tc["rebuilt"] is None:
        out("by tiers.tier_of on the close vs the %s EMA: not served by this build's tiers module yet" %
            " / ".join(str(x) for x in p["tier_emas"]))
    else:
        out("by tiers.tier_of on the close vs the %s EMA (%s): %s · lose a tier %s (Lead on file %s)" % (
            " / ".join(str(x) for x in p["tier_emas"]), p["tier_rule"], tc["rebuilt"], tc["lose"], tc["lose_lead"]))
    return res


def _cli(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="READ ONLY — counts how often each daily rule of the 🥇 Luk short section is TRUE. Reads the Mongo "
                    "price cache (bulk_cached_frames, never a fetch) and luk_daily; no provider call, no write. Counts "
                    "only: it claims nothing about profit.")
    ap.add_argument("--session", required=True, help="YYYY-MM-DD — the session whose stored daily facts are counted; "
                                                     "bars dated before it are used")
    ap.add_argument("--etf-sessions", type=int, default=DEFAULT_ETF_SESSIONS,
                    help="closed sessions shown per ETF chart (default %(default)s)")
    ap.add_argument("--min-bars", type=int, default=DEFAULT_MIN_BARS,
                    help="closed daily bars a name needs to be counted (default %(default)s)")
    a = ap.parse_args(argv)
    res = main(a.session, etf_sessions=a.etf_sessions, min_bars=a.min_bars)
    return 1 if res.get("error") else 0


if __name__ == "__main__":
    raise SystemExit(_cli())
