"""Common Watch: the exit line of the day cards, in each strategy's own numbers (spec section 6, 2026-12-26). Words only:
nothing here exits, sizes or moves a stop, and no two strategies share an exit.

Every number is read by name from the strategy's constants. The two exceptions are copies of the lane's own numbers,
because the module that holds them opens a broker when it is imported; tests/test_common_watch_exits.py reads both out of
that file's source and fails when a copy drifts."""
from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.stockfessor import rules as SFR

GAJJALA_MISSED_R = 1.0                      # copy of the lane's GAJJALA_MISSED_R (gajjala_entry.py:101)
GAJJALA_FLATTEN_BEFORE_CLOSE_MIN = 5        # copy of the lane's GAJJALA_FLATTEN_BEFORE_CLOSE_MIN (gajjala_entry.py:103)
KISS_FLY = GC.SETUPS[1]                     # the one setup the lane trails on the slow average

LUK_PLAN_NOTE = "Overnight: his plan holds, not authorised for paper"
NO_LEVEL = "no level on file"


def _stop(stop_text) -> str:
    return f"Stop {stop_text or NO_LEVEL}."


def gajjala(setup, stop_text) -> str:
    ema = GC.EMA_SLOW if setup == KISS_FLY else GC.EMA_FAST
    return (f"{_stop(stop_text)} Half into strength, trail the {ema} EMA. "
            f"Flat {GAJJALA_FLATTEN_BEFORE_CLOSE_MIN} min before the close.")


def luk(side, stop_text) -> str:
    """He states no same-day exit, long or short, so none is written."""
    return f"{_stop(stop_text)} No same-day exit of his on file."


def _ema_of(rule: str) -> str:
    """"9" out of "first_daily_close_below_ema9": the rule's own number, never typed here."""
    return rule.rsplit("ema", 1)[1]


def luk_overnight(side) -> str:
    """His documented holding plan in one sentence."""
    if side == "short":
        return ("His short plan: he covers into weakness; our track record exits a short on the first daily close over the "
                f"{_ema_of(LC.LUK_SHORT_EXIT_RULE)} EMA (your 12-22 rule). Shown only, not authorised for paper.")
    parts = " / ".join(f"{r}R" for r in LC.LUK_PARTIAL_R)
    trail = ", ".join(str(e) for e in LC.LUK_TRAIL_EMAS)
    return (f"His long plan: out on the first daily close under the {_ema_of(LC.LUK_EXIT_RULE)} EMA, partials into strength "
            f"at {parts}, trailing the {trail} EMA. Shown only, not authorised for paper.")


def stockfessor(stop_text) -> str:
    from chart_maps.stockfessor import words as W
    sells = ", ".join(f"{W._frac(part)} at +{W._num(pct)}%" for pct, part in SFR.SF_PARTIALS)
    return f"{_stop(stop_text)} {sells}, the rest by {SFR.SF_REST_EXIT_ET} ET."
