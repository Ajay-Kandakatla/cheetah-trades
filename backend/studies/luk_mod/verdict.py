"""The words: yesterday's rules (`studies.st_cross.verdict`) with one cap. A short arm can reach LEAD at most, because no borrow
fee is on file (prereg §10 C11).
"""
from __future__ import annotations

from studies.st_cross import verdict as W

from . import const as K

EDGE, LEAD, INVERTED, NOT_SHOWN, TOO_SMALL, ADDS, TAKES_AWAY = (
    W.EDGE, W.LEAD, W.INVERTED, W.NOT_SHOWN, W.TOO_SMALL, W.ADDS, W.TAKES_AWAY)
family_word = W.family_word
BORROW = "before borrow"
CAPPED = "every leg holds, but a short arm is LEAD at most: before borrow. Not proven to make money"


def word(b, *, side, **kw) -> tuple:
    w, why = W.word(b, **kw)
    return (LEAD, CAPPED) if w == EDGE and side == K.SHORT else (w, why)


def sentence(w, why, size, side) -> str:
    """What the report prints for a word; every short row says "before borrow"."""
    text = W.sentence(w, why, size)
    return f"{text} ({BORROW})" if side == K.SHORT else text
