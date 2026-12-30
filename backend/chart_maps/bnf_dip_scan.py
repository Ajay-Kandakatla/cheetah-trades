"""🔄 Scan now on the 🇯🇵 BNF 25-day dip tab (2026-12-10). 🔴 Outside Gajjala. Display control only.

Ajay 2026-12-10: "Can you give me a scan button on BNF page please".

What a tap does: ONE background build of the tab's CURRENT memo key through `bnf_dip_tab._warm` (the tab's own engine
and single-flight), skipping only MEMO_TTL_SEC. A build re-reads the cached CLOSED daily bars of every name in the
independent stock cache — no fetch from a data provider, no write, no alert, no order. Inside one (session, scan) a rebuild reads
the same names and the same closed bars, so the answer line says what the build changed against the one before it
("no change — the same N rows" when nothing moved).

This module holds the button's policy and words only. It is the ONLY reader of GC.ON_DEMAND_REUSE_SEC (Ajay
2026-10-15 K4, the 🚩 scan-now reuse window; the 🥇 Luk tab reads it too) — HIS CALL #2: a Gajjala constant read by an
outside-Gajjala module; the alternative with no Gajjala import is FAL.FAIL_RETRY_SEC. `bnf_dip_tab` stays free of any
Gajjala import (its T11 pin). Every string that carries a number is built at CALL time.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Optional

from chart_maps import bnf_dip_tab as BT
from chart_maps.gajjala import constants as GC      # ONE number, pacing only: ON_DEMAND_REUSE_SEC (Ajay K4) — HIS CALL #2

API_PATH = BT.API_PATH + "/scan"
SCAN_LABEL = "\U0001F504 scan now"                  # == gajjala.tab.RESCAN_LABEL (test-pinned; that module is not imported)
STATES = ("started", "waiting", "reused", "refused")
BLOCK_STATES = ("idle", "scanning", "failed")
CHANGES = ("first", "same", "moved")
RESPONSE_KEYS = ("state", "text", "change", "built_at", "expected_as_of", "poll_sec")
BLOCK_KEYS = ("label", "title", "state", "text", "change", "built_at", "started_at", "fold", "fault", "stalled")

FIRST_CLAUSE = "first build for these closes — nothing to compare with"
FAULT_TEXT = "\U0001F504 the scan request got no answer — the table shows the last build"
STALLED_TEXT = "\U0001F504 no finished build was seen — this page stopped checking. Tap again to check."
NOT_STARTED_TEXT = "\U0001F504 the scan could not start — the table shows the last build"
NO_BUILD_TEXT = "\U0001F504 no build yet"


def reuse_sec() -> int:
    """The reuse window, read at CALL time — the only reader of GC.ON_DEMAND_REUSE_SEC."""
    return int(GC.ON_DEMAND_REUSE_SEC)


def poll_sec() -> int:
    return int(BT.WARM_RETRY_SEC)


def _now(now: Optional[datetime]) -> datetime:
    return now if now is not None else datetime.now(BT.KL.ET)


def _rows_words(n) -> str:
    n = int(n or 0)
    if n == 0:
        return "no rows"
    if n == 1:
        return "1 row"
    return f"{n:,} rows"


def change_text(delta, *, built: bool, now: datetime) -> tuple:
    """(kind | None, clause | None). kind in CHANGES; None when no build of the current key is held (or its delta is
    unknown — the caller passes built=False then)."""
    if not built:
        return None, None
    if not isinstance(delta, dict):
        return "first", FIRST_CLAUSE
    rows = _rows_words(delta.get("rows"))
    prev = BT.when_text(delta.get("prev_built_ts"), now=now)
    scan = "" if delta.get("same_scan") else " (the scan before)"
    a, r, c = (len(delta.get(k) or []) for k in ("added", "removed", "changed"))
    h = int(delta.get("held_changed") or 0)
    if a == r == c == 0 and h == 0:
        return "same", f"no change — the same {rows} as the build at {prev}{scan}"
    head = f"{a} in, {r} out, {c} changed" if (a or r or c) else f"the same {rows}"
    if h > 0:
        head += f" · {h} not-read changed"
    return "moved", f"{head} — against the build at {prev}{scan}"


def _failed_last(st: dict) -> bool:
    """The newest event of the current key is a FAILURE (a failure and no build after it)."""
    f = st.get("failed_ts")
    b = st.get("built_ts")
    return f is not None and (b is None or float(b) < float(f))


def _change(st: dict, now: datetime) -> tuple:
    """The current key's change (kind, clause); (None, None) when no build of it is held or its delta is unknown."""
    built = st.get("built_ts") is not None and bool(st.get("delta_known"))
    return change_text(st.get("delta"), built=built, now=now)


def _answer(state: str, text: str, *, change=None, built_at=None, expected=None, poll=None) -> dict:
    return {"state": state, "text": text, "change": change, "built_at": built_at, "expected_as_of": expected,
            "poll_sec": poll}


