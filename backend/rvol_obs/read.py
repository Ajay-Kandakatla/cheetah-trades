"""One stored daily frame -> one relative-volume read with its words (2026-12-30). No Mongo, no fetch, no clock.

The closed clean frame, the save-time rule, the scale guard and the close-location cut are the app's own (Oversold tab,
bars_ro, Down 40%, earnings); the number is rvol_obs.engine's. Every string that carries a number is built at call time.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional, Sequence

from chart_maps import bnf_dip as BD
from chart_maps import bnf_dip_tab as BT
from chart_maps import earnings as E
from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from mcp_rs import bars_ro as BR
from rvol_obs import engine as EN
from supply_demand import zone_store as ZS

NONE_TEXT = "unavailable"
CONTEXT_TEXT = {"up_high": "volume on an up day, closed near the high",
                "down_high": "volume on a down day, closed near the high",
                "down_low": "volume on a down day, closed near the low",
                "up_low": "volume on an up day, closed near the low",
                "mixed": "mixed"}
_SIDE_TEXT = {"up": "over the open", "down": "under the open", "flat": "at the open"}
# the engine's working keys that are not served
_ENGINE_ONLY = ("last_bar", "raw_rvol", "raw_prior")


def md(iso: str) -> str:
    """"2026-12-29" -> "12-29"."""
    return str(iso)[5:10]


def mult_text() -> str:
    return f"{EN.spike_mult():g}×"


def prior_days(as_of: date) -> list:
    """The vol_n() market days before `as_of`, oldest first."""
    return BT.session_days(as_of - timedelta(days=1), EN.vol_n())


def written_et(epoch) -> Optional[datetime]:
    """A record's save time in ET; None when it is missing, 0 or not a time (the price layer's own rule)."""
    if BR.is_bad_cached_at(epoch):
        return None
    try:
        return datetime.fromtimestamp(float(epoch), tz=BR.ET)
    except (OverflowError, OSError, ValueError):
        return None


def close_at(day: date) -> datetime:
    """The regular close of `day` in ET, half days included."""
    return datetime.fromtimestamp(BR.close_epoch(day), tz=BR.ET)


def _close_loc(good) -> Optional[float]:
    if good is None:
        return None
    last = good.sort_index().iloc[-1]
    return E.close_location(*(BD._fin(last.get(k)) for k in ("high", "low", "close")))


def _reason_words(r: dict, at: Optional[datetime], pair: Optional[dict]) -> str:
    day = md(r["as_of"])
    return {"short": lambda: f"{r['bars']} of {r['bars_need']} bars stored",
            "undated": lambda: "the price history is waiting for a refetch",
            "stale_bars": lambda: f"the last stored bar is {md(r['last_bar'])}, not {day}",
            "partial_bar": lambda: f"the {day} bar was saved at {at:%H:%M} ET, before the close",
            "scale_jump": lambda: OT.jump_text(pair),
            "no_volume": lambda: f"no volume on the {day} bar",
            "bad_average": lambda: f"a volume is missing in the {EN.vol_n()} sessions before it"}[r["reason"]]()


def _prior_words(r: dict) -> str:
    return {"prior_short": f"{r['bars']} of {EN.window_bars()} bars stored",
            "prior_missing": "no bar on that session",
            "prior_no_volume": "no volume on that bar",
            "prior_bad_average": "a volume is missing before it"}[r["prior_reason"]]


def _short_text(r: dict, at: Optional[datetime]) -> Optional[str]:
    if r["state"] == EN.OK:
        return None
    if r["reason"] == "short":
        return f"{NONE_TEXT} · {r['bars']} of {r['bars_need']} bars"
    if r["reason"] == "stale_bars":
        return f"{NONE_TEXT} · last bar {md(r['last_bar'])}"
    if r["reason"] == "partial_bar":
        return f"{NONE_TEXT} · bar saved {at:%H:%M}"
    return NONE_TEXT


def _mark_text(r: dict) -> Optional[str]:
    if r["crossed"]:
        return f"crossed {mult_text()}"
    if r["above"]:
        return f"{mult_text()} or more" if r["crossed"] is None else f"still {mult_text()} or more"
    return None


def _half_text(r: dict) -> Optional[str]:
    days = [md(r[k]) for flag, k in (("prior", "prior_as_of"), ("now", "as_of")) if r["half_day"][flag]]
    return " · ".join(f"{d} was a half day" for d in days) or None


def _body(r: dict, at: Optional[datetime], pair: Optional[dict]) -> str:
    """The hover's sentences, all but the same-time one."""
    if r["state"] != EN.OK:
        return f"Relative volume unavailable: {_reason_words(r, at, pair)}."
    n = EN.vol_n()
    out = [f"{md(r['as_of'])}: {r['volume']:,.0f} shares, {r['rvol']:.2f}× the average of the {n} sessions before it."]
    if not r["settled"]:
        out.append(f"Saved {at:%H:%M} ET, not final.")
    out.append(f"{md(r['prior_as_of'])}: " + (f"{r['prior_rvol']:.2f}×." if r["prior_reason"] is None
                                               else f"unavailable, {_prior_words(r)}."))
    if r["half_text"]:
        out.append(f"{r['half_text']}.")
    miss = r["window"]["missing"]
    if miss:
        out.append(f"{miss} of those {n} sessions {'has' if miss == 1 else 'have'} no bar, so the average reaches "
                   "further back.")
    traded = f"${r['dollar_turnover']:,.0f} traded (close × volume)"
    if r["float_turnover_pct"] is None:
        out.append(f"{traded}. Float turnover unavailable: no stored float.")
    else:
        out.append(f"{traded}, {r['float_turnover_pct']:.2f}% of the stored float "
                   f"({r['float_as_of'] or 'no date on it'}).")
    if r["context"] is not None:
        side = _SIDE_TEXT.get(r["close_vs_open"])
        out.append(f"Close at {r['close_loc_pct']:g}% of the day's range, {r['chg_pct']:+.2f}% against the prior close"
                   + (f", {side}." if side else "."))
    return " ".join(out)


