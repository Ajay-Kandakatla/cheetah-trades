"""Pounce C3 — shortability: borrow file, threshold list, SSR (spec_CDE rev 4 §C3 [C4] [C8] [C9]; HIS-A2).

THE ONLY Pounce file that names the house short-interest modules (house pins widened to exactly this file under
HC-C29). Every other Pounce module gets borrow / threshold-list / SSR facts through this file's return values.

Reads are READ-ONLY and never start the house workers: `snapshots()` calls each house read as payload(kick=False ...)
— Mongo reads only, never an outside call. `read()` / `available()` / `ssr_inferred()` are pure on injected snapshots.

`read(symbol, now, snaps)` — no qty. Order; each missing input refuses, unknown never reads as clear:
  1. borrow_unknown        the file is unread, older than BR.BR_STALE_MIN (or params.POUNCE_BORROW_MAX_AGE_MIN when
                           set), or the name reads "unknown" (borrow.lookup)
  2. not_in_borrow_file    "absent" — a name with no row is absent, never zero (borrow.py:30-31)
  3. borrow_fee_unknown    FEERATE "NA": the cost cannot be sized
  4. borrow_fee_cap        only when params.POUNCE_HARD_TO_BORROW_FEE_PCT is set (fee above it)
  5. sho_threshold_list    the name is on an exchange threshold list (params.POUNCE_REG_SHO_THRESHOLD "refuse");
     sho_threshold_unknown the lists are unread or incomplete — unknown is never "off"
  6. ssr_on / ssr_unknown  params.POUNCE_SSR: "Anything unproven reads unknown, never off" (ssr.py:22); a computed tag
                           counts as on
`available(borrow, qty)` — AFTER sizing, with the sized entry qty:
  7. not_shortable         AVAILABLE < qty, a ">N" floor counting as N (borrow.py:31-32). It never resizes.
`ssr_inferred(prev_close, bid, session_low)` — the Rule 201(b)(1)(i) proxy: bid or session low at or under
prev_close x (1 − SSR.SSR_TRIGGER_DROP_PCT/100). Any input missing → True (unknown reads as on).

All refusals are transient: a borrow file can refresh inside the window. A LOCATE is modeled as the borrow-file check
at decision time, with no locate fee (params.POUNCE_LOCATE_FEE_USD None). Recall: a real broker can recall shares;
not modeled. Python 3.9.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional
from zoneinfo import ZoneInfo

from short_interest import borrow as BR
from short_interest import reg_sho as RS
from short_interest import ssr as SSR
from trading.pounce import params as P
from trading.pounce.types import refusal

SOURCE_WORDS = "IBKR usa.txt (indicative)"
LOCATE_WORDS = "a locate is modeled as the borrow-file check at decision time; no locate fee (not modeled)"
RECALL_WORDS = "a real broker can recall shares; not modeled"
SNAP_KEYS = ("borrow_payload", "sho_payload", "ssr_payload", "read_at")

K_BORROW_UNKNOWN = "borrow_unknown"
K_NOT_IN_FILE = "not_in_borrow_file"
K_FEE_UNKNOWN = "borrow_fee_unknown"
K_FEE_CAP = "borrow_fee_cap"
K_SHO_LIST = "sho_threshold_list"
K_SHO_UNKNOWN = "sho_threshold_unknown"
K_SSR_ON = "ssr_on"
K_SSR_UNKNOWN = "ssr_unknown"
K_NOT_SHORTABLE = "not_shortable"
READ_KINDS = (K_BORROW_UNKNOWN, K_NOT_IN_FILE, K_FEE_UNKNOWN, K_FEE_CAP, K_SHO_LIST, K_SHO_UNKNOWN, K_SSR_ON,
              K_SSR_UNKNOWN)

SSR_TRIGGER_DROP_PCT = SSR.SSR_TRIGGER_DROP_PCT    # by name: 10, ssr.py:55, Rule 201(b)(1)(i)
_ET = ZoneInfo("America/New_York")


def borrow_max_age_min() -> int:
    """params.POUNCE_BORROW_MAX_AGE_MIN when set, else BR.BR_STALE_MIN (60, borrow.py:83) at call time (HC-C20)."""
    v = P.POUNCE_BORROW_MAX_AGE_MIN
    return int(BR.BR_STALE_MIN if v is None else v)


def days_per_year() -> int:
    """params.POUNCE_BORROW_DAYS_PER_YEAR when set, else BR.BR_DAYS_PER_YEAR (365, borrow.py:91) [C4]."""
    v = P.POUNCE_BORROW_DAYS_PER_YEAR
    return int(BR.BR_DAYS_PER_YEAR if v is None else v)


def _d(x) -> Optional[Decimal]:
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, Decimal):
        return x
    if isinstance(x, float):
        return Decimal(repr(x))
    return Decimal(x)


def _aware(t) -> bool:
    return isinstance(t, datetime) and t.tzinfo is not None and t.utcoffset() is not None


def _key(symbol) -> Optional[str]:
    syms = BR.clean_symbols([symbol]) if isinstance(symbol, str) else []
    return syms[0] if syms else None


def _r(kind: str, why: str) -> dict:
    return refusal(kind, why, transient=True)


# ───────────────────────────────────────────── the one read (Mongo only, never a worker start)
def snapshots(symbols, now: datetime, db) -> dict:
    """The injected read results for `read()`: the borrow file, the threshold lists (checked for `symbols`) and the
    SSR state, each through the house read with kick=False. A read that raises is None (reads unknown)."""
    if not _aware(now):
        raise ValueError("now must be timezone-aware")
    syms = BR.clean_symbols(list(symbols or []))
    out = {"read_at": now, "borrow_payload": None, "sho_payload": None, "ssr_payload": None}
    try:
        out["borrow_payload"] = BR.payload(kick=False, symbols=syms, db=db, now=now)
    except Exception:                                          # noqa: BLE001 — unread reads unknown
        out["borrow_payload"] = None
    try:
        out["sho_payload"] = RS.payload(kick=False, db=db, now=now, check=syms)
    except Exception:                                          # noqa: BLE001
        out["sho_payload"] = None
    try:
        out["ssr_payload"] = SSR.payload(kick=False, symbols=syms, db=db, now=now)
    except Exception:                                          # noqa: BLE001
        out["ssr_payload"] = None
    return out


def _same_session(read_at, now: datetime) -> bool:
    """The snapshot was read at or before `now`, on the same ET session date."""
    if not _aware(read_at):
        return False
    if read_at > now:
        return False
    return read_at.astimezone(_ET).date() == now.astimezone(_ET).date()


def _borrow_block(sym: str, now: datetime, bp) -> tuple:
    """(refusal or None, borrow dict or None) — steps 1–4."""
    if not isinstance(bp, dict) or bp.get("kind") != BR.KIND:
        return _r(K_BORROW_UNKNOWN, "the borrow file was not read"), None
    if bp.get("status") not in ("ok", "stale"):
        return _r(K_BORROW_UNKNOWN, "the borrow file is unread (status %s)" % bp.get("status")), None
    file = bp.get("file") or {}
    first = RS._parse_iso(file.get("first_read_at"))
    if first is None:
        return _r(K_BORROW_UNKNOWN, "the borrow file has no read time"), None
    age_sec = (now - first).total_seconds()
    if age_sec < 0:
        return _r(K_BORROW_UNKNOWN, "the borrow file is stamped after now"), None
    limit_min = borrow_max_age_min()
    if age_sec > limit_min * 60:
        return _r(K_BORROW_UNKNOWN, "the borrow file is %d min old (> %d min)" % (age_sec // 60, limit_min)), None
    item = (bp.get("items") or {}).get(sym)
    if not isinstance(item, dict):
        return _r(K_BORROW_UNKNOWN, "%s reads unknown in the borrow file" % sym), None
    state = item.get("state")
    if state == "absent":
        return _r(K_NOT_IN_FILE, "%s is not in the borrow file (absent is not zero)" % sym), None
    if state != "listed":
        return _r(K_BORROW_UNKNOWN, "%s reads %s in the borrow file" % (sym, state)), None
    if item.get("fee_pct") is None:
        return _r(K_FEE_UNKNOWN, "%s is listed with no fee rate (NA): the cost cannot be sized" % sym), None
    avail = item.get("available")
    if avail is None:
        return _r(K_BORROW_UNKNOWN, "%s is listed with no share count" % sym), None
    fee = _d(item["fee_pct"])
    cap = P.POUNCE_HARD_TO_BORROW_FEE_PCT
    if cap is not None and fee > _d(cap):
        return _r(K_FEE_CAP, "%s borrow fee %s%% is above the cap %s%%" % (sym, fee, cap)), None
    borrow = {"symbol": sym, "source": SOURCE_WORDS, "file_stamp": file.get("stamp"),
              "file_first_read_at": file.get("first_read_at"), "read_at": file.get("read_at"),
              "fee_rate_annual": fee, "available": int(avail), "available_floor": bool(item.get("available_floor")),
              "days_per_year": days_per_year(), "locate": LOCATE_WORDS, "recall": RECALL_WORDS}
    return None, borrow


def _sho_state(sym: str, sp) -> str:
    if not isinstance(sp, dict):
        return "unknown"
    chk = sp.get("check")
    if not isinstance(chk, dict):
        return "unknown"
    st = chk.get(sym)
    return st if st in ("on", "off") else "unknown"


def _ssr_state(sym: str, xp) -> str:
    if not isinstance(xp, dict) or xp.get("kind") != SSR.KIND:
        return "unknown"
    item = (xp.get("items") or {}).get(sym)
    if isinstance(item, dict) and item.get("state") == "on":
        return "on"                                           # official or computed: both count as on
    st = (xp.get("states") or {}).get(sym)
    return st if st in ("on", "off") else "unknown"


def read(symbol, now: datetime, snaps) -> dict:
    """{ok, refusal, borrow}. No qty [C9]: fee, file, threshold list and SSR only."""
    if not _aware(now):
        return {"ok": False, "refusal": _r(K_BORROW_UNKNOWN, "now is not timezone-aware"), "borrow": None}
    sym = _key(symbol)
    if sym is None:
        return {"ok": False, "refusal": _r(K_BORROW_UNKNOWN, "unreadable symbol"), "borrow": None}
    snaps = snaps if isinstance(snaps, dict) else {}
    bad, borrow = _borrow_block(sym, now, snaps.get("borrow_payload"))
    if bad is not None:
        return {"ok": False, "refusal": bad, "borrow": None}
    fresh = _same_session(snaps.get("read_at"), now)
    sho = _sho_state(sym, snaps.get("sho_payload")) if fresh else "unknown"
    if sho == "on":
        return {"ok": False, "refusal": _r(K_SHO_LIST, "%s is on an exchange threshold list (HC-C22)" % sym),
                "borrow": None}
    if sho != "off":
        return {"ok": False, "refusal": _r(K_SHO_UNKNOWN, "the threshold lists are unread or incomplete for %s" % sym),
                "borrow": None}
    ssr = _ssr_state(sym, snaps.get("ssr_payload")) if fresh else "unknown"
    if ssr == "on":
        return {"ok": False, "refusal": _r(K_SSR_ON, "%s is under the SEC short-sale restriction (HC-C23)" % sym),
                "borrow": None}
    if ssr != "off":
        return {"ok": False, "refusal": _r(K_SSR_UNKNOWN, "the SSR state of %s is unproven: unknown reads as on" % sym),
                "borrow": None}
    return {"ok": True, "refusal": None, "borrow": borrow}


def available(borrow, qty) -> dict:
    """{ok, refusal}: AVAILABLE ≥ the SIZED entry qty (a '>N' floor counts as N). Never resizes."""
    if not isinstance(borrow, dict) or borrow.get("available") is None:
        return {"ok": False, "refusal": _r(K_BORROW_UNKNOWN, "no borrow read to check availability against")}
    if isinstance(qty, bool) or not isinstance(qty, int) or qty < 1:
        return {"ok": False, "refusal": _r(K_NOT_SHORTABLE, "no whole shares to borrow (qty %r)" % (qty,))}
    avail = int(borrow["available"])
    if avail < qty:
        floor_word = "at least " if borrow.get("available_floor") else ""
        return {"ok": False, "refusal": _r(K_NOT_SHORTABLE, "%s%d shares available to borrow < %d sized"
                                           % (floor_word, avail, qty))}
    return {"ok": True, "refusal": None}


def ssr_inferred(prev_close, bid, session_low) -> bool:
    """True when bid or session_low ≤ prev_close × (1 − SSR_TRIGGER_DROP_PCT/100). Any input None → True."""
    pc, b, lo = _d(prev_close), _d(bid), _d(session_low)
    if pc is None or b is None or lo is None or pc <= 0:
        return True
    line = pc * (Decimal(1) - _d(SSR_TRIGGER_DROP_PCT) / Decimal(100))
    return b <= line or lo <= line
