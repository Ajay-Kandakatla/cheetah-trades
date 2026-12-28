"""Stored Explosive Growth discovery board (sales-growth order); no screen or provider run."""
from datetime import timedelta
from urllib.parse import quote

from common_watch import frames as FR, schema as SC, states as ST

def stamp(now):
    return int(now.timestamp() // 900)

def read(now, reader=None):
    if reader is None:
        from growth.tracker import board
        reader = board
    doc = reader()
    if not isinstance(doc, dict) or not isinstance(doc.get("rows"), list):
        raise SC.SourceUnreadable("growth board unavailable")
    fields = ("symbol", "sales_growth_pct", "q_eps_growth_pct", "sector", "warnings", "as_of")
    return {"built_at": doc.get("built_at"), "rows": [{k: r.get(k) for k in fields} for r in doc["rows"] if isinstance(r, dict)]}

def judge(raw, now):
    built = ST.aware(raw.get("built_at"))
    # Mongo drivers may return UTC-naive datetimes. This document's writer explicitly uses UTC.
    if built is None and hasattr(raw.get("built_at"), "replace"):
        from datetime import datetime, timezone
        if isinstance(raw["built_at"], datetime):
            built = raw["built_at"].replace(tzinfo=timezone.utc)
    if built is None or built > now:
        return SC.judged(status="no_data", status_text="no dated stored growth board")
    fresh = now - built <= timedelta(days=7)
    rows = []
    for i, r in enumerate(raw["rows"], 1):
        sym = FR.clean_symbol(r.get("symbol"))
        if not sym:
            continue
        sales, eps = FR.num(r.get("sales_growth_pct")), FR.num(r.get("q_eps_growth_pct"))
        rank = f"Source rank {i} · sales growth"
        ev = [{"key": key, "label": label, "ok": None, "value": None if val is None else f"{val:+.1f}%"}
              for key, label, val in (("sales", "Sales YoY", sales), ("eps", "Quarterly EPS YoY", eps))]
        ev.append({"key": "sector", "label": "Sector", "ok": None, "value": r.get("sector")})
        row_date = FR.day(r.get("as_of"))
        ev.append({"key": "date", "label": "Source row data date", "ok": None,
                   "value": row_date.isoformat() if row_date else "unknown"})
        rows.append(SC.row(symbol=sym, setup_key=f"{sym}|growth", setup_words=rank,
                           state="watching", state_label="Growth watch" if fresh else "Stale growth watch",
                           hold="long term", as_of=built.isoformat(), why_not=["research only"],
                           evidence=ev, unknown=[label for _, label, val in (("sales", "Sales YoY", sales),
                                                                             ("eps", "Quarterly EPS YoY", eps)) if val is None],
                           plan_note=" · ".join(str(w) for w in (r.get("warnings") or [])) or rank,
                           chart=SC.chart("link", f"/sepa/{quote(sym, safe='')}?tab=analysis", "1D", "Daily context · open SEPA")))
    return SC.judged(status="last_session" if fresh else "stale", read_at=FR.et_iso(built),
                      trade_date=built.date().isoformat(), rows=rows,
                      status_text=f"{'Weekly' if fresh else 'Stale weekly'} growth board built {built.date().isoformat()}",
                      coverage={"n": len(rows), "of": None, "text": f"{len(rows)} stored growth names"},
                      empty_text="No names in the stored growth list",
                      notes=["Source order is richest sales growth first, not return rank. No entry signal."])