def request(now: Optional[datetime] = None) -> dict:
    """The POST's answer — EXACTLY RESPONSE_KEYS. Never raises. Order: a build of the session in flight -> waiting;
    the key's newest event a failure under the reuse window -> refused; a build under the reuse window -> reused;
    else rebuild() -> started (or waiting when another tap won the race)."""
    try:
        now = _now(now)
        st = BT.scan_state(now=now)
        reuse = reuse_sec()
        t = time.time()
        reads = st["reads"]
        built_at = BT.stamp_iso(st["built_ts"])
        expected = st["expected_as_of"]

        def _waiting(s: dict) -> dict:
            when = BT.when_text(s.get("started_ts"), now=now)
            if when:
                text = f"\U0001F504 a build started {when} is still running — this tap joined it ({reads})."
            else:
                text = f"\U0001F504 a build is still running — this tap joined it ({reads})."
            return _answer("waiting", text, built_at=built_at, expected=expected, poll=poll_sec())

        if st["running"]:
            return _waiting(st)
        if _failed_last(st) and (t - float(st["failed_ts"])) < reuse:
            when = BT.when_text(st["failed_ts"], now=now)
            return _answer("refused", (f"\U0001F504 the build at {when} failed — {st['failed_reason']}. Not re-run "
                                       f"yet: a tap under {reuse} s after a build is not re-run."),
                           built_at=built_at, expected=expected)
        if st["built_ts"] is not None and (t - float(st["built_ts"])) < reuse:
            kind, clause = _change(st, now)
            age = int(t - float(st["built_ts"]))
            when = BT.when_text(st["built_ts"], now=now)
            text = (f"\U0001F504 built {when} — {age} s ago, reused (a build under {reuse} s old is not re-run) · "
                    f"{reads}")
            return _answer("reused", text + (f" · {clause}" if clause else ""),
                           change=kind, built_at=built_at, expected=expected)
        if not BT.rebuild(now=now):
            return _waiting(BT.scan_state(now=now))
        s2 = BT.scan_state(now=now)
        when = BT.when_text(s2.get("started_ts") or t, now=now)
        text = f"\U0001F504 scanning… started {when} — {reads}."
        if st["held"]:
            text += " The table stays as it is until the build lands."
        return _answer("started", text, built_at=built_at, expected=expected, poll=poll_sec())
    except Exception:                                           # noqa: BLE001 — a tap is never a 500
        return _answer("refused", NOT_STARTED_TEXT)


def fold_lines() -> list:
    reuse = reuse_sec()
    roll = BT.roll_text()
    return [
        (f"{SCAN_LABEL} — one re-read of the cached closed daily bars of every known stock/ADR in the independent cache; this table is "
         "then rebuilt. No fetch from a data provider, no alert, no order."),
        BT.closed_bars_line(),
        ("A tap re-reads the stock reference and cached closed bars, so the result line may say “no change”. "
         f"Rows may move after cache refresh or the {roll} roll."),
        (f"One build per scan at a time: a tap while a build runs joins it and starts none. A build under {reuse} s "
         "old is not re-run."),
        (f"Without a tap the table is rebuilt when this tab is opened after the {roll} roll, or "
         f"once its build is over {BT.MEMO_TTL_SEC // 60} minutes old."),
    ]


def block(now: Optional[datetime] = None) -> dict:
    """The GET's owner-only scan block — EXACTLY BLOCK_KEYS. May raise (served() then drops the key)."""
    now = _now(now)
    st = BT.scan_state(now=now)
    reuse = reuse_sec()
    reads = st["reads"]
    built = st["built_ts"] is not None
    kind, clause = _change(st, now)
    if st["running"]:
        state = "scanning"
        when = BT.when_text(st["started_ts"], now=now)
        text = f"\U0001F504 scanning… started {when} — {reads}" if when else f"\U0001F504 scanning… — {reads}"
    elif _failed_last(st):
        state = "failed"
        text = (f"\U0001F504 the build at {BT.when_text(st['failed_ts'], now=now)} failed — "
                f"{st['failed_reason']}.")
        if st["held"]:
            text += " The table shows the build before it."
    else:
        state = "idle"
        text = (f"\U0001F504 built {BT.when_text(st['built_ts'], now=now)} · {reads}" + (f" · {clause}" if clause else "")
                if built else NO_BUILD_TEXT)
    title = (f"Re-read the cached closed daily bars of every scan name and rebuild this table — {reads}. No fetch, "
             f"no alert, no order. A build under {reuse} s old is not re-run.")
    return {"label": SCAN_LABEL, "title": title, "state": state, "text": text, "change": kind,
            "built_at": BT.stamp_iso(st["built_ts"]), "started_at": BT.stamp_iso(st["started_ts"]),
            "fold": fold_lines(), "fault": FAULT_TEXT, "stalled": STALLED_TEXT}


def served(*, owner: bool = False, now: Optional[datetime] = None) -> dict:
    """The GET's whole answer: the tab's payload (bnf_dip_tab.served, byte for byte) plus, for a house owner only, the
    `scan` block. A raising block leaves the table without the key. Never raises."""
    out = BT.served(now=now)
    if owner:
        try:
            out["scan"] = block(now=now)
        except Exception:                                       # noqa: BLE001
            pass
    return out
