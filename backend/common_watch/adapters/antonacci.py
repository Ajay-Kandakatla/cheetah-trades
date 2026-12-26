"""Common Watch, Antonacci Top 10 to watch (review build, 2026-12-26).

The Antonacci tab's own answer (`sepa.antonacci.build.build_reply`, key `top_watch`), cut to its ten rows. It reads cached
bars and stored splits; it writes and fetches nothing. Behind the tab's own switch: off = "not running", nothing is read.

WATCH ONLY, WHATEVER THE TAG SAYS. The fund's holdings, the Treasury bill and the split history are not proven for these
rows, so no row is ever armed or confirmed and none can hold a top slot, a "Ready" tag included. A tag this file does not
know (the wording changes on a later branch) reads "Watch only" as well. A row whose setup already broke out is
"observed": it happened at a close, nothing here checked it live.

ASKED ONLY WHEN THE MINERVINI LIST IS HELD (`sst.held_entry`): called while that list is cold, the build runs once
without setups and once again after. When the held list is for another session, the reply could only refuse, so it is
not asked and the source reads stale."""
from dataclasses import replace
from datetime import datetime
import time
from types import SimpleNamespace
from typing import Optional
from urllib.parse import quote

from common_watch import constants as CC
from common_watch import frames as FR
from common_watch import schema as SC

KEEP = ("rank", "symbol", "group", "fund", "group_note", "buy_above", "stop", "risk_pct", "mom_12_1", "setup", "rule",
        "setup_state", "status", "missing", "tag", "holding", "deal_ok", "deal_text", "split_ok", "split_text",
        "bill_ok", "bill_text", "holdings_ok", "holdings_text")          # the last four are absent on this base
OFF = "not running: switched off on the server"
WAITS = "waits for the Minervini list"
LABEL_WATCH, LABEL_DEAL, LABEL_ALMOST = "Watch only", "Needs a deal check", "watching"
BROKE_OUT = "broke out at the close, no live check here"
NO_HOLDINGS, NO_BILL = "fund holdings not verified", "Treasury bill not checked"


def _reply(now: datetime) -> dict:
    """The tab's own answer. Its first read asks the Minervini memo, which starts that whole build again once the list is
    past its time; then the held list is handed in instead, so an open page rebuilds nothing."""
    from common_watch.adapters import sst
    from sepa.antonacci import build as AB
    from sepa.short_term import build as SB
    held = sst.held_entry(now)
    if held is None or time.time() - float(held.get("built_ts") or 0) < SB._ttls()[0]:
        return AB.build_reply(now=now)
    return AB.build_reply(now=now, readers=replace(
        AB.default_readers(), sst=lambda _now: {"state": SB.STATE_READY, "entry": held, "reason": None}))


def default_readers() -> SimpleNamespace:
    from common_watch.adapters import sst
    from sepa.antonacci import build as AB
    from sepa.antonacci import constants as K
    from sepa.antonacci import market as MK
    return SimpleNamespace(on=K.antonacci_on, held=sst.held_entry, last_session=sst.last_session_iso,
                           market=MK.house_market_state, files_key=AB._files_key, splits_key=AB._splits_key,
                           reply=_reply)


def stamp(now: datetime, rd=None) -> tuple:
    rd = rd or default_readers()
    if not rd.on():
        return (False,)
    return (True, (rd.held(now) or {}).get("built_ts"), rd.market()["state"], rd.files_key(), rd.splits_key(),
            rd.last_session(now))


def read(now: datetime, rd=None) -> dict:
    from sepa.antonacci import build as AB
    from sepa.antonacci import top_watch as TW
    rd = rd or default_readers()
    if not rd.on():
        return {"on": False}
    held = rd.held(now)
    if held is None:
        raise SC.StillBuilding(WAITS)
    if held.get("session") != rd.last_session(now):
        return {"on": True, "waits": True, "as_of": held.get("session"), "sst_as_of": held.get("as_of")}
    reply = rd.reply(now)
    if reply.get("state") != AB.STATE_READY:
        raise SC.SourceUnreadable(str(reply.get("reason") or "unknown"))
    top = reply.get("top_watch") or {}
    reason = top.get("reason")
    if reason is not None and reason != TW.NONE_LEFT:
        if str(reason).startswith(TW.SST_NOT_READY):
            raise SC.StillBuilding(WAITS)
        raise SC.SourceUnreadable(str(reason))
    if "rows" not in top:
        raise SC.SourceUnreadable("no Top 10 block in the reply")
    return {"on": True, "waits": False, "as_of": top.get("as_of"), "sst_as_of": (reply.get("sst") or {}).get("as_of"),
            "read_at": reply.get("built_at"), "rows": [{k: r[k] for k in KEEP if k in r} for r in top["rows"]],
            "pool_n": top.get("pool_n"), "n_pass": (top.get("n_ready") or 0) + (top.get("n_almost") or 0),
            "market": (top.get("market") or {}).get("text")}


