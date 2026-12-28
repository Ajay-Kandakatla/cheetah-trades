"""Display-only preview of the existing owner Long Term board. No builder, provider or writes.

Weekly top lists are native-ranked *within* categories, not across them. Round-robin in
the source's category order is solely a preview selection, never an investment rank.
Pankaj's existing at-zone strip is watch context, not an order or a new signal.
"""
from datetime import timedelta
from zoneinfo import ZoneInfo
from urllib.parse import quote

from common_watch import frames as FR, schema as SC

def stamp(now):
    # The full existing owner read includes cached closes; do not repeat on the intraday poll.
    return int(now.timestamp() // 900)

def read(now, reader=None):
    if reader is None:
        from long_term_list.api import owner_payload
        reader = owner_payload
    reply = reader(now)
    state = reply.get("state")
    if state not in ("ready", "seed_only"):
        raise SC.SourceUnreadable("Long Term source unavailable")
    rows = []
    cats = reply.get("categories")
    if not isinstance(cats, list):
        raise SC.SourceUnreadable("weekly category list unavailable")
    zones = reply.get("zones") or {}
    # A saved-only cohort has no current weekly outcomes; the existing board remains accessible.
    if state == "ready":
        groups = []
        for cat in cats:
            top = cat.get("top")
            if cat.get("key") == "pankaj":
                top = zones.get("at_zone") or []
            if not isinstance(top, list):
                continue
            groups.append([(cat.get("label") or cat.get("key"), i + 1, r)
                           for i, r in enumerate(top) if isinstance(r, dict)])
        for i in range(max((len(g) for g in groups), default=0)):
            for group in groups:
                if i < len(group):
                    label, rank, r = group[i]
                    rows.append({"symbol": r.get("symbol"), "category": label, "rank": rank,
                                 "rank_text": r.get("rank_text"), "zone_text": r.get("zone_text"),
                                 "new": r.get("new") is True, "zone_as_of": zones.get("as_of_text") if r.get("zone_text") else None})
    return {"state": state, "as_of": reply.get("as_of") or {}, "rows": rows,
            "category_count": len(cats)}

def expected_session(now):
    from long_term_list import constants as C, forward as FW
    et = now.astimezone(ZoneInfo("America/New_York"))
    current = FR.day(FW.last_trading_day_of_week(et.date()))
    hours = tuple(map(int, C.RUN_AFTER_ET.split(":")))
    if current and (et.date() > current or (et.date() == current and (et.hour, et.minute) >= hours)):
        return current
    return FR.day(FW.last_trading_day_of_week(et.date() - timedelta(days=7)))

def judge(raw, now):
    as_of = raw.get("as_of") or {}
    through = FR.day(as_of.get("session"))
    want = expected_session(now)
    known = raw.get("state") == "ready" and through is not None and want is not None and through <= now.date()
    if not known:
        return SC.judged(status="no_data", status_text="no current weekly list; open its saved board",
                         notes=["Saved list is not a current weekly result."])
    fresh = through == want
    rows = []
    for r in raw["rows"]:
        sym = FR.clean_symbol(r.get("symbol"))
        if not sym:
            continue
        category = str(r.get("category") or "weekly category")
        info = r.get("rank_text") or r.get("zone_text") or "source list order"
        ranks = f"Source position {r['rank']}: {info}"
        if r.get("zone_as_of"):
            ranks += f" · {r['zone_as_of']}"
        rows.append(SC.row(symbol=sym, setup_key=f"{sym}|long_term|{category}", setup_words=category,
                           state="watching", state_label="Weekly watch" if fresh else "Stale weekly watch",
                           hold="long term", as_of=None if r.get("zone_text") else FR.close_iso(through), why_not=["research only"],
                           evidence=[{"key": "source", "label": "Category selection", "ok": None, "value": ranks}],
                           plan_note=ranks + (" · new to source list" if r.get("new") else ""),
                           chart=SC.chart("link", f"/sepa/{quote(sym, safe='')}?tab=analysis", "1W", "Weekly context · open SEPA")))
    return SC.judged(status="last_session" if fresh else "stale", trade_date=through.isoformat(),
                      status_text=f"{'Weekly' if fresh else 'Stale weekly'} lists through {through.isoformat()}",
                      read_at=FR.et_iso(as_of.get("built_at_iso")), rows=rows,
                      coverage={"n": len({r["symbol"] for r in rows}), "of": None,
                                "text": f"{raw['category_count']} source categories · weekly preview"},
                      empty_text="No names in the current weekly lists",
                      notes=["Source-category order, one name per category per pass; no cross-category ranking. "
                             "Open the original tab for all saved names, weekly lists, changes and zones."])
