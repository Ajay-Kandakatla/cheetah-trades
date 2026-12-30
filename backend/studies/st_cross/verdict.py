"""The words, applied by code and never by hand (spec rev 2 §3.7). Pure: no price, no file.

The legs of `word` are ib_stats.verdict of the insider study with its NULL printed as "not shown" (critique C10) and its
"separates" as LEAD.
"""
from __future__ import annotations

from .stats import CLUSTERINGS

EDGE, LEAD, INVERTED, NOT_SHOWN, TOO_SMALL = "EDGE", "LEAD", "INVERTED", "not shown", "too_small"
ADDS, TAKES_AWAY = "adds", "takes away"


def _all_above(s) -> bool:
    return all((s.get(c) or {}).get("lo") is not None and s[c]["lo"] > 0 for c in CLUSTERINGS)


def _all_below(s) -> bool:
    return all((s.get(c) or {}).get("hi") is not None and s[c]["hi"] < 0 for c in CLUSTERINGS)


def _up(x) -> bool:
    return x is not None and x > 0


def word(b, *, balance_fails, robust, placebo, earlier, limits) -> tuple:
    """(word or None, why) for one arm × hold on the later half. `b` = stats.stat_block; `balance_fails` = the reasons of
    controls.balance_fails; `earlier` = {"XN", "XG"} means; `limits` = {glitch_share, min_n, min_clusters, beat}."""
    share = b.get("flagged_share")
    if share is not None and share > limits["glitch_share"]:
        return None, f"flagged share {100 * share:.1f}% over {100 * limits['glitch_share']:.0f}%: no verdict word"
    if balance_fails and b["trades"]:
        return None, "balance: " + "; ".join(balance_fails) + ": no verdict word"
    if min(b["trades"], b["names"]) < limits["min_n"] or min(b["dates"], b["blocks"]) < limits["min_clusters"]:
        return TOO_SMALL, "under 30 trades or names, or under 20 dates or blocks"
    if _all_below(b["XN"]) and _all_below(b["XG"]):
        return INVERTED, "XN and XG upper bounds under 0 by date, block and name"
    if not (_all_above(b["XN"]) and _all_above(b["XG"])):
        return NOT_SHOWN, "XN and XG lower bounds not above 0 by date, block and name"
    legs = {
        "AN lower bound above 0 by date, block and name": _all_above(b["AN"]),
        "stress mean above 0": _up(b.get("stress_mean")),
        "trimmed XN above 0": _up(b.get("xn_trim")),
        "P2 net at least 0.95": (placebo.get("beat_net") or 0) >= limits["beat"],
        "P2 gross at least 0.95": (placebo.get("beat_gross") or 0) >= limits["beat"],
        "earlier half above 0": _up(earlier.get("XN")) and _up(earlier.get("XG")),
        "both name halves above 0": all(_up(x) for x in b.get("halves_xn") or [None, None]),
        "robust rows keep the sign": bool(robust.get("pass")),
    }
    failed = [k for k, ok in legs.items() if not ok]
    if not failed:
        return EDGE, "every leg holds"
    why = "beats its matches; failed: " + "; ".join(failed)
    if legs["earlier half above 0"] and legs["robust rows keep the sign"]:
        return LEAD, why + ". Not proven to make money"
    return NOT_SHOWN, why


def family_word(d, *, balance_fails, earlier, limits) -> tuple:
    """(word or None, why) for one Family B cell. `d` = stats.difference on the later half, `earlier` = the same on the
    earlier half. Never EDGE."""
    sides = (d["a"], d["b"])
    if balance_fails and all(s["trades"] for s in sides):
        return None, "balance: " + "; ".join(balance_fails) + ": no verdict word"
    if any(s["matched"] < limits["min_n"] or min(s["dates"], s["blocks"]) < limits["min_clusters"] for s in sides):
        return TOO_SMALL, "a side has under 30 trades, 20 dates or 20 blocks"
    if _all_below(d["XN"]) and _all_below(d["XG"]):
        return TAKES_AWAY, "both upper bounds under 0 by date, block and name"
    if _all_above(d["XN"]) and _all_above(d["XG"]):
        if _up(earlier["XN"]["diff"]) and _up(earlier["XG"]["diff"]):
            return ADDS, "both lower bounds above 0 by date, block and name, and both above 0 in the earlier half"
        return NOT_SHOWN, "the earlier half does not agree"
    return NOT_SHOWN, "the difference is not clear of 0 on every clustering"


def sentence(w, why, size) -> str:
    """What the report and the view print for a word."""
    if w == NOT_SHOWN:
        seen = "an unknown amount" if size is None else f"about {size:.1f}% or more"
        return f"not shown; this test could only see {seen}"
    return why if w is None else w
