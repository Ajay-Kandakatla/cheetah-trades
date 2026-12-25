"""Pounce parameters and flags (spec_CDE rev 4 §C1). Nothing is enabled.

Every research parameter is UNMEASURED and carries its cite or its HIS CALL number (spec_CDE §8, "HC-Cn") on its own
line. A house number is used BY NAME (imported) when its module is safe to import here, or COPIED with a parity test in
tests/ when its module is one Pounce may never import (trading.gajjala_entry builds a broker at import; trading.broker_sim
is the house sim). No module here reads the borrow file, the Reg SHO lists or the SSR state: only shortability.py may
(house pins, spec_CDE [C4]), so the borrow freshness and day-count numbers are None here and read there at call time.

The planner never reads STRATEGY_FLAGS / POUNCE_ENABLED directly: it calls enablement.enabled() (AST test).
Python 3.9 target.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.stockfessor import rules as SFR
from scalping.costs import round_trip_cost_pct
from scalping.nbbo import SPREAD_VS_TARGET_KILL

# ── flags (HIS-A1): every one False; each also needs POUNCE_ENABLED and a recorded enablement artefact ─────────────
STRATEGY_FLAGS = {"GG_LONG": False, "LUK_LONG": False, "LUK_SHORT": False, "SF_LONG": False,
                  "LUK_INVERSE_ETF": False}   # HIS-A1 "keep execution off by default": every flag False
STRATEGY_OF = {"GG_LONG": ("gajjala", "long"), "LUK_LONG": ("luk", "long"), "LUK_SHORT": ("luk", "short"),
               "SF_LONG": ("stockfessor", "long"), "LUK_INVERSE_ETF": ("luk", "long")}   # [C11] the ETF trade is a BUY
VEHICLE_OF = {"LUK_INVERSE_ETF": "inverse_etf"}   # every other flag trades "stock"; the ETF's thesis side is "short"
VEHICLE_DEFAULT = "stock"                         # spec_CDE §C1 "every other flag: stock"
THESIS_SIDE_OF = {"LUK_INVERSE_ETF": "short"}     # spec_CDE §C1: the journal row carries thesis_side "short"
POUNCE_ENABLED = False                            # master switch (rev 2 brief); every flag also needs this

# ── allocation / risk / venues ───────────────────────────────────────────────────────────────────────────────────
POUNCE_ALLOCATION_USD = Decimal("50000")          # brief (rev 2): "$50,000 strategy allocation"
POUNCE_RISK_USD = Decimal("10")                   # HIS-A4 "$10 is the total planned trade risk, including adds" — TOTAL over every leg
POUNCE_VENUES = ("mock", "pounce_sim")            # HIS-A6 separate simulator; Alpaca is never a Pounce venue

# ── signal age / time reasons (HIS-A3) ───────────────────────────────────────────────────────────────────────────
POUNCE_SIGNAL_MAX_AGE_SEC = None                  # HIS-A3 "measuring delay before choosing a cap"; HC-C2. No EXTRA lane cap; B's fresh_until (330 s) still caps and cannot be loosened
B_TIME_REASONS = ("not_fresh", "expired", "not_same_session", "pass_stale")   # [C2] B signal_ok reasons (entry_feed/build.py:241-271) that mean "too late" -> missed_window, never not_eligible

# ── slippage (HIS-A7) ────────────────────────────────────────────────────────────────────────────────────────────
POUNCE_GAP_SLIPPAGE_PCT = 0.1                     # COPY of broker_sim.SIM_SLIPPAGE_PCT (broker_sim.py:50, a house number with no measured basis), parity test; AGAINST the trade on the first executable gap / halt-resume quote. HIS-A7 "adverse slippage"; UNMEASURED; HC-C28
POUNCE_INTRADAY_SLIPPAGE_PCT = 0.1                # COPY of broker_sim.SIM_SLIPPAGE_PCT (broker_sim.py:50), parity test; intraday stop touches + Luk's replayed pre-close exit fill. UNMEASURED; HC-C28

# ── quotes / spread / cost (HIS-A4) ──────────────────────────────────────────────────────────────────────────────
POUNCE_REPLAY_QUOTE_SOURCE = "massive_v3_quotes"  # [C3] Massive /v3/quotes NBBO (orderflow/quotes.py:9-11) via massive_pages.fetch_windowed; fields / budget VERIFY-LIVE; HC-C31
POUNCE_REPLAY_QUOTE_FALLBACK = "bar_synth"        # [C3] labelled study-only basis: never enables, never fills a gap; HC-C31
POUNCE_QUOTE_MAX_AGE_SEC = GC.BAR_SETTLE_SEC      # = GC.BAR_SETTLE_SEC by name (30, gajjala/constants.py:201, a transport number); HIS-A4 "fresh executable bid/ask"; HC-C3
POUNCE_MAX_SPREAD_FRAC_OF_R = SPREAD_VS_TARGET_KILL   # = scalping.nbbo.SPREAD_VS_TARGET_KILL by name (0.25, nbbo.py:75-76); HIS-A4 "reasonable research default, not a proven rule"; RESEARCH DEFAULT
POUNCE_MAX_SPREAD_LABEL = ("RESEARCH DEFAULT: spread <= %sR is a reasonable research default, not a proven rule (UNMEASURED)"
                           % POUNCE_MAX_SPREAD_FRAC_OF_R)   # HIS-A4 wording; the number is the constant above, by name
POUNCE_COST_MODEL = round_trip_cost_pct           # scalping.costs.round_trip_cost_pct by name, with the live spread_pct (costs.py:24-36, "configured ... not measured"); rev 2 #17; HC-C4
POUNCE_LIMIT_RULE = {"GG_LONG": "max_entry", "LUK_LONG": "max_entry", "LUK_SHORT": "min_entry", "SF_LONG": "ask",
                     "LUK_INVERSE_ETF": "max_entry"}   # rev 2 #18; SF "ask": no chase bound in his words besides the day cap (rules.py:71); HC-C5

# ── lane behaviour (rev 2, kept) ─────────────────────────────────────────────────────────────────────────────────
POUNCE_UNDER_TRIGGER = "wait"                     # rev 2 #29 (GG lane wait, gajjala_entry.py:354-355)
POUNCE_TRANSIENT_RECHECK = True                   # rev 2 #30
POUNCE_ONCE_PER_SETUP_DAY = True                  # rev 2 #31 (alerts.py:146-149)
POUNCE_THESIS_ORDER = ("LUK_SHORT", "LUK_INVERSE_ETF")   # MINE; HC-C30 [C11]: the signal's own instrument first; the other only as an independent candidate, never because the first was refused
POUNCE_FILL_WAIT_SEC = 180                        # COPY of GAJJALA_FILL_WAIT_SEC (gajjala_entry.py:99, MINE #20 there), parity test; rev 2 #19
POUNCE_MAX_RESUBMITS = 0                          # rev 2 #20: reconcile before retry, never a second submit
POUNCE_HALT_UNKNOWN = "refuse"                    # rev 2 #23
POUNCE_HALT_COVERAGE_MAX_AGE_SEC = GA.MAX_ENTRY_AGE_SEC   # = GA.MAX_ENTRY_AGE_SEC by name (330, gajjala/alerts.py:89); rev 2 #32
POUNCE_TICK_MAX_GAP_SEC = None                    # rev 2 #33: pounce_sim never enters until set
POUNCE_EXIT_ORDER = "bounded"                     # HC-C6: marketable limits at bid - ticks (sells) / ask + ticks (covers); None ticks -> plain market
POUNCE_EXIT_BOUND_TICKS = None                    # HC-C6: None -> market exits, slippage stated
POUNCE_SHADOW_PLAN = True                         # HIS-A0 "measure the rejected and missed trades too": flag off -> gates + planner still run, journal only, no order

# ── Gajjala (GG_LONG) ────────────────────────────────────────────────────────────────────────────────────────────
POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN = 5            # HIS-A5 "flatten five minutes before the actual session close"; = GAJJALA_FLATTEN_BEFORE_CLOSE_MIN (gajjala_entry.py:103), parity test
POUNCE_GG_ENTRY_CUTOFF_BEFORE_CLOSE_MIN = 30      # COPY of GAJJALA_ENTRY_CUTOFF_BEFORE_CLOSE_MIN (gajjala_entry.py:102, MINE #22 there), parity test; HC-C7
POUNCE_GG_WINDOW_OPEN_ET = GC.LEDGER_FILL_FROM_ET   # = GC.LEDGER_FILL_FROM_ET by name (09:45, gajjala/constants.py:240, Ajay 2026-10-16 "From 09:45 ET only")
POUNCE_GG_ADD_ON = False                          # GG VR 11.3 "then I added half" (docs/trading_gajjala_lane.md:50); off: an add needs a reserved budget inside the $10 (§C3); HC-C8
POUNCE_GG_ENTRY_FRAC = Fraction(1, 2)             # GG VR 11.3 "half size, then add" (gajjala_entry.py:28-29); used only when POUNCE_GG_ADD_ON
POUNCE_GG_MGMT = ("stop", "breakeven", "trail", "partial", "flatten")   # his management (docs/trading_gajjala_lane.md:50-58); each component can be switched off; HC-C9

# ── Stock Fessor (SF_LONG) ───────────────────────────────────────────────────────────────────────────────────────
POUNCE_SF_STOP_PCT = SFR.SF_STOP_PCT              # = SFR.SF_STOP_PCT by name (8.0, rules.py:88, INFERRED top of his "5 to 8%", Ajay Q6 default kept); HIS rule stop, labelled rule_pct, never structural
POUNCE_SF_STOP_LABEL = "rule_pct"                 # spec_CDE §0: the SF stop is labelled rule_pct, never "structural"
POUNCE_SF_EXIT_RULE = SFR.SF_EXIT_RULE            # = SFR.SF_EXIT_RULE by name ("s3_partials", rules.py:86-87); Ajay Q7 default kept
POUNCE_SF_MIN_1M_SHARES = 200_000                 # SF S3 uxs0K5urmoc [9:32] "at least 200,000 shares on the 1-minute chart" (fixtures/stockfessor/sources.md S3 row); which bar = HC-C10
POUNCE_SF_1M_BAR = "last_closed"                  # MINE; HC-C10: the last closed 1-min bar before decision_t
POUNCE_SF_FLOAT_ROTATION = None                   # HC-C11: SF S10 / S11 "volume of at least one to two times the float" is not one number; not applied, shown
POUNCE_SF_ADDS = False                            # HC-C12: his adds (S1 "added at 5.70", UuibHWRfdOw_description) have no rule in rules.py

# ── Luk (LUK_LONG / LUK_SHORT / LUK_INVERSE_ETF) ─────────────────────────────────────────────────────────────────
POUNCE_LUK_PARTIALS = tuple((r, Fraction(LC.LUK_TRIM_PCT, 100)) for r in LC.LUK_PARTIAL_R)   # = ((3, 15/100), (5, 15/100)) from LC.LUK_PARTIAL_R (luk/constants.py:113, the house READING of "three hour or five hour" after "I actually don't have a very strict sell rule") x LC.LUK_TRIM_PCT (:114, "at around 15% uh each"); pairing MINE; HC-C13
POUNCE_LUK_EXIT = LC.LUK_EXIT_RULE                # = LC.LUK_EXIT_RULE by name ("first_daily_close_below_ema9", luk/constants.py:115, [2:29:17]); his rule
POUNCE_LUK_EXIT_EXEC_MODES = ("pre_close_provisional", "next_open")   # spec_CDE §C1: the two executions; replay reports both; HC-C14
POUNCE_LUK_EXIT_EXEC = POUNCE_LUK_EXIT_EXEC_MODES[0]   # MINE (the close is not knowable before it prints); HC-C14: decide at actual close - POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN with the live price as provisional close
POUNCE_LUK_TRAIL_EMA = LC.LUK_TRAIL_EMAS[0]       # = LC.LUK_TRAIL_EMAS[0] (9, luk/constants.py:118); 21 / 50 listed, not applied ([0:42:37] "21 or even the 50", no rule); HC-C15
POUNCE_LUK_SHORT_EXIT = LC.LUK_SHORT_EXIT_RULE    # = LC.LUK_SHORT_EXIT_RULE by name ("first_daily_close_above_ema9", luk/constants.py:175, Ajay 2026-12-22)
POUNCE_LUK_SHORT_PARTIALS = None                  # HC-C16: "cover more into weakness" [-XRflzsd2H0 0:12:15], "daily 21 EMA as my targets" [0:11:48], "two to three days" [0:12:33] are not rules; none applied
POUNCE_LUK_SHORT_MIN_ENTRY = "hod_minus_no_chase"   # MINE; HC-C17: min acceptable short = HOD x (1 - LC.LUK_NO_CHASE_PCT/100), the mirror of his long no-chase (luk/constants.py:100, [0:24:39])
POUNCE_LUK_MAX_HOLD_SESSIONS = None               # luk/ledger.py docstring "No maximum hold (HIS CALL #11)" (ledger.py:22-23 at eab87b28)
POUNCE_STOP_SESSION = "rth"                       # MINE (retail stops are usually RTH-only); HC-C18: pre/after-hours breaches recorded, not filled

# ── shorts (HIS-A2) ──────────────────────────────────────────────────────────────────────────────────────────────
POUNCE_SHORT_MARGIN_MULT = Decimal("1.5")         # EXTERNAL: Reg T 12 CFR 220.12(c)(1), 150% of the short's market value; HC-C19
POUNCE_BORROW_SOURCE = "ibkr_usa_txt"             # the only borrow file in the house, "indicative" (borrow.py:16-17), payload(..., kick=False) (borrow.py:747); HC-C20
POUNCE_BORROW_MAX_AGE_MIN = None                  # None = BR.BR_STALE_MIN (60, borrow.py:83) read by shortability.py at call time; a non-None value overrides; HC-C20
POUNCE_BORROW_DAYS_PER_YEAR = None                # None = BR.BR_DAYS_PER_YEAR (365, borrow.py:91) read by shortability.py; travels to costs.py inside the borrow dict as days_per_year [C4]
POUNCE_SHORT_BORROW_PLAN_SESSIONS = 3             # his "hold it for like two to three days" [-XRflzsd2H0 0:12:33-0:12:38], the upper figure; the planned borrow inside the $10 sizing cost; UNMEASURED; HC-C21
POUNCE_LOCATE_FEE_USD = None                      # no source: not modeled, stated in words; HC-C20
POUNCE_REG_SHO_THRESHOLD = "refuse"               # MINE (close-out risk); HC-C22; refusal kind sho_threshold_list (spelled for the house pin scans, [C4])
POUNCE_SSR = "refuse_on_or_unknown"               # SEC Rule 201 (short_interest/ssr.py:53-57); HC-C23: new shorts refused, covers allowed
POUNCE_HARD_TO_BORROW_FEE_PCT = None              # HC-C20: no fee cap; the fee enters the cost, and so the size
POUNCE_INVERSE_ETF_MAP = LC.LUK_SHORT_VEHICLES    # = LC.LUK_SHORT_VEHICLES by name ({"SOXX": "SOXS", "GDX": "DUST"}, luk/constants.py:180); his [2:18:31] / SOXS [2:21:05]; pairing = the issuers' fact (HIS CALL #39 there)
POUNCE_CORP_ACTION_HELD = "freeze_and_flag"       # MINE; HC-C24: a split, or an ex-dividend on a held short, freezes the position for review; no auto-adjust