def _row(r: dict, close_day: Optional[str]) -> dict:
    from sepa import deal_status as DS
    from sepa.antonacci import top_watch as TW
    from sepa.short_term import filters as F
    sym, tag = r["symbol"], r.get("tag")
    deal_ok = r.get("deal_ok") is True
    label = LABEL_DEAL if tag == TW.TAG_DEAL or not deal_ok else LABEL_ALMOST if tag == TW.TAG_ALMOST else LABEL_WATCH
    out = r.get("setup_state") == F.BUY_READY
    why = [str(x) for x in r.get("holding") or [] if x != TW.SETUP_DONE] + ([BROKE_OUT] if out else [])
    unknown = [] if r.get("split_ok") is True else [r.get("split_text") or TW.SPLIT_NOT_PROVEN]
    if r.get("holdings_ok") is not True:
        unknown.append(NO_HOLDINGS)
    if r.get("bill_ok") is not True:
        unknown.append(r.get("bill_text") or NO_BILL)
    mom, stop = FR.num(r.get("mom_12_1")), FR.num(r.get("stop"))
    ev = [{"key": "mom_12_1", "label": "12-1 return above SPY", "ok": True,
           "value": None if mom is None else f"{mom * 100:+.0f}%"},
          {"key": "group", "label": f"{r.get('group')} fund in trend ({r.get('fund')})", "ok": True,
           "value": r.get("group_note")},
          {"key": "setup", "label": "setup done", "ok": r.get("status") == TW.READY, "value": r.get("missing")}]
    return SC.row(
        setup_key=f"{sym}|antonacci|{r.get('rule')}", strategy=CC.ANTONACCI, setup=r.get("rule"),
        setup_words=r.get("setup"), symbol=sym, playbook=CC.PLAYBOOK[CC.ANTONACCI], hold="swing",
        state="observed" if out else "watching", state_label=label, native_state=tag, trigger=FR.num(r.get("buy_above")),
        trigger_word="buy above", stop=stop, risk_pct=FR.num(r.get("risk_pct")),
        exit_text=None if stop is None else f"Stop {FR.px(stop)}. No target rule on file.", evidence=ev,
        met=sum(e["ok"] for e in ev), checks=len(ev),
        missing=([str(r["missing"])] if r.get("missing") else []) + ([] if deal_ok else ["deal check"])
        + [FR.NO_STABLE_ID], why_not=why, unknown=unknown,
        deal={"status": DS.CLEAR_REVIEWED if deal_ok else DS.NOT_CHECKED,
              "text": r.get("deal_text") or DS.TEXT[DS.CLEAR_REVIEWED if deal_ok else DS.NOT_CHECKED],
              "checked_on": None},
        as_of=FR.close_iso(close_day),
        chart=SC.chart("antonacci", f"/sepa/antonacci/stock/{quote(sym, safe='')}", FR.FRAME_DAILY,
                       FR.FRAME_DAILY_LABEL))


def judge(raw: dict, now: datetime) -> dict:
    from common_watch.adapters import sst
    if not raw.get("on"):
        return SC.judged(status="not_running", status_text=OFF, coverage={"n": None, "of": None, "text": "nothing read"})
    want = sst.last_session_iso(now)
    through = raw.get("sst_as_of") or raw.get("as_of")
    if raw.get("waits"):
        return SC.judged(status="stale", trade_date=through,
                         status_text=f"stale: {WAITS}, bars through {FR.mmdd(through)}, {FR.mmdd(want)} is missing")
    fresh = want is not None and raw.get("as_of") == want and through == want
    rows, pool, n_pass = raw["rows"], raw.get("pool_n"), raw["n_pass"]
    cov = f"{n_pass:,} pass, {len(rows)} listed"
    if isinstance(pool, int):
        cov = f"{pool:,} stocks in its groups, {cov}"
    return SC.judged(
        status="last_session" if fresh else "stale", trade_date=through, read_at=FR.et_iso(raw.get("read_at")),
        status_text=f"bars through {FR.mmdd(through)}" if fresh
        else f"stale: bars through {FR.mmdd(through)}, {FR.mmdd(want)} is missing",
        coverage={"n": pool, "of": pool, "text": cov}, rows=[_row(r, through) for r in rows],
        notes=[raw["market"]] if raw.get("market") else [])