def read_frame(df, *, written_epoch, cut: date, as_of: date, days: Sequence[date], half_days: frozenset,
               float_rec: Optional[dict] = None) -> dict:
    """The read of the session `as_of` from a STORED frame: bars dated on or after `cut` are dropped, `days` =
    prior_days(as_of). `written_epoch` = the record's `cached_at`.

    Every served key but the three `finish` adds; plus two working keys (`_raw` = the unrounded value, `_body` = the
    hover so far) that `finish` drops."""
    good = OT.clean_frame(ZS.drop_today(df, cut))
    at = written_et(written_epoch)
    pair = FAL._suspect(good.tail(EN.window_bars())) if good is not None else None
    fl = float_rec if isinstance(float_rec, dict) else {}
    r = EN.daily_read(good, as_of=as_of, prior_days=days, near_high=E.MIN_CLOSE_LOC,
                      bar=EN.bar_state(at, close_at(as_of), as_of), close_loc=_close_loc(good), half_days=half_days,
                      jump=pair is not None, float_shares=fl.get("shares"))
    ok = r["state"] == EN.OK
    r["written_at"] = f"{at:%Y-%m-%dT%H:%M}" if at is not None else None
    r["asof_text"] = f"as of {at:%H:%M}, not final" if ok and not r["settled"] else None
    r["text"] = _short_text(r, at)
    r["mark_text"] = _mark_text(r)
    r["float_as_of"] = fl.get("as_of") if r["float_turnover_pct"] is not None else None
    r["context_text"] = CONTEXT_TEXT.get(r["context"], NONE_TEXT)
    r["half_text"] = _half_text(r)
    body = _body(r, at, pair)
    out = {k: v for k, v in r.items() if k not in _ENGINE_ONLY}
    out["_raw"], out["_body"] = r["raw_rvol"], body
    return out


def finish(read: dict, minute_days: Optional[int], need: int) -> dict:
    """A new dict: the served read. `minute_days` = stored minute sessions out of `need` (None = could not be read)."""
    out = {k: v for k, v in read.items() if not k.startswith("_")}
    out["minute_days"] = minute_days
    if minute_days is None:
        out["minute_text"], tail = NONE_TEXT, ""
    else:
        out["minute_text"] = f"{minute_days} of {need}"
        tail = f", {minute_days} of {need} sessions stored" + (", no live minute bars" if minute_days >= need else "")
    out["title"] = f"{read['_body']} Same-time comparison: unavailable{tail}."
    return out
