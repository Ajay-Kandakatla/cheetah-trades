"""🔭 Analyst targets — the money words of the package (follow-up spec 2026-12-27, §3.5).

A copy of `long_term_list.words.money`. Importing that module also loads the board, scalping and alert modules, which this
package must not (tests/test_analyst_targets_readonly_2026_12_27.py); the same file pins the two equal. Pure.
"""
from __future__ import annotations

from typing import Any

from sepa import analyst_targets as T


def money(v: Any) -> str:
    """"$62.8M" · "−$1.2B" · "$950": three digits and a unit; "—" for what is not a finite number."""
    n = T._num(v)
    if n is None:
        return T.NO_LABEL
    sign, a = "−" if n < 0 else "", abs(n)
    for div, unit in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{sign}${a / div:.3g}{unit}"
    return f"{sign}${a:.0f}"
