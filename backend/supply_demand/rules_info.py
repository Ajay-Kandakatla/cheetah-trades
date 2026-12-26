"""Rules info — the house rules behind each Supply & Demand board, the phone
alerts and the paper Auto-Pilot lanes, as short lines for an ℹ️ panel on the
pages themselves (Ajay 2026-09-06: "I need these page in an info section of
those pages ... categorize like stock picks rules and stop loss rules").

Every number is READ FROM the module that enforces it (never retyped here),
so the panel can not drift from the code. Configured owner rules, S/D scope:
no book cites (feedback_sepa_book_scope). Decision support, not advice."""
from __future__ import annotations

import logging

from typing import Optional

from trading import risk_rules as RR
from trading import safety_floor as SFL
from growth import alerts as GA
from growth import tracker as GT
from growth import screen_measured as SM
from trading import auto_entry as AE
from trading import zone_edge_entry as ZEE
from trading import zero_dte_lane as ZDL
from trading import gajjala_entry as GLN
from . import premarket_entry as PME

log = logging.getLogger("supply_demand.rules_info")
from trading import catalyst_entry as CE
from trading import options_lane as OL
from . import alert_gates as AG
from . import bounce_room as BR
from . import demand_alerts as DA
from . import demand_reentry as DR
from . import deep_demand as DD
from . import quick_bounce as QB
from . import price_zones as PZ
from . import zone_bounce_alerts as ZB
from . import zone_edge as ZE
from . import zone_store as ZS

SECTION_KEYS = ("in_demand", "deep_demand", "alerts", "autopilot",
                # 🚀 Explosive Growth (2026-09-11) — its own section because the
                # board has NO cap floor while everything above it does, and
                # that difference is the thing he needs the panel to state.
                "growth",
                "sepa_bounce",
                # 🆕 New Stage 2 — the SEPA chip and card tag, 2026-12-18
                "sepa_new_stage2",
                "catalysts", "options", "quick_bounce",
                # 🌀 Turning Bullish (2026-09-13) — the two Chart Maps tabs.
                # Its own section for the reason the panel exists: these are
                # the only boards in the app built from UNCITED studies that
                # gate nothing, and the reader has to be told that before the
                # rules and not after them.
                "turning_bullish",
                # Same reason as turning_bullish: a study board whose own
                # thesis measured inverted, and the reader must meet that
                # before the rules rather than after them.
                "bonde",
                # 🧨 Explosive read (2026-09-15) — a per-name read that orders
                # every Chart Maps tab. Its own section for the turning_bullish
                # reason and one more: until the study lands the order shown
                # under the 🧨 label is floor-held + room, and the panel is
                # where that has to be said in words.
                "explosive",
                # 🎯 ENTERABLE (2026-09-15) — the read behind the "Enterable
                # only" filter and the chip on every tile, row and pushed
                # alert. Its own section because the reader has to be told, in
                # one place, WHICH constant blocks a row, which measurement
                # makes it a WATCH, and that a BLOCKED verdict on a push path
                # is a bug rather than a quiet phone.
                "enterable",
                # 🪜 BAND STRUCTURE (2026-09-16) — the ceiling/floor read
                # behind "thinnest overhead first". Its own section for the
                # explosive reason: until the study lands the order under the
                # 🪜 label is a DESCRIPTIVE ordering of his two asks, and the
                # panel is where that has to be said in words rather than
                # implied by a dropdown label.
                "band_structure",
                # ⚡ MOMENTUM BURST (2026-09-24) — the Chart Maps pin + badge.
                # Its own section because it is UNMEASURED and gates nothing,
                # and the reader has to meet both before the rule.
                "momentum_burst",
                # 🔑 KEY LEVELS (2026-09-25) — prior-period highs and lows on
                # the charts plus the close-through push (ON for the owner). Its
                # own section for the ⚡ reason: UNMEASURED, and it gates
                # nothing.
                "key_levels",
                # 📝 DM SURGE NOTES (2026-12-20) — the surge / breakout notes on
                # the 🏎️ Dual Momentum charts. Its own section because it is
                # UNMEASURED, display only, and every number is a named constant
                # of chart_maps.dm_surges. BEFORE "zone_pad" so the zone_pad →
                # qqq_flow → long_term → … → short_interest pins stay put.
                "dm_surge_notes",
                # 🧱 ZONE PAD (2026-09-30) — the 1% stop-side pad under demand
                # floors and support key levels. Its own section because it
                # moves a line on every board above, and every HIS CALL behind
                # it is a one-constant flip the panel has to name.
                "zone_pad",
                # 🚦 QQQ FLOW (2026-12-07, spec qqqflow §4.5 / C15) — the owner-only
                # index-weighted tape read on 👀 Watch. Its own section because it
                # is UNMEASURED, display only, and graded forward on ONE primary
                # cell named beforehand. BEFORE "long_term" so the long_term → luk
                # → … → short_interest chain pins stay put.
                "qqq_flow",
                # 📅 LONG TERM (2026-11-12) — his saved list, re-read weekly from
                # the other tabs' own data. Its own section because every list is
                # UNMEASURED, nothing rings (the digest push is off) and every
                # cut-off is a named constant in long_term_list.constants. BEFORE
                # "luk" so the luk → doji_sweep → … → short_interest pins stay put.
                # No 🧭 / Pankaj line here: this panel is served to every user.
                "long_term",
                # 🥇 LUK'S (2026-11-01, BUILD SPEC luk-tab §3.12 / WP-D) — Martin
                # Luk's published pullback / opening-range method. Its own section
                # because every alert is recorded in shadow, never sent, and
                # nothing here is measured. BEFORE "doji_sweep" so the doji_sweep /
                # high_beta / gajjala / fallen / drop10 / short_interest pins stay put.
                "luk",
                # 🎓 STOCK FESSOR (2026-12-13, spec stockfessor rev 5 §4 shared) — The
                # Stockfessor's day-2 continuation on our own nightly runner list. Its own
                # section because it is display + shadow only, UNMEASURED, and its 🎓 tag
                # on A+ rows is a label, never a gate. Right AFTER "luk" (its tab slot,
                # HIS Q10 default); every pin after doji_sweep stays put.
                "stockfessor",
                # 🕯️ DOJI SWEEP (2026-10-16) — a doji whose low tested the prior
                # 20-session low, in a downtrend. Its own section because it is
                # UNMEASURED until the pre-registered study reads, gates nothing,
                # and every threshold is a named constant with its source.
                # BEFORE "high_beta" so the high_beta / gajjala / fallen / drop10 /
                # short_interest pins stay put.
                "doji_sweep",
                # 🎢 HIGH BETA (2026-10-14) — every High-Beta stock and today's
                # move, plus the two owner-only tape-burst kinds that watch it
                # and the Chart Maps names. Its own section because the order
                # is UNMEASURED until the study reads, and the two kinds RING
                # (live, not shadow). BEFORE "gajjala" so the gajjala / fallen /
                # drop10 / short_interest pins stay put.
                "high_beta",
                # 🚩 GAJJALA'S (2026-10-13) — Goverdhan Gajjala's five 5-minute
                # setups on his scanner. Its own section because every number
                # is either his (cited) or Ajay's K1–K10 answer, the pushes are
                # in SHADOW, and nothing here is measured. BEFORE "fallen" so
                # the fallen / drop10 / short_interest tail pins stay put.
                "gajjala",
                # 📉 DOWN 40%+ (2026-10-02) — the Chart Maps list of names far
                # under their 52-week high. Its own section because it is
                # UNMEASURED, gates nothing, and its listing line, its held-out
                # names and its 💥 window are each a named constant.
                "fallen",
                # 🔻 DOWN 10%+ TODAY (2026-10-05) — stocks whose session low sat
                # 10% or more under the prior close. Its own section because it
                # is UNMEASURED, gates nothing, and reads the LIVE session.
                "drop10",
                # 🩳 SHORT INTEREST (2026-10-03) — the FINRA count on every
                # Chart Maps tile and the ticker page. Its own section because
                # it is a DATA LABEL, not a rule: the reader has to meet what
                # the number is, its as-of and "not a forecast" before the chip.
                "short_interest")

_DISCLAIMER = ("Configured house rules on price structure — not a book method, "
               "not a buy signal, not financial advice.")


def _pct(x) -> str:
    x = float(x)
    return ("%d%%" % int(x)) if x == int(x) else ("%.1f%%" % x)


def _b(usd) -> str:
    """A cap floor in words. Integer-billions ONLY worked while the floor was a
    round billion: the moment Ajay moved it to $700M (2026-09-10) this printed
    "$0B" on the ℹ️ panel — the rule telling him there is no floor at all."""
    v = float(usd)
    if v >= 1e9:
        b = v / 1e9
        return "$%dB" % int(b) if abs(b - round(b)) < 1e-9 else "$%.1fB" % b
    m = v / 1e6
    return "$%dM" % int(m) if abs(m - round(m)) < 1e-9 else "$%.0fM" % m


def _t(t) -> str:
    return "%d:%02d" % (t.hour, t.minute)


def _zone_lines():
    """Shared plan lines (Back in Demand and Deep Demand read the same
    trade_plan)."""
    return [
        "Stop = %s under the band floor; flagged when wider than %s or already run "
        "inside the last %d bars." % (_pct(DR.STOP_BUFFER_PCT), _pct(RR.ABS_MAX_STOP_PCT),
                                      DR.STOP_HIT_LOOKBACK_BARS),
        "Target = the low of the first unbroken band above the print (never inside the "
        "entry band); reward:risk must be at least %.1f." % DR.MIN_RR_DEFAULT,
    ]


def _sweep_line():
    """Built from sd_liquidity's geometry and the measured gate, never retyped."""
    from . import sd_liquidity as liq
    return ("PHONE: the demand band's FLOOR MUST HAVE HELD \u2014 %s only (Ajay 2026-09-09: "
            "\"bullish stocks that got in to demand zone .. where Institutions hunt for stop "
            "losses .. I been catching some falling knives\"). MEASURED, and it is the OPPOSITE of "
            "what he expected: over 31,861 replayed bounces on 192 dates, a band never pierced won "
            "30.7%% of the time against 22.7%% for one swept and bought back and 21.5%% for one that "
            "broke (baseline 24.1%%) \u2014 +8.60pp with a date-clustered interval of +6.39 to "
            "+11.06, and 9.6pp fewer stop-outs. THE RECLAIM DOES NOT SAVE IT: the stop hunt "
            "measures WORSE than average, and the deeper the pierce the worse it gets. Boards "
            "still list every arrival and say which it was \u2014 \U0001F3AF swept (pierced %s\u2013%s "
            "on \u2265%.1f\u00d7 volume and closed back above within %d bars) or \U0001F52A broken "
            "(pierced and stayed under, CASY's own read)."
            % (" / ".join(AG.FLOOR_HELD_STATES), _pct(liq.SWEEP_MIN_PIERCE_PCT),
               _pct(liq.SWEEP_MAX_PIERCE_PCT), liq.SWEEP_MIN_VOL_X, liq.RECLAIM_MAX_BARS))


def _room_lines():
    return [
        "Room floor: at least %s to the first unbroken PROVEN band overhead (CLEAR counts); "
        "set Room to any to see everything." % _pct(DR.MIN_ROOM_DEFAULT),
        _proven_line(),
        _direction_line(),
    ]


def _direction_line():
    """Built from the enforcing constant, never retyped."""
    from . import bullish_context as BC
    return ("PHONE: only %s reaches it, and only as a BULLISH REVERSAL (Ajay 2026-09-09, after "
            "CASY: \"only bouncing off alerts\", then \"mood has to be bullish too with "
            "reversal. After a stationary bottommed stocks as I caught a fallig knife\"). "
            "Falling into, settling into, reclaiming from below and resting inside all still LIST "
            "and send nothing. On top of that reversal — which is an INTRADAY read, and CASY "
            "satisfied it at 08:13 ET while in free-fall — two DAILY-structure gates: NOT a "
            "falling knife (swing lows stepping down AND the %d-day falling, both required, "
            "neutral structure, no book) and the mood of the TURN ≥ %+g over the last %d sessions. "
            "The turn, not the two-year read, which scores a genuinely bottomed name −45 on trend, "
            "location and structure before momentum and so could never call a real reversal "
            "bullish. Both FAIL CLOSED. GEX, named bullish patterns and the latest StockTwits "
            "sentiment ride in the body and NEVER gate — across %d resolved pattern observations "
            "not one beat the %d%% placebo, and flat_top fired on 120 of 120 random names."
            % (" / ".join(AG.direction_label(d) for d in AG.PUSH_DIRECTIONS),
               AG.KNIFE_MA_LEN, AG.REVERSAL_MOOD_FLOOR,
               AG.REVERSAL_MOOD_BARS, BC.PATTERN_PLACEBO[0], BC.PATTERN_PLACEBO[1]))




def _sector_heat_line():
    """Built from the enforcing constants, never retyped."""
    from rotation import heat as RH
    # The WINDOW is read from heat, never retyped: it moved from 21 sessions to
    # the week on 2026-09-10 and this line went on claiming 21 until it was
    # caught. The study caveat below is the important half — see heat's own
    # docstring.
    return ("\U0001F525 Sector flow rides the body and the board tiles and GATES NOTHING: the "
            "name's industry cohort (or its sector when the industry is too thin) "
            "median-member %s return minus %s, ranked against every group on the "
            "rotation map — top %g%% reads hot, bottom %g%%%s cold. Ajay 2026-09-10: "
            "\"Lately sector rotation is with in a week since its bear market... Ignore "
            "the 21 day\" — Aerospace & Defense read -11.9%% over 21 sessions while it "
            "was GREEN over 5, so the old window printed the inverse of the tape. "
            "NOT MEASURED ON THIS WINDOW: the -0.57pp flat result (50,191 replayed "
            "arrivals, hot 22.4%% vs cold 23.2%%, 95%% -1.87..+0.71) and the backwards "
            "5-session read (COLD 30.8%% vs 28.3%%) both measured the 21-SESSION "
            "definition. They do not describe what ships now; re-running the study on "
            "the new window is what honesty requires before anyone leans on it."
            % (RH.HEAT_WINDOW, "RSP", 100.0 - RH.HOT_PCTL, RH.COLD_PCTL, ""))


def _proven_line():
    return ("A lid counts only when it is tested ≥ %d× (touches only since 2026-09-08 — FSLR); a "
            "one-touch band overhead is skipped and room is measured to the next real one "
            "(the KLAC lesson, 2026-09-06). Gap day (print ≥ %s under yesterday's close, 2026-09-08 "
            "DYN): every shelf between the print and that close is trapped supply — never "
            "support, always counted for room." % (AG.LID_MIN_TOUCHES, _pct(AG.GAP_DOWN_PCT)))


def _closed_day_line() -> str:
    """Ajay 2026-09-07 (Labor Day): 'turn of alerts scans' — built from the gate."""
    from market_hours import gate
    from market_hours.reminder import ALL_HOLIDAYS
    today = gate._now_et().strftime("%Y-%m-%d")
    nxt = sorted(d for d in ALL_HOLIDAYS if d >= today)
    return ("Closed days push nothing market-driven and run no scan: weekends and NYSE holidays "
            "(next: %s). Personal reminders (%d kinds: todos, household, sign-ins) still deliver."
            % (nxt[0] if nxt else "none loaded", len(gate.PERSONAL_KINDS)))


def _non_zone_push_lines() -> list:
    """The two kinds registered 2026-09-20 that push off a board rather than a
    zone. They sit in the 🔔 panel's "Alerts" list, not in "Stock picks",
    because neither is a pick rule: one reports a print, the other reports a
    list event.

    Every number is read from the module that enforces it. `sepa.board_arrival`
    is imported LAZILY and `sepa.bonde` is never imported at all — the S&D
    rules page stays out of the SEPA board stack (feedback_sepa_book_scope),
    and a module-level SEPA import here would drag it in.
    """
    from chart_maps import earnings as E
    lines = [
        "📣 earnings_reaction (ON by default): a name on the Earnings Flow REACTED half — "
        "today's closed reaction bar on ≥ %.1f× its 60-day median volume, close in the top "
        "%d%% of the bar's range, ≥ %s traded, up on the day — whose THIS-QUARTER EPS "
        "surprise is > 0. A miss, an in-line print, a null surprise, or a pre-report run-up "
        "never pushes. Once per report. Owner settings, not measured."
        % (E.MIN_VOL_RATIO, round((1 - E.MIN_CLOSE_LOC) * 100), _b(E.MIN_DOLLAR_VOL)),
    ]
    # 🧬 med_catalyst (2026-09-29) — its OWN try/except that never returns, so
    # a failure here cannot drop the lines below. Every number is read from
    # catalysts.medical.alerts / trading.safety_floor (lazy imports).
    try:
        from catalysts.medical import alerts as MA
        from catalysts.medical import taxonomy as MT
        lines.append(
            "🧬 med_catalyst (ON for the owner — mute at /notifications): %s; prior close ≥ $%.0f "
            "and 50-session median dollar volume ≥ %s; only while the regular session has traded "
            "the news ≤ %.0f minutes, counted from the story's first sighting; not a repeat of "
            "the same kind on the name within %d sessions (a different trial, or an approval of a "
            "different product, is not a repeat; the same trial — or, for approvals and "
            "designations, the same drug — is a repeat %s); one topline push per name per "
            "session per trial; once per event; %d ring "
            "individually then one digest; every 5 min 04:00–19:55 ET on trading days. %s "
            "UNMEASURED — setup: pending study."
            % (MT.high_impact_text(), SFL.MIN_SHARE_PRICE, _b(SFL.THIN_DOLLAR_VOL),
               MA.RTH_EXPOSURE_MAX_MIN, MA.RECAP_SESSIONS, MA.rehash_text(), MA.MAX_SINGLES,
               MA.shadow_text()))
    except Exception as exc:                          # pragma: no cover - import shim
        log.warning("rules_info: med_catalyst line unavailable: %s", exc)
    try:
        from sepa import board_arrival as BA          # lazy: never load the SEPA boards here
        slots = BA.SLOTS_ET
    except Exception as exc:                          # pragma: no cover - import shim
        log.warning("rules_info: board_arrival slots unavailable: %s", exc)
        return lines
    lines.append(
        "✨ board_arrival (ON by default): one push the first time a name is PLACED on 📈 Bonde "
        "or the 🚀 Explosive Growth board — never the first cohort a ledger sees, once per name "
        "per board, ever; %d ring individually then one digest; passes %s ET (Bonde) and %s ET "
        "(growth) on trading days. Each board carries its own measured record on its tab; an "
        "arrival is a list event, not an entry."
        % (GA.MAX_INDIVIDUAL, slots["bonde"], slots["growth"]))
    try:
        # Lazy for the same reason: the S&D rules page must not drag the SEPA /
        # growth board stack in at module level (feedback_sepa_book_scope).
        from growth import quality_alerts as QA
        from growth import capital_quality as CQ
    except Exception as exc:                          # pragma: no cover - import shim
        log.warning("rules_info: quality_alerts unavailable: %s", exc)
        return lines
    lines.append(
        "💎 %s (OFF by default — switch it on at /notifications): one push when a name on "
        "the 🚀 Explosive Growth board crosses a BALANCE-SHEET line on a NEW fiscal quarter "
        "— %s. It fires on a FAIL → PASS crossing only: never on \"this name is high "
        "quality\" (a state, not an event), never when a figure merely becomes KNOWN, never "
        "on the two sector-relative checks (those can move because a PEER filed), and never "
        "twice for the same quarter. %d ring individually then one digest; passes %s ET on "
        "trading days. NOTHING GATES THIS KIND — the ≥ %s room / ≤ %s above-demand phone "
        "gates below are about a PRICE at a ZONE, and this reports a filing. NOT MEASURED: %s"
        % (QA.KIND,
           ", ".join(QA.UPGRADE_PHRASE[k] for k, kind, _l in CQ.COMPONENTS
                     if kind == CQ.DEFINITIONAL),
           GA.MAX_INDIVIDUAL, QA.SLOT_ET,
           _pct(AG.ALERT_MIN_ROOM_PCT), _pct(AG.ALERT_MAX_ABOVE_DEMAND_PCT),
           CQ.MEASURED_NOTE))
    return lines


def sections() -> dict:
    gate_room, gate_prox = _pct(AG.ALERT_MIN_ROOM_PCT), _pct(AG.ALERT_MAX_ABOVE_DEMAND_PCT)
    out = {}

    out["in_demand"] = {
        "title": "Back in Demand", "emoji": "🧲",
        "picks": [
            "A demand band tested at least %d times with strength ≥ %d, drawn on the wide "
            "board geometry." % (DR.MIN_TOUCHES, int(DR.MIN_ZONE_STRENGTH)),
            "Price was above the band inside the last %d bars and is back in it, or within "
            "%s above its top (re-entry, not a resident)." % (DR.REENTRY_LOOKBACK_BARS,
                                                             _pct(DR.ENTRY_ABOVE_TOL_PCT)),
            "Not a falling knife (swing lows stepping down AND a falling 50-day) and not a "
            "broken band (a close below it, then a reversal back in).",
            "Approaching list: band top within %s below price and price down at least %s "
            "over the last %d sessions." % (_pct(DR.APPROACH_NEAR_PCT),
                                            _pct(DR.APPROACH_MIN_DRIFT_PCT),
                                            DR.APPROACH_DRIFT_BARS),
        ] + _room_lines() + [
            "Order: a reversal off the band with room first, then room, money-flow (CMF) as "
            "the tie-break; under %s room reads ⛔ into supply." % _pct(DR.MIN_ROOM_DEFAULT),
        ],
        "stops": _zone_lines(),
        "alerts": [
            _sweep_line(),
            _sector_heat_line(),
            "\U0001F3AF Ready to enter (\u26A1 Signals tab, pre-market 08:00 ET and every 15 min in "
            "session): the same two gates decide READY; a name that clears them still grades "
            "WATCH if it is reclaiming the band from below (measured %s floor-stop rate vs %s "
            "for arrivals from above) or is down %s\u2013%s on the day (%s closed above the "
            "print vs %s). BLOCKED rows stay on the board with the gate they failed. Mood "
            "orders rows inside a grade and never decides one."
            % (_pct(PME.RECLAIM_STOP_PCT), _pct(PME.ARRIVAL_STOP_PCT),
               _pct(abs(PME.WEAK_DAY_HI_PCT)), _pct(abs(PME.WEAK_DAY_LO_PCT)),
               _pct(PME.WEAK_DAY_UP_PCT), _pct(PME.NORMAL_DAY_UP_PCT)),
            "🧲 demand_alert pushes only names ≥ %s cap that are inside the band or ≤ %s "
            "above its top, with ≥ %s room (see Alerts)." % (_b(DA.MIN_CAP_USD),
                                                             _pct(DA.AT_PCT), gate_room),
        ],
        "note": _DISCLAIMER,
    }

    out["deep_demand"] = {
        "title": "Deep Demand", "emoji": "🕳️",
        "picks": [
            "Price crossed one or more demand bands and is arriving at the next level down "
            "— up to the %s level (%d crossed): inside it, or ≤ %s above it."
            % (DD.ordinal(DD.MAX_LEVELS_BROKEN + 1), DD.MAX_LEVELS_BROKEN, _pct(PZ.NEAR_PCT)),
            "Same band bar as Back in Demand, on the band being ENTERED: ≥ %d touches, "
            "strength ≥ %d." % (DR.MIN_TOUCHES, int(DR.MIN_ZONE_STRENGTH)),
            "Sales intact: the revenue snapshot is joined at board time (penalized names "
            "whose sales still grow).",
            "Per-level filter: narrow the board to any of %s level arrivals, or all. It "
            "filters only — the order stays closest-first, because depth is unmeasured."
            % " / ".join(DD.ordinal(n) for n in DD.LEVEL_CHOICES),
            "Closest-first order; the board keeps up to %d in-band and %d approaching names."
            % (DD.MAX_IN, DD.MAX_NEAR),
        ] + _room_lines(),
        "stops": _zone_lines(),
        "alerts": [],
        "note": _DISCLAIMER,
    }

    out["alerts"] = {
        "title": "Zone alerts", "emoji": "🔔",
        "picks": [
            "Every zone push passes the gate: ≥ %s room to the first PROVEN band overhead "
            "(CLEAR ok); demand-side kinds also need the print ≤ %s above the band top and not "
            "under its floor. Boards list everything; only the phone is gated."
            % (gate_room, gate_prox),
            _closed_day_line(),
            _proven_line(),
            "🧲 and 🪃 bodies carry the plan: buy = the band, stop = %s under its floor with the "
            "risk from the print, target = the first proven lid with the R multiple."
            % _pct(AG.STOP_BUFFER_PCT),
            "🧲 demand_alert (every 5 min, %s–%s ET, cap ≥ %s): inside the band or ≤ %s above "
            "its top → push; %s–%s above and falling → digest; max %d singles per pass."
            % (_t(DA.SESSION_OPEN), _t(DA.SESSION_CLOSE), _b(DA.MIN_CAP_USD),
               _pct(DA.AT_PCT), _pct(DA.AT_PCT), _pct(DA.NEAR_PCT), DA.MAX_SINGLES_PER_PASS),
            "🪃 zone_bounce_alert (every 5 min, %s–%s ET): an arrival (prior close > %s above "
            "the top) whose low touched the band (≤ %s above the top, wick ≤ %s under the "
            "floor) and reversed ≥ max(%s, 1 ATR); a single push needs ≥ max(%s, 2 ATR), the "
            "rest ride the digest; max %d singles; print ≤ %d min old."
            % (_t(ZB.SESSION_OPEN), _t(ZB.SESSION_CLOSE), _pct(ZB.ARRIVAL_PCT),
               _pct(ZB.TOUCH_TOL_PCT), _pct(ZB.WICK_PCT), _pct(ZB.BOUNCE_MIN_PCT),
               _pct(ZB.STRONG_PCT), ZB.MAX_SINGLES_PER_PASS, ZB.STALE_PRINT_SEC // 60),
            "🚀 supply_break_alert (pass every minute %s–%s ET incl. pre-market and after-hours; "
            "phone pushes %s–%s ET): crossed a supply band tested ≥ %d "
            "times, at most %s through it; near tier within %s under; 'new highs' when the "
            "band top is ≥ %d%% of the 252-bar high; room measured to the next band above; "
            "max %d singles; print ≤ %d min old."
            % (_t(ZE.SESSION_OPEN), _t(ZE.SESSION_CLOSE), _t(ZE.PUSH_OPEN), _t(ZE.PUSH_CLOSE),
               ZE.MIN_TOUCHES_PUSH,
               _pct(ZE.BROKE_MAX_PCT), _pct(ZE.EDGE_PCT), int(ZE.NEW_HIGH_TOL * 100),
               ZE.MAX_SINGLES_PER_PASS, ZE.STALE_PRINT_SEC // 60),
            "Near demand (within %s of a band) rides the same minute pass as a demand_alert."
            % _pct(ZE.EDGE_PCT),
        ],
        "stops": [
            "Alerts carry no stop: the board's trade plan does (stop %s under the band floor, "
            "target the first unbroken band above the print)." % _pct(DR.STOP_BUFFER_PCT),
            "Positions: 🎯 position_alert fires once per band per day when a holding nears "
            "the first supply band overhead, and on every Auto-Pilot stop / exit.",
        ],
        "alerts": _non_zone_push_lines() + _tape_control_lines(),
        "note": _DISCLAIMER + " Zone bands come from zone_store (cap ≥ %s, ≥ %d bars)."
                % (_b(ZS.MIN_CAP_USD), ZS.MIN_BARS),
    }

    out["autopilot"] = {
        "title": "Auto-Pilot lanes (paper)", "emoji": "🤖",
        "picks": [
            "📈 Minervini: scanner is_buyable (trend template + Stage 2 + setup), score ≥ %d, "
            "RS ≥ %d, relative volume ≥ %.1f with first-half volume confirmation, at most %s "
            "past the pivot; %d buys per day."
            % (int(AE.AUTO_MIN_SCORE), int(AE.AUTO_MIN_RS), AE.AUTO_RELVOL_MIN,
               _pct(AE.MAX_EXTENSION_PCT), AE.MAX_AUTO_ENTRIES_PER_DAY),
            "🧲 Demand-zone / 🚀 breakout: the zone-edge board's rules (owner switches: "
            "residents, any-band breakout, min touches) PLUS the alert gate (≥ %s room to the "
            "first proven lid, ≤ %s above the band), ≥ 2R room over the stop, cap ≥ %s, "
            "signal ≤ %d s old, no new entry after %s ET; %d+%d per day (breakouts + demand "
            "arrivals, each side its own cap since 2026-09-08)."
            % (gate_room, gate_prox, _b(ZEE.MIN_CAP_USD), ZEE.SIGNAL_MAX_AGE_SEC,
               _t(ZEE.LAST_ENTRY_ET), ZEE.MAX_ZONE_ENTRIES_PER_SIDE_PER_DAY,
               ZEE.MAX_ZONE_ENTRIES_PER_SIDE_PER_DAY),
            "🗞️ Catalyst: from the Catalysts scan — quadrant %s, evidence grade %s, no pump "
            "warning, no offering, price ≥ $%d, dollar volume ≥ $%dM — and the same gate "
            "read through /supply-demand/bounce-room; %d per day."
            % ("/".join(CE.QUADRANTS_OK), "/".join(CE.GRADES_OK), int(CE.CATALYST_MIN_PRICE),
               int(CE.CATALYST_MIN_DOLLAR_VOL / 1e6), CE.MAX_CATALYST_ENTRIES_PER_DAY),
            "⏱️ 0DTE paper lane: Signal Lab's 1-min BUY / SELL tag (≤ %d s old) on the 0DTE tab's "
            "names with a SAME-DAY chain → the tab's call / put pick; entries %s–%s ET, "
            "min(%g%% of equity, $%d) a trade, %d a day, exits on the stock first (signal stop / "
            "2R), then the premium (+%d%% / −%d%%), flat by %s. Paper only."
            % (ZDL.SIGNAL_MAX_AGE_SEC, _t(ZDL.ENTRY_OPEN_ET), _t(ZDL.LAST_ENTRY_ET),
               ZDL.RISK_PCT_OF_EQUITY, int(ZDL.MAX_PREMIUM_PER_TRADE), ZDL.MAX_ENTRIES_PER_DAY,
               int(ZDL.PREMIUM_TAKE_PCT), int(ZDL.PREMIUM_STOP_PCT), _t(ZDL.FLATTEN_ET)),
            # 2026-10-21 (BUILD_SPEC19, Ajay "Follow full Gajjala … implement them exactly"): GG's rules
            "🚩 Gajjala lane (paper): the A+ ENTRY alerts that reached your phone, on GG's rules — a "
            "market order at the break once the tape trades the trigger, the alert's stop at the "
            "broker, no target; half of %g%% of equity at risk first, the other half added at "
            "breakeven after the first closed bar, %d or more bars after the entry bar, that closes "
            "above the entry, the rest trails the %d EMA (the %d on Kiss & Fly; out on a "
            "closed bar under it); after the add, the first closed bar closing above every high since "
            "the entry sells %s; never enters during a halt — %s after the resume; an A+ "
            "risks %g× once the month's realized lane P&L covers %d losers at the single rate (no loss "
            "streak, drawdown mode off); risk halves after a losing trade; %d open at most, no day cap, "
            "no earnings shield; flat by %s ET. UNMEASURED."
            # 2026-10-21 (BUILD_SPEC22, Ajay "keep what ever Gajjala says for these"): VR 11.4 / 10.1 / 11.7
            % (GLN.GAJJALA_RISK_PCT, GLN.GG_BE_AFTER_BARS, GLN.GG_TRAIL_EMA, GLN.GG_TRAIL_EMA_KF,
               GLN._frac_word(GLN.GG_PARTIAL_FRAC), GLN._bars_word(GLN.GG_HALT_CALM_BARS), GLN.GG_DOUBLE_MULT,
               GLN.GG_CUSHION_LOSERS, GLN.GAJJALA_MAX_OPEN, _t(GLN.flatten_et())),
            "\U0001F6E1\uFE0F Safety floors — every stock lane (they all buy through "
            "the one entry function): share price ≥ $%.2f and, when the cap is known, market "
            "cap ≥ %s. An unknown cap or a tape under $%dM/day WARNS instead of blocking. "
            "The 🚩 Gajjala lane obeys them only while its switch gajjala_floors is ON (default OFF "
            "since 2026-10-21 — they are the house floors, not GG's); OFF waives the two blocks for "
            "that lane only and records them as warnings."
            % (SFL.MIN_SHARE_PRICE, _b(SFL.MIN_CAP_USD), int(SFL.MIN_DOLLAR_VOL / 1e6)),
            "Every entry is journaled by strategy (minervini / demand_zone / breakout / "
            "catalyst / gajjala / options_zone / zero_dte / manual).",
            # Ajay 2026-09-12 chose "charts and scans only" for the robotics
            # ETFs once this limit surfaced. It is invisible from the board —
            # an ETF just quietly never alerts — so the rules panel says it.
            "\U0001F4CA ETFs chart and scan but NEVER alert. The provider reports no market "
            "cap for a fund, only AUM, and the zone store keeps only a KNOWN cap \u2265 %s \u2014 "
            "so an ETF gets no zone bands and therefore no demand, reversal or supply-break "
            "push. Affects KOID, BOTZ, ROBO, ARKQ, ROBT and every index anchor."
            % _b(SFL.MIN_CAP_USD),
        ],
        "stops": [
            "Minervini stop: %s–%s of entry in a normal tape, %s–%s when difficult, never "
            "over %s; half the average gain once %d trades exist."
            % (_pct(RR.NORMAL_STOP_BAND[0]), _pct(RR.NORMAL_STOP_BAND[1]),
               _pct(RR.DIFFICULT_STOP_BAND[0]), _pct(RR.DIFFICULT_STOP_BAND[1]),
               _pct(RR.ABS_MAX_STOP_PCT), RR.HALF_AVG_GAIN_MIN_TRADES),
            "Minervini target %s–%s (difficult %s–%s), reward:risk ≥ %.0f; stop moves to "
            "breakeven at %.0f× the initial risk."
            % (_pct(RR.NORMAL_PROFIT_BAND[0]), _pct(RR.NORMAL_PROFIT_BAND[1]),
               _pct(RR.DIFFICULT_PROFIT_BAND[0]), _pct(RR.DIFFICULT_PROFIT_BAND[1]),
               RR.MIN_REWARD_RISK, RR.BREAKEVEN_AT_RISK_MULTIPLE),
            "Zone and catalyst lanes: stop %s under the band floor as an absolute price, "
            "floored at %s, never over %s; same breakeven ratchet."
            % (_pct(ZEE.STOP_BUFFER_PCT), _pct(ZEE.RISK_STOP_FLOOR_PCT),
               _pct(RR.ABS_MAX_STOP_PCT)),
            "Sizing: at most %d positions, %d%% of equity each; after %d straight stop "
            "losses size drops to ×%.2g then ×%.2g."
            % (RR.MAX_POSITIONS, int(RR.MAX_POSITION_FRACTION * 100), RR.STREAK_HALVE_AFTER,
               RR.STREAK_MULTIPLIERS[1], RR.STREAK_MULTIPLIERS[2]),
            "Exits the broker refuses outside the session queue and go out at the open.",
        ],
        "alerts": [
            "position_alert on every stop hit, target fill, watchdog exit and queued exit.",
        ],
        "note": "Paper account. Minervini numbers are TLSW pp.291-315 (trading/risk_rules.py); "
                "zone, catalyst and 🚩 Gajjala lanes are owner rules, no book.",
    }

    out["growth"] = {
        "title": "\U0001F680 Explosive Growth", "emoji": "\U0001F680",
        "picks": [
            "Sales up %d%%+ AND quarterly EPS up %d%%+ year-over-year on the latest "
            "reported quarter — and the quarter BEFORE it also growing. That last leg is "
            "what separates a real ramp from a name lapping one bad quarter."
            % (int(GT.MIN_SALES_GROWTH_PCT), int(GT.MIN_EPS_GROWTH_PCT)),
            "NO market-cap floor on this board (his call, 2026-09-11). Every other board "
            "and the trading engine use %s, so a row marked \u26D4 is on the list here and "
            "REFUSED at the broker — the row says which." % _b(SFL.MIN_CAP_USD),
            "Rebuilt Sundays 09:00 ET, after the weekly research refresh writes the "
            "fundamentals it screens on — new Russell entrants join on their own.",
            "Screened over the weekly research cache (the `broad` universe, ~3,700 names), "
            "which is WIDER than the ~2,650 the zone bands are built from — so a row can "
            "qualify and carry no demand read at all. That prints as \u201Cno zone bands\u201D, "
            "never as an empty one.",
        ],
        "stops": [
            "Nothing on this board is a stop or a size. It is a discovery list. "
            + SM.screen_clause(),
        ],
        "alerts": [
            "\U0001F680 %s fires when a board name is inside a tested demand band whose "
            "floor has NEVER been pierced (the one gate that measured, +8.6pp over 31,861 "
            "events), with \u2265 %s room to the first band overhead and the print between "
            "the band floor and %s above its top. One push per name per band per day."
            % (GA.KIND, gate_room, gate_prox),
            "An order block is carried in the push body and gates NOTHING — the ICT study "
            "measured +0.03R over 6,004 signals.",
            "A name the engine will refuse still alerts, labelled \u26D4 — the board has no "
            "cap floor, so silence would hide it.",
        ],
        "note": "Owner screen, no book. Measured %s in a point-in-time replay (%s) "
                "\u2014 a lean, not a finding." % (SM.SCREEN_MEASURED["run_date"],
                                                    SM.SCREEN_MEASURED["doc"]),
    }

    bounce = [
        "Reversal off demand = a session low in the last %d sessions touched a demand band "
        "(or a supply band already broken above) and the print is ≥ max(%s, 1 ATR) above it."
        % (BR.LOOKBACK_SESSIONS, _pct(BR.BOUNCE_MIN_PCT)),
        "Room = distance to the first unbroken PROVEN band overhead: CLEAR, ROOM, NEAR (≤ %s), or "
        "IN_BAND; at highs = print ≥ %d%% of the 252-bar high."
        % (_pct(BR.NEAR_PCT), int(round(BR.NEW_HIGH_TOL * 100))),
        _proven_line(),
        "Order: a reversal off demand with ≥ %s room, then ≥ %s room, then a reversal "
        "heading ⛔ into supply, "
        "then the rest." % (_pct(DR.MIN_ROOM_DEFAULT), _pct(DR.MIN_ROOM_DEFAULT)),
    ]
    out["sepa_bounce"] = {
        "title": "🪃 Reversal from Demand", "emoji": "🪃",
        "picks": bounce,
        "stops": ["A filter, not an entry: the plan (stop, target) lives on the Back in "
                  "Demand board."],
        "alerts": [],
        "note": _DISCLAIMER,
    }
    out["sepa_new_stage2"] = _new_stage2_section()
    out["catalysts"] = {
        "title": "Catalysts room sort", "emoji": "⚡",
        "picks": bounce,
        "stops": ["The 🗞️ catalyst lane buys at most %d per day with a stop %s under the "
                  "demand band floor." % (CE.MAX_CATALYST_ENTRIES_PER_DAY,
                                          _pct(CE.STOP_BUFFER_PCT))],
        "alerts": [],
        "note": _DISCLAIMER,
    }
    out["options"] = {
        "title": "Options lane (paper)", "emoji": "🎛️",
        "picks": [
            "Signal = the same demand-zone touch the stock lane buys: zone-edge near/in row "
            "passing the alert gate (≥ %s room, ≤ %s above the band top), cap ≥ %s, print ≥ $%d."
            % (gate_room, gate_prox, _b(OL.MIN_CAP_USD), int(OL.MIN_UNDERLYING_PRICE)),
            "Long call strike = highest strike at or under the band top with delta %.2f–%.2f; "
            "spread short strike = lowest strike at or above the first supply band (the room target)."
            % (OL.DELTA_LO, OL.DELTA_HI),
            "Expiry %d–%d days out; skip if earnings sits inside the window." % (OL.MIN_DTE, OL.MAX_DTE),
            "Long call by default. IV ≥ %d%%: sell a put SPREAD under the band floor — short put = "
            "highest strike at or under the floor, long put ~%g%% lower, credit ≥ %d%% of the width, "
            "bought back at ≤ %d%% of the credit; no liquid put spread → bull call spread → long call. "
            "Never a naked put."
            % (int(OL.IV_SPREAD_THRESHOLD * 100), OL.PUT_SPREAD_WIDTH_PCT,
               int(OL.MIN_CREDIT_PCT_OF_WIDTH), int(OL.TAKE_PROFIT_PCT_OF_CREDIT)),
            "Liquidity: open interest ≥ %d, bid-ask ≤ %d%% of mid (or ≤ $%.2f)."
            % (OL.MIN_OPEN_INTEREST, int(OL.MAX_SPREAD_PCT_OF_MID), OL.MAX_SPREAD_ABS),
            "%d entry per day, %d open names, one position per underlying; %d contracts sized to "
            "min(%g%% of equity, $%d) premium." % (OL.MAX_OPTIONS_ENTRIES_PER_DAY, OL.MAX_OPEN_OPTIONS,
                                                    1, OL.RISK_PCT_OF_EQUITY, int(OL.MAX_PREMIUM_PER_TRADE)),
        ],
        "stops": [
            "Exit on the underlying, never on the premium: a print under the band floor − %s closes it."
            % _pct(OL.STOP_BUFFER_PCT),
            "Take profit when the underlying reaches the first supply band (the short strike on a spread).",
            "Time exit at %d DTE; close %d days before earnings." % (OL.CLOSE_DTE, OL.EARNINGS_CLOSE_DAYS),
            "Max loss per trade = the premium paid (long call / debit spread).",
        ],
        "alerts": ["position_alert on every options entry, close sent and close filled."],
        "note": "Paper account (Alpaca options level 3). Owner rules from the 2026-09-06 chat, no book.",
    }

    out["quick_bounce"] = {
        "title": "Quick Reversal", "emoji": "🪃",
        "picks": [
            "Historical: a name is on the list when ≥ %d visits to a proven demand band "
            "(tested ≥ %d×) turned QUICK at least %d%% of the time — quick = "
            "the close lifted ≥ max(%s, 1 ATR) off the low on one of the first %d touch days, "
            "or the next session opened ≥ %s above the touch-day close (the KLAC gap)."
            % (QB.MIN_EVENTS, AG.LID_MIN_TOUCHES, int(QB.MIN_QUICK_RATE_PCT),
               _pct(QB.BOUNCE_MIN_PCT), QB.QUICK_MAX_TOUCH_DAYS, _pct(QB.GAP_MIN_PCT)),
            "Live: the print is inside a proven demand band or ≤ %s above its top (under the "
            "band = fell through, not listed), with ≥ %s room to the first proven lid (the "
            "alert gate). Nearest to the band first, most room as the tie-break."
            % (_pct(QB.NEAR_MAX_PCT), _pct(QB.ROOM_MIN_PCT)),
            "Every rate is shown next to the name's own any-day base rate, and the study's "
            "first-half → second-half persistence is printed under the board: a list, not a forecast.",
        ],
        "stops": [
            "Stop %s under the band floor (the paper lane's stop); target = the first proven lid."
            % _pct(QB.STOP_BUFFER_PCT),
            "Paper Auto-Pilot: a demand-zone entry on a Quick Reversal name is journaled as the "
            "quick_bounce lane and flattened at %s ET the same day (day-trade variant)."
            % "15:55",
        ],
        "alerts": ["No separate push: the 🧲 / 🪃 alerts already cover these names."],
        "note": _DISCLAIMER,
    }

    from supply_demand import turning_bullish as TB
    from supply_demand import keltner as KC
    from supply_demand import amd as AMD
    out["turning_bullish"] = {
        "title": "Turning Bullish — Keltner coil & AMD raid", "emoji": "🌀",
        "picks": [
            "Keltner tab: the Bollinger band sits INSIDE a %.1f× Keltner channel "
            "(the squeeze) or released it on the last bar, AND price is in the "
            "upper half of the %.1f× channel (position ≥ %.2f), AND the EMA-%d "
            "midline is higher than it was %d bars ago. All three, or the name "
            "grades 'upper half' and is context rather than a turn."
            % (KC.SQUEEZE_MULT, KC.MULT, TB.COILED_MIN_POSITION, KC.EMA_LEN,
               TB.MID_SLOPE_BARS),
            "AMD tab: a base of %d+ bars whose range fits inside %.1f× its own "
            "median true range (and under %.0f%% of price) had its LOW traded "
            "through and the bar CLOSED back inside it — the stops under the "
            "base are gone and the markup through the top has not happened. "
            "The raid must be within %d sessions: 'turning', his word, taken "
            "literally." % (AMD.MIN_BASE_BARS, AMD.MAX_BASE_ATR,
                            AMD.MAX_BASE_PCT, TB.MAX_RAID_BARS_AGO),
            "'Recent 6 months' = %d trading sessions; a cycle dated older than "
            "that reads as context and never as a turn." % TB.WINDOW_SESSIONS,
            "Both boards print their own FIRE RATE — what share of the scanned "
            "universe the state describes — under the tab. A state that fires "
            "on half the market is a description of the market, and the number "
            "is there so you can see that for yourself. Re-measured 2026-09-14 "
            "on the wide list: Keltner fires on 5.5%% of bars (240 of 3,704 "
            "names on the last close); AMD fires on 15.1%% of bars — 589 of "
            "3,634 names (16.2%%) at the %d-session bound and 759 (20.9%%) at "
            "ten sessions." % TB.MAX_RAID_BARS_AGO,
        ],
        "stops": [
            "No stop, no target and no size: neither board proposes a trade. "
            "The drawn levels are the channel bands and the base edges, which "
            "are where the chart's own structure is, not an entry plan.",
        ],
        "alerts": [
            "MEASURED 2026-09-13 AND BOTH CLAIMS CAME BACK INVERTED; "
            "RE-MEASURED 2026-09-14 on the wide list (~3,700 names). Keltner "
            "HARDENED: 3,704 names / 1,662,135 closed daily bars, coiled bars "
            "returned LESS than every other bar of the same names (21d median "
            "lift −0.55pp, 95% CI −0.72 to −0.37), a coiled name closes above "
            "its upper band within 21 sessions 38.6% of the time against "
            "55.4% for a name in the same upper half with the same rising EMA "
            "and no squeeze — the squeeze makes that break 16.2pp LESS likely "
            "and by itself subtracts (21d −0.25pp, CI −0.47 to −0.06); the "
            "21+-bar coil cell is a null (+0.23pp, CI −0.44 to +0.88). AMD, "
            "3,712 names / 1,592,057 bars, once the detector could FAIL a "
            "cycle (the 2026-09-13 −8.9pp was mostly broken bases still "
            "counted as raids, 237,802 bars of them): STILL INVERTED, smaller "
            "— forward returns −0.36% at 5d and −0.48% at 10d against every "
            "other bar (CIs clear of zero), and against a like-for-like bar "
            "inside its own live base at the same distance below the top a "
            "fresh raid reaches a close above that top 51.9% vs 56.1% — "
            "−4.2pp (CI −6.9 to −1.9), negative in all seven distance "
            "buckets; the board's own 0–3 session cut is −5.6pp (CI −9.0 to "
            "−2.7). Scripts: backend/scripts/turning_bullish_keltner_study.py "
            "and ..._amd_study.py.",
            "NOTHING HERE PUSHES, GATES OR BUYS, and after that measurement "
            "nothing should without a new study saying otherwise. "
            "`keltner.CITED` and `amd.CITED` are both False. The app measured "
            "AMD's nearest relative, the ICT tab, at +0.03R over 6,004 "
            "signals against placebo (2026-09-04) — flat; these two are worse "
            "than flat.",
            "A squeeze is compression, NOT a direction — the Keltner module "
            "says so itself and this board does not overrule it. Direction "
            "here comes from the position and the midline slope, which is a "
            "convention too.",
        ],
        "note": _DISCLAIMER,
    }

    # ── 📈 Bonde ────────────────────────────────────────────────────────────
    # Built from sepa.bonde.MEASURED, never retyped. That dict is the single
    # home for these figures; if a re-run moves one, this panel moves with it.
    try:
        from sepa import bonde as BD
        from sepa.sales import SALES_FLOOR_PCT, SALES_PREFERRED_PCT
        m = BD.MEASURED
        out["bonde"] = {
            "title": "Bonde — his sales screen × the Episodic Pivot",
            "emoji": "📈",
            "picks": [
                "His SALES floor (`sepa/buyable_verdict.py::_bonde_pillar`): "
                "revenue growth year over year at or above his %s floor, AND "
                "THIS APP'S 'character' clause — accelerating, or at least %d "
                "consecutive growth quarters (mis-attributed to him until "
                "2026-09-20). Tiers above the floor are this app's %s mid-tier "
                "and the 100%% boundary of his 'Sales 100%% plus' category."
                % (_pct(SALES_FLOOR_PCT), BD_MIN_CONSEC(),
                   _pct(SALES_PREFERRED_PCT)),
                "The ⚡ Episodic Pivot (`setups/episodic_pivot.py`): a gap of "
                "at least 8% on at least 5× the 50-day average volume, on any "
                "catalyst. Those two numbers are THIS APP'S owner settings, "
                "not figures Bonde published — they are stricter than the PEG "
                "cousin's because this setup has no earnings-calendar filter.",
                "🔎 The last section is NOT on his screen: names that cleared "
                "his floor and were rejected by the character clause. It is "
                "there because that clause measured backwards (below).",
            ],
            "stops": [
                "No stop, no target and no size: this board proposes no trade. "
                "The ⚡ rows print the setup's own trigger/stop/target because "
                "`episodic_pivot` computes them, and the measured expectancy "
                "on that bracket is %s%%." % _sgn_pct(m["expectancy_pct"]),
            ],
            "alerts": [
                "MEASURED %s AND THIS BOARD'S OWN THESIS IS INVERTED. On %d "
                "Episodic Pivots reconstructed from closed bars (%s), the %d "
                "that ALSO passed his sales gate returned a 21-day median "
                "%s%% (win %.1f%%) against %s%% (%.1f%%) for date-matched "
                "non-Pivot names — a lift of %spp, 95%% CI %s to %s. His sales "
                "gate on its own separated nothing at any horizon (%spp, CI "
                "%s to %s). Scripts: %s."
                % (m["run_date"], m["ep_events"], m["window"], m["cell_a_n"],
                   _sgn_pct(m["cell_a_med_21d"]), m["cell_a_win_21d"],
                   _sgn_pct(m["placebo_med_21d"]), m["placebo_win_21d"],
                   _sgn_pct(m["lift_21d"]), _sgn_pct(m["lift_ci"][0]),
                   _sgn_pct(m["lift_ci"][1]), _sgn_pct(m["sales_alone_lift"]),
                   _sgn_pct(m["sales_alone_ci"][0]),
                   _sgn_pct(m["sales_alone_ci"][1]), m["scripts"]),
                "THE CHARACTER CLAUSE MEASURES BACKWARDS, and it is the one "
                "finding that survived every attack: among names clearing his "
                "%s floor, the cohort the gate REJECTS won %.1f%% of the next "
                "21 sessions against %.1f%% for the cohort it accepts "
                "(%spp, CI %s to %s). Clause by clause it is the CONSISTENCY "
                "half; `accelerating` is a null, not a negative. His gate is "
                "NOT edited — the rejected cohort is shown beside it instead."
                % (_pct(SALES_FLOOR_PCT), m["reject_win_21d"],
                   m["pass_win_21d"], _sgn_pct(m["reject_minus_pass_21d"]),
                   _sgn_pct(m["reject_ci_21d"][0]),
                   _sgn_pct(m["reject_ci_21d"][1])),
                "The tiers do not separate on the typical name either: over "
                "%s symbol-bars in %d monthly cross-sections the ≥100%% and "
                "≥25%% tiers beat the scored universe by a MEDIAN of %spp and "
                "%spp at 21 days, both CIs including zero, win rates level "
                "with the market. The mean lift is the right tail and falls "
                "to %spp once the top 5%% of returns are dropped. So the "
                "board never sorts on the 0-100 sales score, and no tier "
                "number prints without its median, its win rate and its "
                "placebo."
                % (f"{m['panel_bars']:,}", m["panel_dates"],
                   _sgn_pct(m["tier_explosive_med"]),
                   _sgn_pct(m["tier_strong_med"]),
                   _sgn_pct(m["tier_strong_mean_trimmed"])),
                "NOTHING HERE PUSHES, GATES OR BUYS. This is not a licence to "
                "short them either — that cohort's 21-day MEAN is −2.18% with "
                "a CI including zero.",
            ],
            "note": _DISCLAIMER,
        }
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: bonde section unavailable: %s", exc)

    # ── 🧨 Explosive read ──────────────────────────────────
    try:
        out["explosive"] = _explosive_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: explosive section unavailable: %s", exc)

    # ── 🎯 Enterable read ──────────────────────────────────
    try:
        out["enterable"] = _enterable_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: enterable section unavailable: %s", exc)

    # ── 🪜 Band structure ──────────────────────────────────
    try:
        out["band_structure"] = _band_structure_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: band structure section unavailable: %s", exc)

    # ── ⚡ Momentum burst ──────────────────────────────────
    try:
        out["momentum_burst"] = _momentum_burst_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: momentum burst section unavailable: %s", exc)

    # ── 🔑 Key levels ──────────────────────────────────────
    try:
        out["key_levels"] = _key_levels_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: key levels section unavailable: %s", exc)

    # ── 📝 DM surge notes ──────────────────────────────────
    try:
        out["dm_surge_notes"] = _dm_surge_notes_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: dm surge notes section unavailable: %s", exc)

    # ── 🧱 Zone pad ────────────────────────────────────────
    try:
        out["zone_pad"] = _zone_pad_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: zone pad section unavailable: %s", exc)
    try:
        # ONE entry under "stops" (the two pad lines joined): the panel caps each
        # category at a few lines and the stop is what the pad moves on every one.
        pad = " ".join(_pad_lines())
        for key in PAD_LINE_SECTIONS:
            sec = out.get(key)
            if isinstance(sec, dict):
                sec["stops"] = list(sec.get("stops") or []) + [pad]
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: zone pad lines unavailable: %s", exc)

    # ── 🚦 QQQ flow ────────────────────────────────────────
    try:
        out["qqq_flow"] = _qqq_flow_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: qqq flow section unavailable: %s", exc)

    # ── 📅 Long Term ───────────────────────────────────────
    try:
        out["long_term"] = _long_term_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: long term section unavailable: %s", exc)

    # ── 🥇 Luk's ───────────────────────────────────────────
    try:
        out["luk"] = _luk_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: luk section unavailable: %s", exc)

    # ── 🎓 Stock Fessor ────────────────────────────────────
    try:
        out["stockfessor"] = _stockfessor_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: stockfessor section unavailable: %s", exc)

    # ── 🕯️ Doji Sweep ──────────────────────────────────────
    try:
        out["doji_sweep"] = _doji_sweep_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: doji sweep section unavailable: %s", exc)

    # ── 🎢 High Beta ───────────────────────────────────────
    try:
        out["high_beta"] = _high_beta_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: high beta section unavailable: %s", exc)

    # ── 🚩 Gajjala's ───────────────────────────────────────
    try:
        out["gajjala"] = _gajjala_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: gajjala section unavailable: %s", exc)

    # ── 📉 Down 40%+ ───────────────────────────────────────
    try:
        out["fallen"] = _fallen_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: fallen section unavailable: %s", exc)

    # ── 🔻 Down 10%+ today ─────────────────────────────────
    try:
        out["drop10"] = _drop10_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: drop10 section unavailable: %s", exc)

    # ── 🩳 Short interest ──────────────────────────────────
    try:
        out["short_interest"] = _short_interest_section()
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: short interest section unavailable: %s", exc)

    return out


def _new_stage2_section() -> dict:
    """🆕 New Stage 2 — the SEPA filter chip + card tag (2026-12-18). Numbers from sepa.stage_turn."""
    from sepa import stage_turn as ST          # lazy: never load the SEPA stack at module level (as :320)
    return {
        "title": "New Stage 2", "emoji": "🆕",
        "picks": ST.rule_lines(),
        "stops": ["A filter and a tag, not an entry: no stop, no target, no size. "
                  "It changes no score, no Enter verdict and no SEPA gate."],
        "alerts": ["No push. Nothing rings when a name turns Stage 2."],
        "note": ("The two session counts are owner settings, not book numbers. UNMEASURED: nothing "
                 "here says a new Stage 2 does better than an old one."),
    }


def _short_interest_section() -> dict:
    """🩳 Short interest — every line is built by `short_interest.read` from its
    own constants (publication day, ingest grace), never typed here. Imported
    LAZILY, like the ⚡ and 📉 sections."""
    from short_interest import read as SR
    return SR.rules_section()


def _tape_control_lines() -> list:
    """🎚️ tape_control (2026-10-16). Ajay: "I wwant you to alert me when the Buyers are winning in tape
    for IREN today." Every number is read from orderflow.tape / trade_flash / tape_control and
    alert_status; no numeric literal and no date in this source (a test walks its AST)."""
    try:
        from orderflow import tape as TP
        from orderflow import tape_control as TC
        from orderflow import trade_flash as TF
        from push import subs
        from . import alert_status as AS
        on = subs.owner_prefs().get(TC.KIND) is True
        pins = ", ".join("%s (%s)" % (p["symbol"], "standing" if p["until"] is None
                                       else "through the close of its pinned session")
                         for p in TC.pins_for(TC.et_today()) if p["active"])
        return ["%s %s (%s): %s — one push when the tape turns to buyers in control: the session's cumulative "
                "delta above zero AND the last %d minutes' delta at or above zero, over the regular prints only "
                "(pre-market counted — the Tape tab's own check), sides by the %s. It rings on the flip — the "
                "first poll that reads it — never again while it holds (a ring that reached no device is tried once more, %d tries at most), again only after a poll reads it lost; "
                "a poll that cannot read the tape never rings and never re-arms. Polled every %d min %s–%s ET "
                "on trading days, silent on closed days. %s"
                % (TC.MARK, TC.KIND,
                   "ON for you by default, owner-only — mute at /notifications" if on
                   else "owner-only, ships OFF — the toggle is at /notifications",
                   pins or "no pinned name", TP.LATE_WINDOW_MIN, TC.RULE_WORD, TC.MAX_PUSH_ATTEMPTS,
                   AS.CADENCE_SEC[TC.KIND] // _HB_SEC_PER_MIN, _hb_hhmm(TF.WATCH_OPEN_ET),
                   _hb_hhmm(TF.WATCH_CLOSE_ET), TC.UNMEASURED_NOTE)]
    except Exception as exc:                          # pragma: no cover - import shim
        log.warning("rules_info: tape_control line unavailable: %s", exc)
        return []


def _qqq_flow_lines() -> list:
    """🚦 QQQ flow (spec qqqflow §4.5 / C15; dated in docs/orderflow/qqq_flow_read.md). Ajay: "But QQQ is based on tech you need to look at major AI
    and Chip and tech related to stocks to constitute that". The word rule, the tape scope, the block rule, the slots
    and the primary cell, every number read from orderflow.qqq_flow / qqq_flow_ledger / qqq_basket / tape / quotes /
    darkpool; no numeric literal and no date in this source (a test walks its AST). Owner-only, display only,
    UNMEASURED — the lines never name a ringing kind. A broken import drops only these lines."""
    try:
        from orderflow import darkpool as DP
        from orderflow import qqq_basket as QB
        from orderflow import qqq_flow as QF
        from orderflow import qqq_flow_ledger as QL
        from orderflow import quotes as QT
        from orderflow import tape as TP
        buyers, sellers, mixed, *_ = QF.READ_WORDS
        slot, arm, horizon = QL.PRIMARY_CELL
        groups = " · ".join(QB.GROUP_LABELS[k] for k in QB.GROUP_SHOW)
        horizon_words = {"close": "that day's close", "next_open": "the next session's open"}
        arm_words = {"price": "%s vs its prior close" % QB.INDEX_SYMBOL, "vwap": "%s vs its VWAP" % QB.INDEX_SYMBOL}
        return [
            "%s QQQ flow (owner-only, on 👀 Watch): which side the tape is on across %s and its %d heaviest AI, chip "
            "and tech holdings — %s — each weighted by its share of %s in Invesco's daily holdings file (GOOGL and "
            "GOOG stay two lines). A holding on no tech roster is left out and named."
            % (QF.MARK, QB.INDEX_SYMBOL, QB.BASKET_N, groups, QB.INDEX_SYMBOL),
            "Tape = Massive trades + NBBO from %s ET, pulled in closed %d-minute buckets every %d min %s–%s ET on "
            "trading days. %s–%s prints are sided at the bid / ask (below %g%% quote coverage the method reads "
            "mixed); earlier and later prints by the tick rule. Auction crosses are never sided."
            % (QF._hm_s(QF.TAPE_OPEN), QF.BUCKET_SEC // _HB_SEC_PER_MIN, QF.BUCKET_SEC // _HB_SEC_PER_MIN,
               QF._hm_s(QF.RIDER_FIRST_HM), QF._hm_s(QF.RIDER_LAST_HM), QF._hm_s(QT.SESSION_START),
               QF._hm_s(QT.SESSION_END), QT.MIN_USEFUL_COVERAGE_PCT),
            "Word = the sign of the index-weighted delta (each name's delta as a share of its own volume × its %s "
            "weight); the session and the last %d minutes must agree — %s / %s — else %s. No dead band: any non-zero "
            "delta has a sign. %s's own tape is read beside it (agrees / disagrees). As of = the last finished pass."
            % (QB.INDEX_SYMBOL, TP.LATE_WINDOW_MIN, buyers, sellers, mixed, QB.INDEX_SYMBOL),
            "Blocks = prints of %s+ shares or $%s+ at any venue — shown in dollars, never read by the word."
            % (format(DP.BLOCK_MIN_SHARES, ","), format(DP.BLOCK_MIN_DOLLARS, ",.0f")),
            "Graded forward: the read is stored at %s ET and graded from %s's first minute bar after it existed, to "
            "%s, beside %s price-only arms (%s). ONE cell was named primary beforehand: the %s %s read → %s. %d "
            "cells are looked at, so a secondary one clearing its interval is expected by chance. Below %d graded "
            "days a cell reads too few to judge. %s — display only: nothing gates, sorts, sizes or enters a lane on it."
            % (" · ".join(QL.SLOTS), QB.INDEX_SYMBOL, " and ".join(horizon_words.get(h, h) for h in QL.HORIZONS),
               len(QL.CONTROL_ARMS), " / ".join(arm_words.get(a, a) for a in QL.CONTROL_ARMS), slot, arm,
               horizon_words.get(horizon, horizon), QL.N_CELLS, QL.MIN_GRADED, QF.LABEL),
        ]
    except Exception as exc:                          # pragma: no cover - import shim
        log.warning("rules_info: qqq_flow lines unavailable: %s", exc)
        return []


def _qqq_flow_section() -> dict:
    """🚦 QQQ flow — its own section (NOT appended to "alerts": test_tape_control_registry pins that list's length).
    No lines (a broken import) → raises, and sections() leaves only this key out."""
    lines = _qqq_flow_lines()
    if not lines:
        raise RuntimeError("qqq_flow lines unavailable")
    from orderflow import qqq_basket as QB
    from orderflow import qqq_flow as QF
    return {
        "title": "QQQ flow — %s and its %d heaviest tech holdings, index-weighted" % (QB.INDEX_SYMBOL, QB.BASKET_N),
        "emoji": QF.MARK,
        "picks": lines,
        "stops": ["No stop, no target, no size: a read of the tape, not a trade."],
        "alerts": [],
        "note": "%s — order flow leads by seconds to about a minute; no study shows it calls the day. Owner-only, "
                "display only; the IBKR book leg is off." % QF.LABEL,
    }


# ── 🎢 High Beta (2026-10-14) ──────────────────────────────────────────────
# Every number below is read from chart_maps.high_beta_tab (HB), the 🔻 / 🛡️
# modules it reuses (D10, RES), orderflow.tape / trade_flash / tape_burst_kinds
# and alert_status — the section source holds no numeric literal (a test walks
# its AST). Whether a kind is ON is read from push.subs.owner_prefs() (the
# keep-set default his devices get), never claimed.
_HB_SEC_PER_MIN = 60                                    # a unit, not a rule
_HB_PCT = 100                                           # a unit, not a rule


def _hb_hhmm(t) -> str:
    return t.strftime("%H:%M")


def _hb_study() -> tuple:
    """(measured, text) from the tab's own study block — the served line, never
    retyped. A missing or malformed block reads as not measured."""
    from chart_maps import high_beta_tab as HB
    blk = HB.study_block()
    if isinstance(blk, dict):
        return blk.get("status") == "measured", blk.get("text") or ""
    return False, blk if isinstance(blk, str) else ""


def _hb_tape_lines() -> list:
    """The two owner-only tape-burst kinds (2026-10-14). Ajay: "I need a tape
    burst notification specific for High Beta stocks from the reselinet
    separately and also other tape bursts from the Chart Maps page". The burst
    rule is the ⚡ trade-flash rule (orderflow.tape), the window and auction
    crosses are trade_flash's, the caps and marks are tape_burst_kinds'."""
    from orderflow import tape as TP
    from orderflow import tape_burst_kinds as TBK
    from orderflow import trade_flash as TF
    from push import subs
    from . import alert_status as AS

    prefs = subs.owner_prefs()

    def on(kind) -> str:
        return ("ON for you by default, owner-only — mute at /notifications" if prefs.get(kind) is True
                else "owner-only, ships OFF — the toggle is at /notifications")

    def every(kind) -> str:
        return ("every %d min %s–%s ET on trading days, silent on closed days"
                % (AS.CADENCE_SEC[kind] // _HB_SEC_PER_MIN, _hb_hhmm(TF.WATCH_OPEN_ET),
                   _hb_hhmm(TF.WATCH_CLOSE_ET)))

    crosses = " / ".join(sorted(TF.AUCTION_CROSS_ET))
    rule = ("a %d-second window with %s+ traded, %s+ of it on one side and %d+ prints (the ⚡ trade-flash rule); "
            "the auction crosses (%s ET), average-price and busted prints are left out, and a name whose last print "
            "is under the house $%g share-price floor is skipped"
            % (TP.BURST_WINDOW_SEC, TF.fmt_dollars(TP.BURST_MIN_DOLLARS), "%g%%" % (TP.BURST_ONE_SIDED * _HB_PCT),
               TP.BURST_MIN_TRADES, crosses, TBK._price_floor()))
    hb, cm = TBK.KIND_HIGHBETA, TBK.KIND_CHARTMAPS
    return [
        "%s %s (%s): the names on this tab, biggest drop first, up to %d — a burst anywhere in the day's range, "
        "at a demand or supply zone too. Burst = %s. Polled %s; one push per poll, every burst listed on /alerts with a "
        "link to its tape. The first poll after a cold start can watch nothing: the list warms on the server and "
        "the next poll reads it."
        % (TBK.HB_MARK, hb, on(hb), TBK.HIGHBETA_MAX_SYMBOLS, rule, every(hb)),
        "%s %s (%s): the names served on every Chart Maps tab opened today or the last session, minus the zone "
        "names ⚡ trade flash watches and minus the %s list and the %s tab (no push in its build — "
        "orderflow.tape_burst_kinds.EXCLUDED_TABS), taken round-robin by each tab's rank, up to %d. "
        "Same burst rule, polled %s."
        % (TBK.CM_MARK, cm, on(cm), TBK.HB_MARK, " / ".join("🕯️ " + t.replace("_", " ") for t in TBK.EXCLUDED_TABS),
           TBK.CHARTMAPS_MAX_SYMBOLS, every(cm)),
        "One burst = one /alerts row (one id per symbol and print second): a burst on a High-Beta name rings as "
        "%s, at a zone or not; a zone burst on any other name stays ⚡ trade flash (muted on your phone, still "
        "listed on /alerts). UNMEASURED — a description of prints, not a signal. Not advice." % TBK.HB_MARK,
    ]


def _hb_levered_line() -> str:
    """🔗 Leveraged-ETF tags (2026-10-14). Ajay: "Can you add a short tag on these
    stocks for their Leverage equivalents like IRE for IREN, VSTL for VST". Every
    number and word list is read from sepa.levered_etf (LE), never typed here."""
    from sepa import levered_etf as LE
    shorts = ("short / inverse funds after the long ones" if LE.INCLUDE_SHORTS else "long funds only")
    return ("%s Leveraged-ETF tags: each name lists the single-stock leveraged ETFs that track it, from the "
            "Massive reference list of active %s funds read once each trading day. A fund is tagged only when its "
            "name states the leverage (above %g×), the direction and the stock — its ticker beside Long / Short / "
            "Bull / Bear, else its exact company name — and it traded on the last session; a crypto coin's symbol "
            "or name (%s) never reads as a stock; any other fund is counted, never guessed. Long first, then leverage, then the most traded; %s. The chip shows %d "
            "tickers, then +n; every tag hides when the list is over %d days old. Display only — the tags sort, "
            "filter and gate nothing."
            % (LE.MARK, " + ".join(LE.FUND_TYPES), LE.MIN_FACTOR_EXCLUSIVE, ", ".join(sorted(LE.COIN_SYMBOLS)),
               shorts, LE.SHOW_MAX, LE.STALE_DAYS))


def _high_beta_section() -> dict:
    """🎢 High Beta — every number read from `chart_maps.high_beta_tab` (HB) and
    the 🔻 / 🛡️ modules it reuses, never typed here. Imported LAZILY, like the
    📉 section: the panel must not load the tab to list the others."""
    from chart_maps import drop10_tab as D10
    from chart_maps import dual_momentum_tab as DMT
    from chart_maps import high_beta_tab as HB
    from chart_maps import high_beta_price_action as PA
    from daytrading import data as DTD

    labels = HB.FILTER_LABELS
    cats = " · ".join(labels[k] for k in HB.CAT_KEYS)
    held = ("ETFs and delisted names" if not HB.INCLUDE_ETFS else "Delisted names")
    rth_close = _hb_hhmm(DTD.ET_RTH_CLOSE)
    served = HB.served_sorts()
    orders = "Orders: %s. %s" % (" · ".join(s["label"] for s in served),
                                 " ".join(HB.order_line(s["key"]) for s in served))
    if PA.enabled():                                  # the strong / weak views (2026-12-26), off by default
        orders = " ".join((orders, PA.RULES, PA.NOTE, PA.SOURCE))
    measured, study = _hb_study()
    try:
        alerts = _hb_tape_lines()
    except Exception as exc:                          # pragma: no cover - import shim
        log.warning("rules_info: high beta tape lines unavailable: %s", exc)
        alerts = ["The tape-burst rules could not be read this build — /notifications lists both kinds."]
    picks = [
        "Scanned: every stock in the full universe plus the Nasdaq-100 (its Wikipedia list — members carry a QQQ "
        "badge and the %s box keeps only them; when the list cannot be read there is no badge and the box passes "
        "no name). %s are counted, never rated." % (labels["qqq"], held),
        "β = cov/var of the last %d daily log returns against %s before this session (sepa/beta.py, the app's "
        "one-year beta; never today's bar). A name with fewer than %d returns on file has no β — counted, never "
        "listed." % (HB.BETA_LOOKBACK, HB.BENCH, HB.BETA_LOOKBACK),
        "Three categories, each name badged with every one it is in; the tab lists the union: %s (the top %g%% of "
        "the rated stocks by β, ties at the cut included). Ticked boxes match ANY by default; “%s” keeps only "
        "the names passing every ticked box." % (cats, HB.TOP_PCT, DMT.MODE_ALL_LABEL),
        "Today's move = the print against the official prior close: the exchange's prior-day close when it sits "
        "within %s of the cached daily close, else the cached close. In regular hours the live snapshot "
        "(re-read about every %d seconds); after %s ET the regular-session close; before the open, overnight, "
        "weekends and holidays the last closed session. Held out and named, not read: a live prior close more "
        "than %s off the cached one, or a %g× or larger move (the price layer's own guard). No print today reads "
        "“no print”, never a zero move."
        % (_pct(D10.PREV_CLOSE_TOL_PCT), HB.LIVE_TTL_SEC, rth_close, _pct(D10.PREV_CLOSE_TOL_PCT),
           D10.GLITCH_RATIO),
        "Default view: the names red today; “%s” lists every High-Beta name, the green ones after the red. %s: "
        "today's move %g%% or more under the official prior close."
        % (HB.VIEW_LABEL, labels["d5"], HB.DOWN_CHIP_PCT),
        orders,
        "%s beside β on every row and card: the sample stdev of the last %d daily %% returns — the σ the 🛡️ "
        "cards print. 🛡️ rates its own β on %% returns, so one name can print two β values."
        % (HB.STAT_SIGMA, HB.SIGMA_BARS),
    ]
    # 🔗 rides on the σ line (also "on every row and card"): the panel keeps <= 8 picks per section.
    try:
        lev_line = _hb_levered_line()
        picks.append(" ".join((picks.pop(), lev_line)))
    except Exception as exc:                          # noqa: BLE001 — the panel keeps every other line
        log.debug("rules_info: high beta levered line unavailable: %s", exc)
    if study:
        picks.append(study)
    note = _DISCLAIMER if measured else (
        "UNMEASURED — no study here says what a High-Beta stock does in the sessions after a down day; every "
        "order above is an order, not a forecast. Nothing here gates a scan, sizes a position or enters a lane. "
        + _DISCLAIMER)
    return {
        "title": "%s — β ≥ %.1f, β ≥ %.1f or the top %g%% by β, with today's move"
                 % (HB.TAB_LABEL, HB.B15_MIN, HB.B20_MIN, HB.TOP_PCT),
        "emoji": HB.MARK,
        "picks": picks,
        "stops": ["No stop, no target, no size: a list and its reads. The demand band on each card is the demand "
                  "engine's own."],
        "alerts": alerts,
        "note": note,
    }


# ── 🚩 Gajjala's (2026-10-13) ──────────────────────────────────────────────
# Every number below is read from chart_maps.gajjala.constants (GC) or the
# daytrading session clock — the section source holds no numeric literal (a
# test walks its AST). A constant still None (an unanswered HIS CALL) prints
# "waiting for your number (Hn)", never "None".
_GG_SEC_PER_MIN = 60                                    # a unit, not a rule
_GG_PCT = 100                                           # a unit, not a rule
_GG_TYPE_WORDS = {"CS": "common stock", "ADRC": "ADRs"}  # Massive reference type codes → words


def _gg_v(name: str, fmt: str = "%g") -> str:
    from chart_maps.gajjala import constants as GC
    val = getattr(GC, name, None)
    if val is None:
        h = next((h for h, names in GC.PLACEHOLDERS.items() if name in names), "?")
        return "waiting for your number (%s)" % h
    return val if isinstance(val, str) else fmt % val


def _gg_part(name: str) -> str:
    """A fraction constant in common words ("half", "70% of") through detectors.part_words; the waiting text when
    unset (2026-11-10, plain words)."""
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import detectors as GD
    x = getattr(GC, name, None)
    return GD.part_words(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else _gg_v(name)


def _gg_n(name: str) -> str:
    from chart_maps.gajjala import constants as GC
    val = getattr(GC, name, None)
    return "{:,}".format(int(val)) if isinstance(val, (int, float)) else _gg_v(name)


def _gg_hhmm(t) -> str:
    return t.strftime("%H:%M")


def _gg_label(key: str) -> str:
    from chart_maps.gajjala import constants as GC
    return {k: "%s %s" % (e, lb) for k, e, lb in GC.SUBS}.get(key, key)


def _gg_potential_lines() -> list:
    """🧠 gajjala_potential (2026-10-15) — Ajay: "Give me an alert all continous
    tracker on these specifically when I get alert I will jump on to ride the
    wave". The two lines are composed by the ONE engine,
    `chart_maps.gajjala.potential.rules_lines()` (every number a constant or the
    session clock), never retyped here. LAZY, like the section itself; a module
    that is not on the path yet (or fails) answers no lines rather than a guess."""
    try:
        from chart_maps.gajjala import potential as PT
    except ImportError as exc:                     # pragma: no cover - import shim
        log.warning("rules_info: gajjala potential lines unavailable: %s", exc)
        return []
    return [str(x) for x in PT.rules_lines()]


def _gg_trader_clause() -> str:
    """📌 2026-10-27 (Ajay "Add them to Gajjals, they are pretty good"; BUILD_SPEC26 §3.3) — the scanner pick's trader
    clause, built by chart_maps.gajjala.trader_names (never retyped here): " " + the clause, or "" when no trader is
    flagged or the module cannot load (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import trader_names as TN
        clause = TN.rules_clause()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala trader clause unavailable: %s", exc)
        return ""
    return " " + clause if clause else ""


def _gg_promo_clause() -> str:
    """🎪 2026-10-29 (Ajay "should we pull stocks from PROMO circuit by default every day"; BUILD_SPEC32 D4) — the
    section note's 🎪 clause, built by chart_maps.gajjala.promo_names (never retyped here): " " + the clause, or ""
    when the module cannot load (the panel never breaks on it). In the note (before the one-minute clause), not the
    scanner pick: the pick's 📌 clause stays its last words."""
    try:
        from chart_maps.gajjala import promo_names as PN
        clause = PN.rules_clause()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala promo clause unavailable: %s", exc)
        return ""
    return " " + clause if clause else ""


def _gg_break_clause() -> str:
    """⚡ 2026-11-11 (Ajay "Here is how he enters please tell me to enter based on this"; entry spec §3.1, WP-BRK) — the
    section note's ONE clause on the ⚡ break push, built by chart_maps.gajjala.break_watch.rules_line() (every number a
    constant, the mode read at call time — never typed here): " " + the line, or "" when the module cannot load or the
    line raises (the panel never breaks on it). In the note, beside the 📌 / 🎪 / one-minute / 🧪 clauses — the 🧠 lines
    of `alerts` stay exactly potential.rules_lines()."""
    try:
        from chart_maps.gajjala import break_watch as BW
        line = BW.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala break clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_fade_cross_clause() -> str:
    """🔀 2026-11-15 (Ajay "I like how you put the 9 EMA and 21 ema cross over for OMH can you add an alert in horizonal
    fade when that happens?") — the section note's ONE clause on the ➖ Fade EMA cross, built by
    chart_maps.gajjala.alerts.fade_cross_rules_line() (every number a constant, the mode read at call time — never typed
    here): " " + the line, or "" when the module cannot load or the line raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import alerts as GAL
        line = GAL.fade_cross_rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala fade cross clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_vol_dried_clause() -> str:
    """💧 2026-11-24 (Ajay "Can you send me notification of volume dried please..") — the section note's ONE clause on
    the "Armed, volume dried" push, built by chart_maps.gajjala.vol_dried.rules_line() (every number a constant, the
    mode read at call time — never typed here): " " + the line, or "" when the module cannot load or the line raises
    (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import vol_dried as GVD
        line = GVD.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala vol dried clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_run_bases_clause() -> str:
    """📶 2026-11-15 (Ajay "There is a concept of 3 bases and climax run can you bake that in to the app please" · "I
    need that tracked in to Gajjala's") — the section note's ONE clause on GG's base count, built by
    chart_maps.gajjala.run_bases.rules_line() (every number a constant read at call time — never typed here): " " + the
    line, or "" when the module cannot load or the line raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import run_bases as RB
        line = RB.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala base count clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_ema_blink_clause() -> str:
    """🔀 2026-11-15 (Ajay "On All of the charts and also the tabs I need a new blinker to show me EMA uptrends 9
    crossing over 21 EMA please..") — the section note's ONE clause on the card / tab blinker, built by
    chart_maps.ema_blink.rules_line() (every number a constant read at call time — never typed here): " " + the line,
    or "" when the module cannot load or the line raises (the panel never breaks on it)."""
    try:
        from chart_maps import ema_blink as EB
        line = EB.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala ema blink clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_cross_clause() -> str:
    """👀 2026-11-15 (Ajay "I need dashboard to add tickers to Gajjalas watch dashboard … from the videos I notice that
    when ever 9 EMA crosses over 21 EMA on uptrend is where the bullish momentum started I need alerts on these from 1
    min") — the section note's ONE clause on the watch's cross push (frames from its constants), built by
    chart_maps.gajjala_watch.cross_alerts.rules_line() (every number a constant, the mode read at call time — never typed
    here): " " + the line, or "" when the module cannot load or the line raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala_watch import cross_alerts as GWX
        line = GWX.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch cross clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_auto_clause() -> str:
    """🤖 2026-11-17 (Ajay "Can you add more stocks in to watch list basically I need portentials from Gajjals's 1 min and
    regular and also Audited potentials with good volume to Watchlist on an interval.. Remove as they are not
    progressing") — the section note's ONE clause on the watch's auto section, built by
    chart_maps.gajjala_watch.auto.rules_line() (every number a constant read at call time — never typed here): " " + the
    line, or "" when the module cannot load or the line raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala_watch import auto as GWA
        line = GWA.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch auto clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_rules_clause() -> str:
    """✅ 2026-11-24 (spec watchall §3.4 [C9] — Ajay "Anytime stocks qualify all his rules should be auto added to the
    Watch list so I can keep tracking them later") — the section note's ONE clause on the Watch's ✅ all-rules list, built
    by chart_maps.gajjala_watch.allrules.rules_line() (every number a constant read at call time — never typed here):
    " " + the line, or "" when the module cannot load or the line raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala_watch import allrules as GWR
        line = GWR.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch all-rules clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_si_ssr_clause() -> str:
    """⛔🩳🔒 2026-11-24 (spec sissr rev 2 §3.6 — Ajay "Days past little bit like AKAN is what I am mainly looking for")
    — the section note's ONE clause on the SI / SSR / Reg SHO names of GG's pass and their 👀 Watch section, built by
    chart_maps.gajjala.si_ssr_names.rules_clause() (every number a constant read at call time — never typed here):
    " " + the sentence, or "" when the module cannot load or the sentence raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import si_ssr_names as SSN
        line = SSN.rules_clause()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala si/ssr clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_runners_clause() -> str:
    """📅 2026-11-22 (spec watch_org §3.7 — Ajay "use that space between the parent tab of Gajjala and watch tab to be for
    previous day runners but remove them if they don’t run the current day") — the section note's ONE clause on the 📅
    rule, the strip order and its leave rule incl. the stale guard, built by chart_maps.gajjala_watch.runners.rules_line()
    (every number a constant read at call time — never typed here): " " + the line, or "" when the module cannot load or
    the line raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala_watch import runners as GWR
        line = GWR.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch runners clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_runseat_clause() -> str:
    """📅 2026-11-26 (spec watchrun §3.3 — Ajay "Ok then add them to our watch list and track them please" · "Make it 30%
    please after A+") — the ONE clause on the 📅 Runners list kept two weeks on the Watch, built by
    chart_maps.gajjala_watch.runseat.rules_line() (the LIVE reading's sentence, every number a constant read at call
    time — never typed here): " " + the line, or "" when the module cannot load or the line raises."""
    try:
        from chart_maps.gajjala_watch import runseat as GWRS
        line = GWRS.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch runseat clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_eod_clause() -> str:
    """🌆 2026-11-30 (spec onwatch rev 2 §4 WP-A — Ajay "From toda, I would like you to add EOD high demand ones in to
    watch list..." · "Don't add it as a separate tab but bake them in to watch list.. Its just a criteraia..") — the ONE
    clause on the end-of-session names seated as 🤖 rows on the Watch, built by
    chart_maps.gajjala_watch.eodwatch.rules_line() (every number a constant read at call time — never typed here):
    " " + the line, or "" when the module cannot load, the line raises or the switch is off."""
    try:
        from chart_maps.gajjala_watch import eodwatch as GWE
        line = GWE.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch eod clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_eodpot_clause() -> str:
    """🌙 2026-12-02 (spec eodpot rev 2 §3.3 — Ajay "Can you add a tag or make the potentials to watch list EOD
    automatically..") — the ONE clause on the 🌙 EOD potentials mark on the Watch, built by
    chart_maps.gajjala_watch.eodpot.rules_line() (imported lazily through C.EODPOT_MODULE; every word and number a
    constant read at call time — never typed here): " " + the line while C.EODPOT_ON, "" when the switch is off, the
    module cannot load or the line raises."""
    try:
        import importlib
        from chart_maps.gajjala_watch import constants as GWC
        if not GWC.EODPOT_ON:
            return ""
        line = importlib.import_module(GWC.EODPOT_MODULE).rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch eodpot clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_like_clause() -> str:
    """🧘 2026-11-27 (spec gglike rev 2 §4 main-session — Ajay "find calmer and better setups.. I want to make sure we are
    finding similar setups to Gajjala") — the section note's ONE clause on the 🧘 GG-like calm check (display only),
    built by chart_maps.gajjala.gg_like.rules_line() (every number a constant read at call time — never typed here):
    " " + the line, or "" when the module cannot load or the line raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import gg_like as GGL
        line = GGL.rules_line()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala gg-like clause unavailable: %s", exc)
        return ""
    return " " + line if isinstance(line, str) and line else ""


def _gg_watch_overlays_clause() -> str:
    """📈📐 2026-11-23 (spec vwapzones §3.6b — Ajay "can you add vwap and supply demand zone in the daily time frame on
    the watch list please" / "Add vwap and supply demand too") — the section note's clause on the Watch's VWAP line and
    daily supply & demand zones (display only), built by chart_maps.gajjala_watch.vwap.rules_line() and
    chart_maps.gajjala_watch.levels.rules_line() (every number a constant read at call time — never typed here). Each
    half in its OWN try: a broken or absent module drops only its half; the panel never breaks on it."""
    out = ""
    try:
        from chart_maps.gajjala_watch import vwap as GWV
        line = GWV.rules_line()
        out += " " + line if isinstance(line, str) and line else ""
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch vwap clause unavailable: %s", exc)
    try:
        from chart_maps.gajjala_watch import levels as GWL
        line = GWL.rules_line()
        out += " " + line if isinstance(line, str) and line else ""
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch zones clause unavailable: %s", exc)
    return out


def _gg_watch_broker_clause() -> str:
    """🚫 2026-11-19 (spec watchfid, Ajay "Add a button to say not in fidelity, AZI and CHSN are not in fidelity don't add
    them to watch list") — the 🚫 stops line's ONE Watch-exception clause, built by
    chart_maps.gajjala_watch.auto.broker_words() (the switches read at call time — never typed here): " On 👀 Gajjala's
    Watch, by your word, " + the phrase + ".", or "" when the module cannot load, the phrase raises or is None."""
    try:
        from chart_maps.gajjala_watch import auto as GWA
        w = GWA.broker_words()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala watch broker clause unavailable: %s", exc)
        return ""
    return " On 👀 Gajjala's Watch, by your word, " + w + "." if isinstance(w, str) and w else ""


def _gg_one_minute_clause() -> str:
    """🚩 2026-10-27 (Ajay "Can you create a new page, I would like you to do the same logic of Gajjalas but on 1 min
    candles please."; BUILD_SPEC27 §3.7) — the section note's ONE clause on the one-minute page, built from
    chart_maps.gajjala.variant GG1 (its frames' minutes) and GC.GG1M_RECORD_FROM, never typed: " " + the clause, or ""
    when the module cannot load (the panel never breaks on it). 2026-10-29 (BUILD_SPEC29 critic F2, words only — Ajay
    "Only give me Gajjalas chart notifications from both tabs,"): the push half follows V.push_mode(GG1) at call time,
    the live date V.LIVE_SINCE_1M — never typed here. ⏹ 2026-11-18 (Ajay "This is good info stop 1 min tab it was a
    good experiment"): while the page is retired (`not V.enabled(GG1)`) the clause is V.word("rules_clause", GG1) — the
    retired sentence from the ONE words engine."""
    try:
        from chart_maps.gajjala import constants as GC
        from chart_maps.gajjala import variant as V
        v = V.GG1
        if not V.enabled(v):
            return " " + V.word("rules_clause", v)
        p, s = V.frame_minutes(v.primary, v), V.frame_minutes(v.slow, v)
        live = V.push_mode(v) == "live"
        since = V.LIVE_SINCE_1M if live else None
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala one-minute clause unavailable: %s", exc)
        return ""
    push = ("its alerts ring your phone since %s by your call; from %s until then they were recorded in shadow, never "
            "sent." % (since, GC.GG1M_RECORD_FROM)) if live else "its alerts are recorded in shadow, never sent."
    return (" 🚩 %d-minute page: the same rules on CLOSED %d-minute bars (the Fade on %d-minute first), about once a "
            "minute over the same list — a Cheetah variant by your call (%s); %s" % (p, p, s, GC.GG1M_RECORD_FROM, push))


def _gg_audited_clause() -> str:
    """🧪 2026-11-01 (Ajay "I would like you to create a new tab for Gajjals when you modifiy with audit of End of day..
    Gajjals-Audited  So we can keep track of improvements on this tab"; BUILD_SPEC gg-audited §3.7 / WP-D) — the
    section note's ONE clause on the audited tab, built by chart_maps.gajjala.audited_rules.rules_clause() (every rule
    number formatted from that registry's constants, never typed here): " " + the clause, or "" when the module cannot
    load or the clause raises (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import audited_rules as AUD
        clause = AUD.rules_clause()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala audited clause unavailable: %s", exc)
        return ""
    return " " + clause if isinstance(clause, str) and clause else ""


def _gg_divergence_clause() -> str:
    """🧨 2026-11-18 (Ajay "yes should do a track recird fir the divergence aftger EMA 9 Cross over bullish") — the
    section note's ONE row on the 🧨 Divergence sub (record only): every number a GC.DIVERGENCE_* / EMA constant read at
    call time, never typed here (the study's 0.555… level is never printed — its constant is the full float). The note,
    not a pick / stop / alert line: those lists are pinned (8 picks, ≤ 6 stops, the alerts = the A+ line + the 🧠
    engine's own). " " + the clause, or "" when the constants cannot be read (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import constants as GC
        from chart_maps.gajjala import tab as GTAB
        tf5, _tf15 = GTAB.TFS                               # the 5-minute frame word, read off the tab (no literal)
        clause = ("🧨 Divergence (record only): listed at the first closed %s-min bar with the %d EMA ≥ the study's "
                  "%dth-percentile gap over the %d EMA in %d-bar ATRs, volume rising %d bars; graded by the study's "
                  "exit; no push, no gate."
                  % (tf5.rstrip("m"), GC.EMA_FAST, GC.DIVERGENCE_LEVEL_PCT, GC.EMA_SLOW,
                     GC.DIVERGENCE_ATR_PERIOD, GC.DIVERGENCE_V2_RUN))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala divergence clause unavailable: %s", exc)
        return ""
    return " " + clause


def _gg_diverging_clause() -> str:
    """🌱 2026-11-18 (Ajay "For the divergence thing create a separate tab that are potentially diverging with uptrend
    and volume breakout.") — the section note's ONE row on the 🌱 Diverging sub (a forming read, served only): every
    number a GC constant read at call time (the 🧨 cut is named, never printed — its constant is the full float; the
    floor is K11_MIN_SESSION_VOLUME, his pushes' floor). " " + the clause, or "" when a constant cannot be read (the
    panel never breaks on it)."""
    try:
        from chart_maps.gajjala import constants as GC
        from chart_maps.gajjala import tab as GTAB
        tf5, _tf15 = GTAB.TFS                               # the 5-minute frame word, read off the tab (no literal)
        clause = ("🌱 Diverging (forming read only): listed on the latest stored %s-min bar when the %d EMA crossed "
                  "above the %d today, the close sits above a rising %d EMA, the %d−%d gap in %d-bar ATRs widened on "
                  "each of the last %d bars and stayed under the 🧨 cut on every bar since that cross, the bar's volume "
                  "is ≥ %.1f× its last %d bars' mean and today's volume clears GG's %s-share floor; no push, no gate, "
                  "no record."
                  % (tf5.rstrip("m"), GC.EMA_FAST, GC.EMA_SLOW, GC.EMA_SLOW, GC.EMA_FAST, GC.EMA_SLOW,
                     GC.DIVERGENCE_ATR_PERIOD, GC.DIVERGING_WIDEN_BARS, GC.DIVERGING_BAR_VOL_MULT,
                     GC.DIVERGING_BAR_VOL_LOOKBACK, f"{int(GC.K11_MIN_SESSION_VOLUME):,}"))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala diverging clause unavailable: %s", exc)
        return ""
    return " " + clause


def _gg_high_si_clause() -> str:
    """🩳 2026-11-23 (Ajay "Can you create a tab similarly like Divergent with high charging tested, SHO tag, and low
    floats similar to what we've done in Divergent tab under Gazilla?" — voice typing: "high charging tested" = high
    short interest, "Gazilla" = Gajjala) — the section note's ONE row on the 🩳 High SI sub: the tier words read off
    short_interest.read.TIER_WORDS, the cap off GC.HIGH_SI_MAX_FLOAT, the push line = high_si.push_text() (the 🔕
    sentence while the push is off — the same function, never a second sentence). " " + the clause, or "" on any
    exception (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import constants as GC
        from chart_maps.gajjala import high_si as HS
        from short_interest import read as SR
        hi, ex = SR.TIER_WORDS[SR.TIER_HIGH], SR.TIER_WORDS[SR.TIER_EXTREME]
        live = HS._live()                                   # THE mode read (high_si.push_mode, fail closed)
        rings = (" — and the names its %d / %d EMA cross push rings for —" % (GC.EMA_FAST, GC.EMA_SLOW)) if live else ""
        clause = ("🩳 High SI: a name on his list is listed when its short interest reads %s or %s on the house ladder "
                  "and its float is at or under %s shares, on BOTH float reads (the float stored with the "
                  "short-interest record and the card's Float chip must agree — a name they disagree on is counted, "
                  "never listed); the 🩳 tier picks this list%s while every other 🩳 surface stays display only. %s"
                  % (hi, ex, f"{int(GC.HIGH_SI_MAX_FLOAT):,}", rings, HS.push_text()))
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala high si clause unavailable: %s", exc)
        return ""
    return " " + clause


def _gg_high_si_ssr_new_clause() -> str:
    """⛔ 2026-11-24 (Ajay "What are the SSR stocks today" · "Can you add it to short interest tab" · "The new ones";
    SPEC ssrlist §4 main-session [C7a]) — the section note's ONE row on the ⛔ new-SSR list of the 🩳 High SI sub: the
    sentence is high_si.ssr_new_rules_line() (the tier words read at call time there, never retyped here). Right after
    the 🩳 clause, before the 🧾 line. " " + the sentence, or "" on any exception (the panel never breaks on it)."""
    try:
        from chart_maps.gajjala import high_si as HS
        line = HS.ssr_new_rules_line()
        if not isinstance(line, str) or not line.strip():
            return ""
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala high si ssr new clause unavailable: %s", exc)
        return ""
    return " " + line


# 🧾 2026-11-23 — the check kinds of accountability.CHECK_META in words (a label, not a rule).
_GG_JOURNAL_KIND_WORDS = {"hard": "a GG rule", "soft": "a warning", "info": "information only"}


def _gg_journal_clause() -> str:
    """🧾 2026-11-23 (spec accountability §4 WP-BE3 — Ajay "Please create a rule to warn me to not over trade and hold me
    accountable if I am missing out any gajjalas rules") — the section note's ONE list "🧾 your journal checks (GG)":
    A1–A11 and O2–O4, each with its rule words and quote ref read off accountability.CHECK_META / QUOTES (never
    retyped), every number a constant read at call time (GC.MY_DAY_CAP / MY_DAY_CAP_QUIET / MY_REENTRY_MIN /
    MY_REENTRY_BARS / RUN_BASE_FRAME / NO_TRADE_AFTER_OPEN_MIN, GLN.GG_LOSS_RISK_CUT, the daytrading session clock).
    The MINE numbers say "MINE — HIS CALL #n". In the note, not a pick / stop / alert line: those lists are pinned and
    the panel renders only those three plus the note. Before the one-minute clause (the 🧪 test pins the note's tail).
    " " + the clause, or "" on any exception (the panel never breaks on it). Words only: nothing here gates or pushes."""
    try:
        from datetime import date as _date, datetime as _dt, timedelta as _td
        from chart_maps.gajjala import accountability as AC
        from chart_maps.gajjala import constants as GC
        from daytrading import data as DTD
        meta = AC.CHECK_META
        open_ = _gg_hhmm(DTD.ET_RTH_OPEN)
        quiet_end = _gg_hhmm((_dt.combine(_date.min, DTD.ET_RTH_OPEN)
                              + _td(minutes=GC.NO_TRADE_AFTER_OPEN_MIN)).time())
        frame_min = int(GC.RUN_BASE_FRAME.rstrip("m"))
        extra = {
            "A2": "a tap in %s–%s ET, his first %d minutes" % (open_, quiet_end, GC.NO_TRADE_AFTER_OPEN_MIN),
            "A3": "a tap before %s or from the close (%s ET on a full day)" % (open_, _gg_hhmm(DTD.ET_RTH_CLOSE)),
            "A4": "no stop, or a stop at or over your entry",
            "A5": "printed, never a flag",
            "A7": ("after a losing trade your next $ risk stays ≤ %g× that trade's $ risk (his cut), a win puts it back "
                   "to full (the lane's engine — MINE — lane HIS CALL #18), no shares typed = not judged"
                   % GLN.GG_LOSS_RISK_CUT),
            "A8": ("a re-entry on the same name under %d min (%d bars of %d min, his “a couple of bars”) after an exit at "
                   "or under your typed stop — MINE — HIS CALL #3" % (GC.MY_REENTRY_MIN, GC.MY_REENTRY_BARS, frame_min)),
            "A9": "graded B with no reason typed",
            "A10": "you tapped impulse",
            "A11": "you tapped discipline broke",
            "O2": ("warns before trade #%d of the day and flags it (#%d on a quiet strip day), an add or a voided tap is not counted "
                   "— your line, MINE — HIS CALL #2 (GG gives no cap)" % (GC.MY_DAY_CAP, GC.MY_DAY_CAP_QUIET)),
            "O4": "the strip's quiet read at your tap, silent before the first pass",
        }
        _six, week_q, _journal = AC.QUOTES
        week = ("%s words only: your entries this week, nightly (%s %s · VR M4, a paraphrase)"
                % (AC.WEEK_ID, week_q["source"], week_q["ts"]))
        items = []
        for cid, (kind, rule, ref) in meta.items():
            more = extra.get(cid)
            items.append("%s %s: %s%s (%s)" % (cid, _GG_JOURNAL_KIND_WORDS.get(kind, kind), rule,
                                               " — " + more if more else "", ref))
            if cid == "O2":
                items.append(week)                              # O2, O3, O4 in order
        if week not in items:
            items.append(week)
        clause = ("🧾 your journal checks (GG) — your 🧾 tap is graded against his rules when the page reads it; words "
                  "only, never a gate, a push or a block on your broker; times are your taps, not fills; size, open "
                  "positions and Plaid are not checked (HIS CALLs #8 / #7 / #11): " + "; ".join(items) + ".")
    except Exception as exc:                                    # noqa: BLE001
        log.warning("rules_info: gajjala journal clause unavailable: %s", exc)
        return ""
    return " " + clause


def _gg_bottom_word() -> str:
    """🚫 2026-11-09 (Ajay: "The ones I am reporting they are not on Fidelity put them at the bottom") — the ONE served
    word, tab.BROKER_BOTTOM_TEXT, never retyped (lazy: tab imports this package's engines)."""
    from chart_maps.gajjala import tab as GTAB
    return GTAB.BROKER_BOTTOM_TEXT


def _gajjala_section() -> dict:
    """🚩 Gajjala's — every number read from `chart_maps.gajjala.constants` (GC)
    and `daytrading.data`'s session clock, never typed here. Imported LAZILY,
    like the 📉 section: the panel must not load the tab to list the others."""
    from datetime import date as _date, datetime as _dt, timedelta as _td
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import break_rule as GBR           # 🕯 2026-12-01 — the body-close rule line (BR is bounce_room here)
    from chart_maps.gajjala import detectors as GD             # K11 2026-10-21 — the served words only (K11_WHY …)
    from chart_maps.gajjala import tab as GT
    from chart_maps import live_card as LC                # 🔴 2026-10-21 (BUILD_SPEC20 D6) — display constants only
    from daytrading import data as DTD

    tf5, tf15 = GT.TFS
    live_tf, live_tf15 = LC.vs_tf_minutes()                # the same TFS, in minutes (live_card's own parse)
    e9, e21 = GC.EMA_FAST, GC.EMA_SLOW
    push_open = _gg_hhmm((_dt.combine(_date.min, DTD.ET_RTH_OPEN)
                          + _td(minutes=GC.NO_TRADE_AFTER_OPEN_MIN)).time())
    rth_close = _gg_hhmm(DTD.ET_RTH_CLOSE)
    ah_close = _gg_hhmm(DTD.ET_AFTERHOURS_CLOSE)
    cadence = GC.PASS_CADENCE_SEC // _GG_SEC_PER_MIN
    types = (" and ".join(_GG_TYPE_WORDS.get(t, t) for t in sorted(GC.SCAN_INSTRUMENT_TYPES, reverse=True))
             if GC.SCAN_INSTRUMENT_TYPES else "every instrument type")
    levels = " / ".join("$%g" % x for x in GC.PSY_LEVELS)
    depth = " and ".join(_gg_label(k) for k in GC.K3_DEPTH_SETUPS)
    long_flag = ("longer, up to %s bars = “long flag”, listed, never A+; longer still = invalid"
                 % _gg_v("K4_BF_LONG_FLAG_MAX", "%d") if GC.K4_BF_LONG_FLAG_MAX is not None
                 else "longer = invalid")
    kf_honor = ("every pullback bar closes at or above the %d EMA, " % e9 if GC.KF_HONOR_ALL_PULLBACK_CLOSES else "")
    kf_near = ("; no kiss but everything else = “near-kiss”, listed, never A+" if GC.KF_ALLOW_NO_TOUCH else "")
    hf_trig = ("the base's high" if GC.HF_TRIGGER == "base_high" else "the prior bar's high")
    vcp_b = ("; exactly one of those two missed = “%s — imperfect”, listed, never pushed" % GC.VCP_B_GRADE
             if GC.VCP_B_READS else "")
    vcp_min = GC.vcp_list_min_cycles()                  # BUILD_SPEC18 D5 — the 🌀 listing rule, from the one switch
    vcp_list = (", carded from %d contractions (fewer are counted, not listed)" % vcp_min
                if vcp_min is not None else "")
    rule = GC.K8_FAIL_EVENT_RULE
    fail_rule = GD.FAIL_RULE_WORDS.get(rule) or _gg_v("K8_FAIL_EVENT_RULE")      # the ONE map (2026-11-10)
    # 🕯 2026-12-01 (Ajay "For triggers Ineed the candle body to go over not the wick") — words about THE RULE as it runs
    # now: the 💋 entry verb, and GBR.rules_line() riding the Entry line (the stops keep their six-line shape)
    body_rule = GBR.live_is_body()
    kf_break = "closes above" if body_rule else "trades over"
    break_line = (" " + GBR.rules_line()) if body_rule else ""
    k2_only = " and ".join(_gg_label(k) for k in GD.K2_SETUPS)
    fade_entry = ("Fade: %s; " % hf_trig) if GC.HF_TRIGGER == "base_high" else ""
    rs_depth = ("" if "reversal_squeeze" in GC.K3_DEPTH_SETUPS
                else " (no depth limit: the stop is the base low, so read the card's risk %)")
    if GC.GAJJALA_PUSH_MODE == "live":
        push = ("📲 %s (ON for the owner — mute at /notifications): A+ only — every rule met and the entry bar "
                "closed; %s–%s and %s–%s ET; never the first %d minutes; silent on closed days; once per name, "
                "setup and session; every A+ is its own push."
                % (GC.PUSH_KIND, push_open, rth_close, rth_close, ah_close, GC.NO_TRADE_AFTER_OPEN_MIN))
    else:
        push = ("📲 %s is in SHADOW: every A+ — every rule met and the entry bar closed — is recorded on /alerts "
                "as “shadow — not sent”; no A+ reaches a phone until the %d-session study reads and you flip it "
                "to live. When live: %s–%s and %s–%s ET, never the first %d minutes, silent on closed days, once "
                "per name, setup and session, every A+ its own push."
                % (GC.PUSH_KIND, GC.STUDY_SESSIONS, push_open, rth_close, rth_close, ah_close,
                   GC.NO_TRADE_AFTER_OPEN_MIN))
    return {
        "title": "%s — Goverdhan Gajjala's five setups on his scanner" % GC.TAB_LABEL,
        "emoji": {k: e for k, e, _lb in GC.SUBS}[GC.DEFAULT_SUB],
        "picks": [
            "Scanner (his numbers): price $%s–$%s, %s+ shares traded today, up %s%%+ on the prior regular close — "
            "over %s only (yours: ETFs, warrants, units, rights and OTC out; a new listing with no type yet is "
            "listed “%s”); one Massive snapshot every %d minutes %s–%s ET. Stays listed %d sessions after it last "
            "qualified — a Cheetah default (yours, not his). The strip counts runners ≥%s%% and ≥%s%%; quiet when "
            "the best is under %s%% (his read)."
            % (_gg_v("SCAN_MIN_PRICE", "%.2f"), _gg_v("SCAN_MAX_PRICE"), _gg_n("SCAN_MIN_VOLUME"),
               _gg_v("SCAN_MIN_CHANGE_PCT"), types, GC.SCAN_UNKNOWN_TYPE_LABEL, cadence, GC.PASS_OPEN_ET,
               ah_close, GC.STAY_LISTED_SESSIONS, _gg_v("SA_BIG_RUNNER_PCT"), _gg_v("SA_RUNNER_PCT"),
               _gg_v("SA_QUIET_BEST_PCT")) + _gg_trader_clause(),
            "Big green bar (his demand bar): close ≥ open +%s%% and range ≥ %s× the prior %s bars' average. Run "
            "up = big green bars in a row. %s only: inside the run up each bar trades at least the volume of the "
            "bar before, no step over %s×%s. Pullback: gives back no more than %s the last big green bar's range "
            "(%s only) and the volume dries up: no bar above %s the average bar of the run up."
            % (_gg_v("K1_BODY_GAIN_PCT"), _gg_v("K1_RANGE_MULT"), _gg_v("K1_RANGE_LOOKBACK", "%d"), k2_only,
               _gg_v("K2_MAX_VOL_STEP"), GD.k2_first_words(), _gg_part("K3_DEPTH_FRAC"), depth,
               _gg_part("K3_VOL_FRAC")),
            "%s: a run up of ≥%s big green bars, then a %s–%s bar quiet pullback (%s); entry over the pullback "
            "bar's high, stop its low."
            % (_gg_label("bull_flag"), _gg_v("BF_LEG_MIN_BARS", "%d"), _gg_v("K4_BF_PULL_MIN", "%d"),
               _gg_v("K4_BF_PULL_MAX", "%d"), long_flag),
            "%s: ≥%s big green bar(s), uptrend (%d EMA over the %d, both higher than %s bars back), a pullback "
            "of at most %s bars where %sone bar touches it (the kiss: low within %s%%) and closes above it, with "
            "the same dried-up pullback volume%s; entry when the very next bar %s the kiss bar's high."
            % (_gg_label("kiss_fly"), _gg_v("KF_LEG_MIN_BARS", "%d"), e9, e21, _gg_v("K5_SLOPE_BARS", "%d"),
               _gg_v("K4_KF_PULL_MAX", "%d"), kf_honor, _gg_v("K5_KISS_TOL_PCT"), kf_near, kf_break),
            "%s (%s bars first, %s fallback): a run up of ≥%s big green bars, a sideways %s–%s bar base no wider "
            "than %s%% of the price, %d and %d EMA merged (within %s%%), selling drying up (the second half of the "
            "base trades under %s the first half's volume); entry over %s, stop the prior bar's low."
            % (_gg_label("horizontal_fade"), tf15, tf5, _gg_v("HF_LEG_MIN_BARS", "%d"), _gg_v("K4_HF_BASE_MIN", "%d"),
               _gg_v("K4_HF_BASE_MAX", "%d"), _gg_v("K6_TIGHT_PCT"), e9, e21, _gg_v("K6_MERGE_PCT"),
               _gg_part("K6_SELL_DECAY"), hf_trig),
            "%s: ≥%s big green bar(s), then ≥%s contractions (pullbacks), each at most %s the one before, every "
            "contraction low no more than %s%% under the %d EMA, higher lows, pivots confirmed by %s closed bars "
            "each side%s%s; entry over the last contraction's high, stop its low."
            % (_gg_label("intraday_vcp"), _gg_v("VCP_LEG_MIN_BARS", "%d"), _gg_v("K4_VCP_MIN_CYCLES", "%d"),
               _gg_part("K7_CONTRACTION"), _gg_v("K7_EMA21_TOL_PCT"), e21, _gg_v("VCP_PIVOT_WINDOW", "%d"),
               vcp_list, vcp_b),
            "%s (float ≤ %s): tennis ball action (a drop ≥%s%% off a bar's high that closes back within %s%% of "
            "that high on the drop bar or one of the next %s bars), AND an earlier try at today's high that got "
            "sold (within %s%%, then %s%% under that try's high; %s), then a quiet base of ≥%s bar(s) after the run "
            "back up%s, its volume dried up: no base bar above %s the average bar of the run back up; entry over "
            "the top, stop the base low. 🎾 squeeze-history chip: last %s sessions, ≥%s%% range or a halt — a "
            "chip, not a rule."
            % (_gg_label("reversal_squeeze"), _gg_n("K8_MAX_FLOAT"), _gg_v("K8_DROP_PCT"),
               _gg_v("K8_RECOVER_PCT"), _gg_v("K8_RECOVER_BARS", "%d"), _gg_v("K8_FAIL_NEAR_PCT"),
               _gg_v("K8_FAIL_DROP_PCT"), fail_rule, _gg_v("RS_BASE_MIN_BARS", "%d"), rs_depth,
               _gg_part("K3_VOL_FRAC"), _gg_v("K8_HISTORY_SESSIONS", "%d"), _gg_v("K8_HISTORY_RANGE_PCT")),
            "☀️ premarket: %s+ shares before %s + yesterday's after-hours movers up %s%%+ at the last after-hours "
            "pass. 🌙 after-hours: regular close in the top %g%% of the day's range, %s+ after-hours shares, up "
            "%s%%+ on the close."
            % (_gg_n("K9_PM_MIN_VOLUME"), _gg_hhmm(DTD.ET_RTH_OPEN), _gg_v("K9_AH_CARRY_PCT"),
               GC.K10_CLOSE_TOP_FRAC * _GG_PCT, _gg_n("K10_AH_MIN_VOLUME"), _gg_v("K10_AH_MIN_GAIN_PCT")),
        ],
        "stops": [
            "Entry = the break of the prior bar's high (%sVCP: the last contraction's high; squeeze: the top of the "
            "run back up); stop = that bar's low (VCP: the last contraction's low; squeeze: the base low). A reference bar "
            "with no range puts the stop at the trigger — no risk — and that read is invalid: never A+, never pushed "
            "(the 🏁 Track record's own “no risk” word). Never the first %d minutes after the open (his) — rows carry "
            "⏳. Exits are his discretion — 📓 Playbook — never computed." % (fade_entry, GC.NO_TRADE_AFTER_OPEN_MIN)
            + break_line,
            # K11 2026-10-21 (BUILD_SPEC22 B3): GG VR 0.4 "1M is a floor … it must SUSTAIN" — Ajay 2026-10-21 "keep what
            # ever Gajjala says for these". The floor is GC.K11_MIN_SESSION_VOLUME (= SCAN_MIN_VOLUME, one number); the
            # why / unknown / not-A+ words are the detectors' own served constants, never retyped. No "K11" token here:
            # the panel's number test allows constant values only (the card's criteria row carries the K11 label).
            "Today's volume on the A+: when the entry bar closes, the name's volume for the session so far must be "
            "≥ %s shares (his scanner floor; %s). Under it — or no figure for the name (“%s”) — the break reads "
            "“%s”: never pushed, no 🏁 row, no 🚩 lane entry. Forming 🧠 potentials are not judged on it."
            % (_gg_n("K11_MIN_SESSION_VOLUME"), GD.K11_WHY, GD.K11_UNKNOWN, GD.NOT_APLUS_REASON),
            "🧱 %s chip when a level sits within %s%% above the price — his profit-taking / climax levels, not an "
            "entry; the %s%% band is a Cheetah default (yours, not his)."
            % (levels, _gg_v("PSY_NEAR_PCT"), _gg_v("PSY_NEAR_PCT")),
            "Chips, never rules: more than %d red closes in a row (his “red flag”), stopped earlier today on the "
            "same setup (he mostly passes), ⏸ halts today, float and 🔄 float rotation."
            % GC.RED_CLOSES_WAIT,
            # 🚫 2026-10-17 (DECISIONS12 D6, BUILD_SPEC12 §3.8): his own broker list — a TAG, never a filter
            "🚫 Not eligible at %s — your own list of names %s would not let you buy online; a tag only — nothing "
            "is hidden, the pushes still ring and carry the tag.%s %s By your word, %s (still listed, "
            "still tagged)."
            % (GC.BROKER_NAME, GC.BROKER_NAME, _gg_watch_broker_clause(),      # 🚫 2026-11-19 the 👀 Watch exception
               ("Seeded with %s." % ", ".join(GC.BROKER_FLAG_SEED)) if GC.BROKER_FLAG_SEED else "Nothing is seeded.",
               _gg_bottom_word()),
            # 🔴 2026-10-21 (BUILD_SPEC20 D6, Ajay: "If something is Potential add min on min for pricing …")
            # 2026-10-21 critic fix: a read on 15-minute bars (horizontal fade reads 15m first) moves at the 15-minute close
            "🔴 Live on the card: price and the live-bar relation refresh every %d s; the read moves at the %d-minute "
            "bar close (the %d-minute close for a read on %d-minute bars) — display only, freshness, not an edge."
            % (LC.CARD_LIVE_SEC, live_tf, live_tf15, live_tf15),
        ],
        "alerts": [push] + _gg_potential_lines(),
        "note": ("Goverdhan Gajjala's five setups as he described them (IBD webinar, Feb 2024; TraderLion "
                 "podcast, Jan 2024). Numbers he never gave are Ajay's (K1–K10, 2026-10-13)."
                 + (" 🚫: XLAB and XELB (XELB under a dollar) went through at %s on 2026-10-16, so a price floor is "
                    "not the rule." % GC.BROKER_NAME)
                 + _gg_promo_clause()                      # 🎪 2026-10-29 — Promo names (BUILD_SPEC32 D4)
                 + _gg_break_clause()                      # ⚡ 2026-11-11 — the break of an armed 🧠 plan (entry spec §3.1)
                 + _gg_fade_cross_clause()                 # 🔀 2026-11-15 — the ➖ Fade 9 / 21 EMA cross (marks + push)
                 + _gg_vol_dried_clause()                  # 💧 2026-11-24 — the "Armed, volume dried" push + its record
                 + _gg_like_clause()                       # 🧘 2026-11-27 — the GG-like calm check (display only)
                 + _gg_run_bases_clause()                  # 📶 2026-11-15 — GG's base count (information only)
                 + _gg_ema_blink_clause()                  # 🔀 2026-11-15 — the 9 / 21 EMA blinker (information only)
                 + _gg_watch_cross_clause()                # 👀 2026-11-15 — the watch's 9 / 21 EMA cross push
                 + _gg_watch_auto_clause()                 # 🤖 2026-11-17 — the watch's auto section (🧠 potentials)
                 + _gg_watch_rules_clause()                # ✅ 2026-11-24 — the watch's all-rules list (kept across sessions)
                 + _gg_si_ssr_clause()                     # ⛔🩳🔒 2026-11-24 — SI / SSR / Reg SHO names + their Watch section
                 + _gg_watch_runners_clause()              # 📅 2026-11-22 — previous-day runners + the Watch sections
                 + _gg_watch_runseat_clause()              # 📅 2026-11-26 — runners kept two weeks on the Watch
                 + _gg_watch_eod_clause()                  # 🌆 2026-11-30 — end-of-session names seated as 🤖 rows
                 + _gg_watch_eodpot_clause()               # 🌙 2026-12-02 — the EOD potentials mark (display only)
                 + _gg_watch_overlays_clause()             # 📈📐 2026-11-23 — the Watch's VWAP + daily zones (display only)
                 + _gg_divergence_clause()                 # 🧨 2026-11-18 — the 🧨 Divergence sub (record only)
                 + _gg_diverging_clause()                  # 🌱 2026-11-18 — the 🌱 Diverging sub (forming read only)
                 + _gg_high_si_clause()                    # 🩳 2026-11-23 — the 🩳 High SI sub (display; push LIVE 2026-11-23)
                 + _gg_high_si_ssr_new_clause()            # ⛔ 2026-11-24 — the new-SSR list on the 🩳 sub (display only)
                 + _gg_journal_clause()                    # 🧾 2026-11-23 — your journal checks (GG) (words only)
                 + _gg_one_minute_clause()                 # 🚩 2026-10-27 — the one-minute page (BUILD_SPEC27 §3.7)
                 + _gg_audited_clause()                    # 🧪 2026-11-01 — the audited tab (BUILD_SPEC gg-audited §3.7)
                 + " UNMEASURED — no study here says these setups win. Not advice."),
    }


# 🥇 2026-11-01 (BUILD SPEC luk-tab §3.12 / WP-D refix). The panel draws picks / stops / alerts, so the ONE list
# luk.playbook.rules_lines() is split by the words it already serves, never by position: the line carrying
# luk.playbook.ALERT_LINE_MARK (its mode clause — 2026-11-01 go-live, Ajay: "Lets make it live. also alerts too.": the
# mark is read from the playbook by name in BOTH modes, never retyped here) → alerts; the stop line (S2–S4) and the 🏁
# exit / R-flag line → "Stops & targets"; every other line (his screens, the pass, the three setups, the A+ / listed
# rules, the index word) → picks.
_LUK_STOP_HEADS = ("Stop:", "\U0001F3C1")                     # 🏁


def _luk_section() -> dict:
    """🥇 Luk's — every line is luk.playbook.rules_lines() (every number formatted there from
    `chart_maps.luk.constants`, never typed here); the title and emoji are LUK_TAB_LABEL's two halves; the note is
    the Playbook's served title. Imported LAZILY, like the 🚩 section; a raising import or a raising rules_lines()
    drops only this section (the caller's fence) and the panel still serves."""
    from chart_maps.luk import constants as LC
    from chart_maps.luk import playbook as LPB

    emoji, _, name = LC.LUK_TAB_LABEL.partition(" ")
    mark = LPB.ALERT_LINE_MARK
    picks, stops, alerts = [], [], []
    for line in LPB.rules_lines():
        if mark in line:
            alerts.append(line)
        elif line.startswith(_LUK_STOP_HEADS):
            stops.append(line)
        else:
            picks.append(line)
    return {"title": name, "emoji": emoji, "picks": picks, "stops": stops, "alerts": alerts, "note": LPB.TITLE}


# 🎓 where words.rule_text() turns from his entry to his exit (the split point only — every word stays words.py's).
_SF_EXIT_HEAD = "His exit: "
_SF_NOTE = "Display and shadow only — nothing rings. UNMEASURED."


def _stockfessor_section() -> dict:
    """🎓 Stock Fessor (2026-12-13, spec stockfessor rev 5 §4 shared) — the rule line IS words.rule_text() (every number
    formatted there from `chart_maps.stockfessor.rules`, never typed here); the shadow / UNMEASURED / list-limits line IS
    words.honesty_text(); the tag line names rules.SF_TAG_TEXT and says it is a label. Title and emoji are SF_TAB_LABEL's two
    halves. Imported LAZILY, like the 🥇 section; a raising import drops only this section (the caller's fence)."""
    from chart_maps.stockfessor import rules as SFR
    from chart_maps.stockfessor import words as SFW

    emoji, _, name = SFR.SF_TAB_LABEL.partition(" ")
    rule = SFW.rule_text()
    entry, cut, exit_ = rule.partition(_SF_EXIT_HEAD)              # his entry → picks, his exit + stop → stops (one text)
    picks, stops = ([entry.strip()], [(cut + exit_).strip()]) if cut else ([rule], [rule])
    tag = (f"The {SFR.SF_TAG_TEXT} tag on an A+ card or row (yours only) is a label: it says that name qualified on "
           f"{emoji}'s own list that day. It changes no Gajjala list, sort, alert, seat or lane.")
    return {"title": name, "emoji": emoji, "picks": picks, "stops": stops,
            "alerts": [SFW.honesty_text(), tag], "note": _SF_NOTE}


# 📅 Long Term has no stop, no target and no size; the house line the 📉 / 🔻 sections carry, in its own words.
_LT_NO_STOP_LINE = "No stop, no target, no size: a saved list and its weekly reads."


def _long_term_section() -> dict:
    """📅 Long Term (2026-11-12) — every rule line is long_term_list.words.rules_lines() (each number formatted there
    from `long_term_list.constants`, never typed here): the screened lists' criteria → picks; notices, schedule, phone
    push and forward record → alerts. The 🧭 line is never asked for (include_pankaj stays False) — this panel is
    served to every user. Imported LAZILY; a raising import drops only this section."""
    from long_term_list import constants as LTC
    from long_term_list import words as LTW
    picks, alerts = [], []
    for r in LTW.rules_lines():
        line = f"{r['label']}: {r['text']}"
        (picks if r["key"] in LTC.SCREENED_KEYS else alerts).append(line)
    return {"title": LTC.TITLE.partition(" ")[2], "emoji": LTC.MARK, "picks": picks,
            "stops": [_LT_NO_STOP_LINE], "alerts": alerts, "note": LTW.NOTE}


def _fallen_section() -> dict:
    """📉 Down 40%+ — every number read from `chart_maps.fallen_tab` (FAL) or
    `chart_maps.fallen_catalysts` (FC), never typed here. Imported LAZILY, like
    the ⚡ section: the panel must not load the tab to list the others."""
    from chart_maps import fallen_catalysts as FC
    from chart_maps import fallen_tab as FAL

    short = ("counted, not listed" if not FAL.LIST_SHORT_HISTORY else "listed")
    held = ("ETFs, " if not FAL.INCLUDE_ETFS else "") + "delisted names, stale cached bars"
    kinds = " > ".join(FC.KIND_LABELS[k] for k in FC.PRIORITY)
    return {
        "title": f"{FAL.TAB_LABEL} — far under the 52-week high, with Bonde's pick legs",
        "emoji": FAL.MARK,
        "picks": [
            "Listed: every universe name whose last closed close is %g%% or more under its "
            "52-week high — the highest intraday high of the last %d closed sessions. Names "
            "with fewer than %d sessions of history are %s."
            % (FAL.THRESHOLD_PCT, FAL.YEAR_BARS, FAL.YEAR_BARS, short),
            "Not listed, counted: %s, and names with a one-session close move of %g× or more "
            "in the last %d sessions (the price layer's own split / decimal-shift guard) — "
            "those are named under the grid; a real collapse can trip it too."
            % (held, FAL.GLITCH_RATIO, FAL.YEAR_BARS),
            "Bonde: the \U0001F4C8 Bonde tab's own pick line, unchanged — nothing here retypes "
            "one of his numbers; his sources are one click away on each card.",
            FAL.order_line(FAL.DEFAULT_SORT),
            "Depth view: %s%% — a view over the listed names, never below the %g%% line."
            % (" / ".join(str(d) for d in FAL.DEPTH_STEPS), FAL.THRESHOLD_PCT),
            "%s What hit it: the %d biggest down days since the high, and what this app has "
            "on file from %d session before to %d after each — most specific first (%s). "
            "Possible, never proof of cause." % (FC.HIT_MARK, FC.TOP_DROPS, FC.WINDOW_BEFORE,
                                                 FC.WINDOW_AFTER, kinds),
            "UNMEASURED — no study says a name this far under its 52-week high, with any "
            "count of Bonde's legs, does anything next. Display only.",
        ],
        "stops": ["No stop, no target, no size: a list and its reads. The demand band on each "
                  "card is the demand engine's own."],
        "alerts": ["Pushes nothing — no alert kind reads this tab."],
        "note": _DISCLAIMER,
    }


def _dm_surge_notes_section() -> dict:
    """📝 Surge and breakout notes on the 🏎️ Dual Momentum charts (2026-12-20)
    — the picks ARE `chart_maps.dm_surges.rules_lines()`, the same lines the
    fold under the grid prints, every number from that module's constants.
    Imported LAZILY, like the 📉 section. No numeric literal in this source."""
    from chart_maps import dm_surges as DS
    from chart_maps import dual_momentum_tab as DMT
    return {
        "title": f"{DS.BOARD_HEADLINE_WORDS} — {DMT.MARK} Dual Momentum charts",
        "emoji": DS.MARK,
        "picks": DS.rules_lines(),
        "stops": ["No stop, no target, no size: notes on a chart."],
        "alerts": ["Pushes nothing — no alert kind reads these notes."],
        "note": _DISCLAIMER,
    }


def _doji_sweep_section() -> dict:
    """🕯️ Doji Sweep (2026-10-16) — every number read from
    `chart_maps.doji_sweep_tab` (DJ) or the modules it reuses (📉 fallen_tab,
    patterns.candles_daily, patterns.history, supply_demand.key_levels), never
    typed here: the source holds no numeric literal but the `100` that turns a
    fraction into a percent (test-walked). Imported LAZILY, like the 📉 section.

    Ajay 2026-10-16: "create me a new tab for Doji candle after a sweep. For any
    stocks after a down trend. May be from all chart maps especially on the 60%
    70% down stocks" — then "Within 5% either side counts as a test".
    MEASURED 2026-10-16 — the served line comes from doji_sweep_measured.MEASURED (the one
    pre-registered outcome run; re-running needs a new pre-registration)."""
    from chart_maps import doji_sweep_tab as DJ
    from chart_maps import fallen_tab as FAL
    from patterns import candles_daily as CD
    from patterns import history as PH
    from supply_demand import key_levels as KL

    b5, b10 = DJ.BODY_STEPS
    n_ref, age = DJ.SWEEP_REF_SESSIONS, DJ.SWEEP_REF_MIN_AGE
    t = f"{DJ.SWEEP_TEST_PCT:g}"
    d = f"{DJ.DOWN_PCT:g}"
    w = f"{DJ.SMALL_WICK_PCT * 100:g}"
    roll = KL.ROLL_AT.strftime("%H:%M")
    labels = " · ".join(DJ.FILTER_LABELS[k] for k in DJ.FILTER_KEYS)
    served = DJ.served_sorts()
    study = DJ.study_block()
    note = _DISCLAIMER if DJ.is_measured() else (
        "UNMEASURED — no study here says what a doji testing the prior low in a downtrend "
        "does next; the list describes the last closed candle. Nothing here gates a scan, "
        "sizes a position or enters a lane. " + _DISCLAIMER)
    return {
        "title": (f"{DJ.TAB_LABEL} — a doji whose low tested the prior {n_ref}-session low, "
                  "in a downtrend"),
        "emoji": DJ.MARK,
        "picks": [
            f"Scanned: every stock in the Chart Maps full universe, on its last closed daily "
            f"candle — a session's candle joins after {roll} ET, the closed-bar rule of the "
            f"{DJ.W52_MARK} / {DJ.ATH_MARK} / 🔑 boards. ETFs, delisted names, stale cached bars "
            f"and names with fewer than {DJ.YEAR_BARS} sessions are counted, never listed.",
            f"Doji: the body (|close − open|) under {b5}% of the day's range — the app's own "
            f"doji (scalping/candles.py, the TradeStation convention; Nison 1991, via secondary "
            f"sources: open and close the same or nearly so); the switch shows bodies under "
            f"{b10}% (PivotBoss, Liberated Stock Trader). Shape: dragonfly = upper wick at most "
            f"{w}% of the range, gravestone = lower wick at most {w}%, long-legged = a range at "
            f"least the mean of the prior {DJ.LONG_LEG_BARS} sessions' (Bulkowski: “shadows "
            f"longer than those of recent candles”), else plain.",
            f"The test (your rule, 2026-10-16: “Within {t}% either side counts as a test”): the "
            f"candle's low within {t}% above or below the lowest low of the {n_ref} sessions "
            f"before it, that low at least {age} sessions old — Connors & Raschke's Turtle Soup "
            f"(Street Smarts, 1995): the prior {n_ref}-day low, made at least {age} sessions "
            f"earlier. Undercut and reclaimed = the low went under it and the close came back "
            f"above it — a chip, never a gate.",
            f"Downtrend, any of three (every card names which): {d}% or more under the 52-week "
            f"high (the {FAL.TAB_LABEL} tab's own read), {d}% or more under the all-time high "
            f"(the {DJ.ATH_MARK} ATH tab's own read — “high since” when the history does not "
            f"reach the listing), or the close below both the {DJ.SMA_FAST}- and "
            f"{DJ.SMA_SLOW}-day simple averages. Chips narrow: {labels} — every ticked chip "
            f"must pass.",
            f"Beside it: the candle's volume against the prior {DJ.VOL_AVG_BARS} sessions' "
            f"average — quiet at or under {DJ.VOL_QUIET_X:g}×, heavy at {DJ.VOL_HEAVY_X:g}× or "
            f"more (the app's own participation line, borrowed from its 5-minute candle module) "
            f"— Wyckoff (Bruce Fraser, StockCharts 2015): a shallow undercut on modest volume vs "
            f"a deeper one on expanded volume; and the range against the {DJ.ATR_BARS}-day ATR. "
            f"Display only.",
            "Orders: " + " · ".join(x["label"] for x in served) + ". "
            + " ".join(DJ.order_line(x["key"]) for x in served),
            f"Sources, their claims: {CD.BULKOWSKI_CANDLE['doji']}; the dragonfly doji "
            f"{DJ.DRAGONFLY_CLAIM}. {CD.CAVEAT}",
            study["text"],
        ],
        "stops": ["No stop, no target, no size: a list and its reads. The study's stop-out line "
                  "counts a close under the doji's low."],
        "alerts": [f"Pushes nothing — no alert kind reads this tab, and its names never join the "
                   f"🗺️ Chart Maps tape-burst watch. Every candle it lists is recorded in the "
                   f"pattern ledger (kind {PH.DOJI_SWEEP_KIND}, a reversal-up read graded on the "
                   f"next {PH.CANDLE_HORIZON} sessions) — GET /patterns/accuracy, not the 📐 Chart "
                   f"Patterns page."],
        "note": note,
    }


def _drop10_section() -> dict:
    """🔻 Down 10%+ today — every number read from `chart_maps.drop10_tab` (D10)
    or `chart_maps.fallen_catalysts` (FC), never typed here. Imported LAZILY."""
    from chart_maps import drop10_tab as D10
    from chart_maps import fallen_catalysts as FC

    held = ("ETFs, " if not D10.INCLUDE_ETFS else "") + "delisted names"
    kinds = " > ".join(FC.KIND_LABELS[k] for k in FC.PRIORITY)
    return {
        "title": f"{D10.TAB_LABEL} — the session low {D10.THRESHOLD_PCT:g}% or more under "
                 "the prior close",
        "emoji": D10.MARK,
        "picks": [
            "Listed: every universe stock whose session LOW is %g%% or more under the prior "
            "session's close — still down (the print %g%%+ under it) or reclaimed (the print "
            "back above that line). The prior close is the cached daily bar before the "
            "session." % (D10.THRESHOLD_PCT, D10.THRESHOLD_PCT),
            "Which session: in regular hours, today's live snapshot (refreshed about every "
            "%d seconds); after 16:00 ET, today's regular session; before the open, overnight, "
            "weekends and holidays, the last closed session off the cached daily bars."
            % D10.LIVE_TTL_SEC,
            "Not listed, counted: %s, names whose cached bars end before the prior market day, "
            "and drops the data cannot be trusted on — a %g× or larger move (the price layer's "
            "own guard), a live prior close %g%%+ off the cached one, or a split Massive lists "
            "as executed that day. Those are named under the grid; check the chart."
            % (held, D10.GLITCH_RATIO, D10.PREV_CLOSE_TOL_PCT),
            D10.order_line(D10.DEFAULT_SORT),
            "Volume vs normal: the session's shares against the 50 closed sessions before it, "
            "projected to a full session in regular hours (the ⚡ momentum-burst leg).",
            "%s What hit it: what this app has on file from %d session before through the "
            "session — most specific first (%s) — and what the sector ETF, the theme's median "
            "member and RSP did. Possible, never proof of cause." % (FC.HIT_MARK,
                                                                     FC.WINDOW_BEFORE, kinds),
            "UNMEASURED — no study says what a stock that fell this far intraday does next, "
            "reclaimed or not. Display only.",
        ],
        "stops": ["No stop, no target, no size: a list and its reads. The demand band on each "
                  "card is the demand engine's own."],
        "alerts": ["Pushes nothing — no alert kind reads this tab."],
        "note": _DISCLAIMER,
    }


# The sections whose rules the 🧱 pad changes; each carries the two pad lines.
PAD_LINE_SECTIONS = ("in_demand", "deep_demand", "alerts", "autopilot",
                     "quick_bounce", "key_levels")


def _g(x) -> str:
    return "%g" % float(x)


def _stacked_pct(pad_pct, buf_pct) -> float:
    """% under the DRAWN edge of a stop `buf_pct` under a floor padded `pad_pct`."""
    return round((1.0 - (1.0 - float(pad_pct) / 100.0) * (1.0 - float(buf_pct) / 100.0)) * 100.0, 4)


def _pad_rule_line() -> str:
    from . import level_pad as LP
    p = _g(LP.pad_pct())
    return ("🧱 Pad: every SUPPORT read (in the zone, near demand, arrival, crossed, broken, "
            "the stop) uses the floor %s%% under a demand band's drawn edge, and a key-level "
            "LOW the price is above breaks only %s%% beyond a %s%% pad under it; RESISTANCE "
            "reads (a band above the print as a ceiling, room, target) use the drawn edges — "
            "except that the band a read is ABOUT is never its own ceiling. The measured "
            "floor-held phone gate reads the %s floor."
            % (p, _g(SL_PIERCE()), p, "padded" if _pad_floor_held() else "drawn"))


def SL_PIERCE() -> float:
    from . import sd_liquidity as SL
    return SL.SWEEP_MIN_PIERCE_PCT


def _pad_floor_held() -> bool:
    from . import level_pad as LP
    return bool(LP.PAD_FLOOR_HELD)


def _pad_lines() -> list:
    """The two lines every section the pad touches carries: the rule and the verdict."""
    from . import zone_pad_measured as ZPM
    return [_pad_rule_line(), "🧱 " + ZPM.verdict_line()]


def _zone_pad_section() -> dict:
    """🧱 The 1% pad — every number read from level_pad (LP), sd_liquidity (SL),
    alert_gates (AG), demand_reentry (DR), zone_bounce_alerts (ZB) and
    quick_bounce (QB); nothing typed here. Imported LAZILY like ⚡ and 🔑."""
    from . import level_pad as LP
    from . import sd_liquidity as SL
    from . import zone_pad_measured as ZPM
    p = LP.pad_pct()
    pierce = SL.SWEEP_MIN_PIERCE_PCT
    ex = 133.0                                      # his own example level, verbatim from the ask
    ex_fl = LP.padded(ex)
    phone_stop = round(ex_fl * (1.0 - AG.STOP_BUFFER_PCT / 100.0), 2) if ex_fl else None
    board_stop = round(ex_fl * (1.0 - DR.STOP_BUFFER_PCT / 100.0), 2) if ex_fl else None
    kl_break = round(_stacked_pct(p, pierce), 2)
    return {
        "title": "🧱 %s%% pad under demand floors and support key levels" % _g(p),
        "emoji": "🧱",
        "picks": [
            "Your ask (2026-09-30): “Also increase our Demand zone and key levels sizes by "
            "1%. becuz Generally we are missing this, I been noticing if the demand zone or key "
            "level is 133, it holding at 132. My theory is MMs know stoplosses are beyond 133.”",
            _pad_rule_line(),
            "The number is the house stop shelf (sd_liquidity STOP_SHELF_PCT = %s%%, “where "
            "the stops actually sit”): a %s floor counts down to %s. The drawn band edges and "
            "key-level prices never move; the pad draws as a lighter strip under the edge."
            % (_g(LP.describe()["shelf_pct"]), _g(ex), _g(ex_fl)),
            "Where it counts: Back in Demand and Deep Demand membership, the broken-band and "
            "crossed reads, Quick Reversal, the 🔑 Key Levels tab and its broken lows, the "
            "⚡ Signals READY gates, the card entry ladder, the paper Auto-Pilot lanes, "
            "your holdings stop, and the charts.",
            "Phone gate: proximity was band floor ≤ print ≤ top +%s; now the floor side "
            "reaches %s%% lower (%s× the floor) and the +%s above the top is unchanged. Room "
            "stays ≥ %s to the drawn bottom of the first proven lid; the band the push is "
            "about is never its own ceiling. With the floor-held gate on the drawn floor the "
            "set of pushes is unchanged — only the plan's stop, risk and R move."
            % (_pct(AG.ALERT_MAX_ABOVE_DEMAND_PCT), _g(p), _g(round(1.0 - p / 100.0, 6)),
               _pct(AG.ALERT_MAX_ABOVE_DEMAND_PCT), _pct(AG.ALERT_MIN_ROOM_PCT)),
        ],
        "stops": [
            "Phone plan, paper lanes, Quick Reversal row and holdings stop: %s%% under the pad "
            "= %s%% under the drawn edge (was %s%%); a %s floor stops at %s."
            % (_g(AG.STOP_BUFFER_PCT), _g(_stacked_pct(p, AG.STOP_BUFFER_PCT)),
               _g(AG.STOP_BUFFER_PCT), _g(ex), _g(phone_stop)),
            "Board plan (Back in Demand, Deep Demand, tiles): %s%% under the pad = %s%% under "
            "the drawn edge (was %s%%); a %s floor stops at %s."
            % (_g(DR.STOP_BUFFER_PCT), _g(_stacked_pct(p, DR.STOP_BUFFER_PCT)),
               _g(DR.STOP_BUFFER_PCT), _g(ex), _g(board_stop)),
            "About %s%% more risk per share, so fewer R to the same target and a smaller paper "
            "size; stops wider than the %s cap skip more tall bands." % (_g(p), _pct(RR.ABS_MAX_STOP_PCT)),
        ],
        "alerts": [
            "Sell signals that now fire LATER: 🔑 a close through a support LOW needs %s%% under "
            "the level (was %s%%); the 🔴 holdings STOP / NEAR_STOP sit %s%% lower; the paper "
            "stock, catalyst, Quick Reversal and options stops sit %s%% lower; the 52-week latch "
            "re-arms sooner. Highs and up-breaks are unchanged."
            % (_g(kl_break), _g(pierce), _g(p), _g(p)),
            "Display reads that arrive later: 🔪 closed under the floor, the 🔑 broke chip, the "
            "🔑 tab's broken count, Deep Demand crossed levels. The 🎯/🔪 sweep badge keeps the "
            "drawn floor and says “inside the %s%% pad” when the pierce stayed in it."
            % _g(p),
            "🧱 " + ZPM.verdict_line(),
            "HIS CALL 1 — PAD_FLOOR_HELD = %s: the measured floor-held phone gate reads the %s "
            "floor. Flip it and a name holding in the pad can ring the phone."
            % (LP.PAD_FLOOR_HELD, "padded" if LP.PAD_FLOOR_HELD else "drawn"),
            "HIS CALL 2 — PAD_BAND_KINDS = %s: only demand-origin bands are padded (not "
            "broken-supply shelves acting as support)." % (", ".join(LP.PAD_BAND_KINDS),),
            "HIS CALL 3 — PAD_KEY_KINDS = %s: only key-level lows on the support side are "
            "padded (not highs the price is above)." % (", ".join(LP.PAD_KEY_KINDS),),
            "HIS CALL 4 — stops stack under the pad (STOP_BUFFER_PCT %s%% phone / %s%% board). "
            "DECIDED 2026-10-01, your words: “Both sides”. So names whose R:R sits near the "
            "board floor leave Back in Demand." % (_g(AG.STOP_BUFFER_PCT), _g(DR.STOP_BUFFER_PCT)),
            "HIS CALL 5 — the sell timing above (%s%% for a 🔑 support low, %s%% lower holdings "
            "and paper stops). DECIDED 2026-10-01, your words: “Both sides”."
            % (_g(kl_break), _g(p)),
            "HIS CALL 6 — undercut tolerances are not stacked: the 🪃 reversal wick (WICK_PCT "
            "%s%%) and the Quick Reversal failed-zone line (BREAK_BUFFER_PCT %s%%) stay on the "
            "drawn floor." % (_g(ZB.WICK_PCT), _g(QB.BREAK_BUFFER_PCT)),
            "HIS CALL 7 — one knob: DEMAND_PAD_PCT = STOP_SHELF_PCT = %s%% for zones AND key "
            "levels (and the 🎯 stop-shelf read); 0 turns the pad off everywhere." % _g(p),
            "HIS CALL 8 — scope: fine geometry (Support tab's finer levels, the zones page, the "
            "Tape tab, Under Value tiles) and the SPY/QQQ strip are NOT padded.",
            "HIS CALL 9 — paper lanes may enter inside the pad (the paper stock lane has no "
            "floor-held gate). The demand lane changes both ways: it adds prints inside the "
            "pad and drops reclaims from just under the floor (a prior close in the pad is "
            "residence, not an arrival). Keep, or require the drawn floor for paper entries.",
            "HIS CALL 10 — if the pad study reads no_signal or inverted: keep the pad (your "
            "rule, labelled) or set DEMAND_PAD_PCT = 0.",
            "HIS CALL 11 — the trade autopsy keeps the drawn floor for band_failed / shakeout.",
            "HIS CALL 12 — the band a push is about is never its own ceiling, even when the "
            "print is only inside its pad (ON).",
        ],
        "note": _DISCLAIMER + (" UNMEASURED until the pad study reports."
                               if ZPM.status() == ZPM.STATUS_PENDING else ""),
    }


def _key_levels_section() -> dict:
    """🔑 Key levels — every number is read from `key_levels` (KL) or
    `key_level_alerts` (KLA), never typed here; whether the push is ON is read
    from `push.subs.owner_prefs()` at request time. That is the DEFAULT his
    devices get (the keep-set), not a device's stored toggle, so the line says
    "by default" and never claims the current state of his phone. Imported LAZILY, like the
    ⚡ section: the panel must not load the engines to list the others."""
    from datetime import datetime, timedelta
    from push import subs
    from . import key_level_alerts as KLA
    from . import key_levels as KL

    def g(x) -> str:
        return "%g%%" % float(x)

    hm = KL._hhmm

    def window(t) -> str:
        start = datetime.combine(datetime.min.date(), t)
        return "%s–%s" % (hm(start.time()),
                          hm((start + timedelta(minutes=KLA.CLOSE_PUSH_WINDOW_MIN)).time()))

    def labels(periods, kinds=("high", "low")) -> str:
        return ", ".join(KL.LABELS[(p, k)] for p in periods for k in kinds)

    frames = "; ".join("%s: %s" % (f, labels(ps)) for f, ps in KL.FRAME_PERIODS.items())
    push_names = ", ".join(KL.NAMES[KL.LABELS[(p, k)]] for p in KL.PUSH_PERIODS
                           for k in ("high", "low"))
    on = subs.owner_prefs().get(KLA.KIND) is True
    year = KL.NAMES[KL.LABELS[("year", "high")]].rsplit(" ", 1)[0]
    return {
        "title": "Key levels — prior-period highs and lows, frozen at their own close",
        "emoji": KL.MARK,
        "picks": [
            KL.rule_text(),
            "Which levels on which chart — %s. The %s charts show extended hours, so their "
            "regular-session levels are labelled RTH." % (frames, " and ".join(KL.EXT_FRAMES)),
            "Frozen, never recalculated during the day: each level is set by the close of its "
            "own period and becomes the drawn level at the %s ET roll; the %s pair is the "
            "last %d closed sessions (left out below %d); the pre-market pair is fixed at %s ET."
            % (hm(KL.ROLL_AT), year, KL.YEAR_BARS, KL.YEAR_BARS, hm(KL.PRE_FROZEN_AT)),
            "Cap: %d line above and %d below the price on the cards, %d each way on the Support "
            "tab; every level, drawn or not, is listed under ▸ more with its distance and state."
            % (KL.GRID_PER_SIDE, KL.GRID_PER_SIDE, KL.SUPPORT_PER_SIDE),
            "Merge for drawing only: levels on the same side within %s draw as one line at the "
            "longer period's printed price; the state is always read per level." % g(KL.AT_LEVEL_PCT),
            "Broken = a fresh print (under %d s old) %s or more through the level; a pierce that "
            "comes back %s inside is a reversal. From %s ET (%s on half days) the close decides: "
            "closed through, reversal, tested or intact."
            % (KL.STALE_PRINT_SEC, g(KL.PIERCE_PCT), g(KL.PIERCE_PCT),
               hm(KL.CLOSE_CONFIRM_AT), hm(KL.CLOSE_CONFIRM_AT_HALF)),
            "%s Key Levels tab: every name whose print sits above, or within the %s break "
            "buffer of, a %s not yet broken, ordered by the %% from the print down to the "
            "nearest one, closest first — a tie goes to the longer period, then the symbol. "
            "A low made in the last session is flagged, not dropped. A name through every low "
            "below it is counted above the grid, never listed. UNMEASURED — an order by "
            "distance, not a signal."
            % (KL.MARK, g(KL.PIERCE_PCT),
               " / ".join(KL.LABELS[(p, "low")] for p in KL.BOARD_PERIODS)),
        ],
        "stops": ["No stop, no target, no size: a drawing and a state."],
        "alerts": [
            "%s %s (%s): one push when a holding or Signals-watchlist name CLOSES %s or more "
            "through its %s — sent %s ET (%s on half days). Holdings ring individually (at most "
            "%d), the rest ride one digest of up to %d names. Day levels and intraday pierces "
            "never push."
            % (KL.MARK, KLA.KIND, "ON by default" if on else "ships OFF by default; the toggle is at /notifications",
               g(KL.PIERCE_PCT), push_names, window(KL.CLOSE_CONFIRM_AT),
               window(KL.CLOSE_CONFIRM_AT_HALF), KLA.MAX_SINGLES(), KLA.DIGEST_MAX()),
            "Latch: prior-week and prior-month levels push once per level and direction (the "
            "next period's level is a new one); the %s latch re-arms only after a close "
            "back inside the level it pushed by %s." % (year, g(KL.PIERCE_PCT)),
            "UNMEASURED — no study stands behind a break of these levels. Nothing here gates, "
            "sizes or buys.",
        ],
        "note": _DISCLAIMER,
    }


def _momentum_burst_section() -> dict:
    """⚡ Momentum burst — volume surging and the print within the limit above
    today's low. Every line is built by `momentum_burst` itself or from its
    constants; nothing is typed here. Imported LAZILY: this page must not load
    the read's engines just to list the other sections."""
    from . import momentum_burst as MB

    start_min = int(round(MB.BURST_PROJECTION_MIN_FRAC * MB.SESSION_MINUTES))
    lane_min = int(round(MB.LANE_VOL_CONFIRM_MIN_FRAC * MB.SESSION_MINUTES))
    rvol_line = (
        "RVOL: today's shares against the full %d-session average. In the "
        "session, once %d min have passed, today's volume is projected to a "
        "full session on the app's intraday volume curve (front-loaded, so a "
        "hot open is not taken at face value) — never a partial day against a "
        "full one. Before %d min only actual volume already at %s× counts; "
        "until %d min the projection runs high and the hover says the "
        "Auto-Pilot does not trust it yet. Day volume includes pre-market "
        "prints."
        % (MB.VOL_AVG_BARS, start_min, start_min, MB._g(MB.BURST_RVOL_MIN), lane_min))
    return {
        "title": ("Momentum burst — volume surging, the print within %s%% above "
                  "today's low" % MB._g(MB.BURST_MAX_OFF_LOW_PCT)),
        "emoji": "⚡",
        "picks": [
            MB.rule_text(),
            rvol_line,
            "Which low: today's session low on every board — the same low the "
            "🎯 reversal read measures from.",
            MB.board_note("premarket"),
            MB.board_note("rth", MB.LANE_VOL_CONFIRM_MIN_FRAC),
            MB.board_note("afterhours", 1.0),
            MB.board_note("closed", 1.0),
        ],
        "stops": ["No stop, no target, no size: a pin and a badge."],
        "alerts": [
            "UNMEASURED — no study stands behind this flag; the closest "
            "measured reads (relative volume at a demand arrival) did not "
            "separate.",
            "NOTHING HERE PUSHES, GATES OR BUYS.",
        ],
        "note": _DISCLAIMER,
    }


def _band_structure_section() -> dict:
    """🪜 Band structure — the ceiling above the print and the floor under it.

    Every line is built from the ENFORCING constant or from the module's own
    measured verdict: `alert_gates.LID_MIN_TOUCHES` for what counts as a wall,
    `demand_reentry.zone_geom()` for the geometry the bands come from,
    `enterable.KIND_BY_TAB` for which tabs have a band read at all, and
    `band_structure.measured_verdict()` for the banner. Nothing is typed here.
    The verdict call is guarded on its own so a half-written MEASURED can never
    take the whole section off the page."""
    from . import band_structure as BS
    from . import enterable as EN

    try:
        verdict = BS.measured_verdict() or {}
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: band structure verdict unavailable: %s", exc)
        verdict = {}

    status = str((getattr(BS, "MEASURED", None) or {}).get("status") or "")
    separates = status == BS.STATUS_SEPARATES
    geom = DR.zone_geom()
    na_tabs = sorted(t for t, k in EN.KIND_BY_TAB.items() if k == EN.KIND_NA)

    if separates:
        order_line = (
            "ORDER: the boards rank on the measured read — %s, scored against "
            "the quantile edges frozen at that run. The score never re-fits on "
            "live data, and a name without a band read sorts last rather than "
            "in the middle." % (", ".join(BS.SELECTED) or "nothing"))
    else:
        order_line = (
            "ORDER: there is no measured score yet, so the 🪜 label orders on "
            "the CEILING first, in three groups — nothing PROVEN overhead "
            "(UNTESTED, not thin) ahead of everything, then the names whose "
            "first band overhead can be measured, thinnest first, then the "
            "ones whose ceiling cannot be read at all — and uses the FLOOR as "
            "the tiebreak, a second band closest under the first, then the "
            "bigger first band. WHERE THE UNTESTED GROUP BELONGS IS STILL "
            "OPEN: it leads because that is what shipped, and nothing measures "
            "it either way. It is lexicographic, so the ceiling settles nearly "
            "every pair and the floor only breaks ties. That is a DESCRIPTIVE "
            "ordering of his two asks, NOT a claim that a thin ceiling or a "
            "layered floor makes a name go up.")

    alerts = []
    for key in ("headline", "body", "fallback_note", "limits"):
        val = verdict.get(key)
        if isinstance(val, (list, tuple)):
            val = " ".join(str(x) for x in val if x)
        if val:
            alerts.append(str(val))
    if not alerts:
        alerts.append("MEASURED: the study has not reported yet, so nothing "
                      "on this board is a measured claim.")
    alerts.append(
        "NOTHING HERE PUSHES, GATES OR BUYS. The read gates no phone alert and "
        "no paper lane; it orders a board and prints a stat. A name first "
        "under the 🪜 label has not been bought, has not been pushed and has "
        "not passed anything.")

    return {
        "title": "Band structure — the ceiling above and the floor below",
        "emoji": "🪜",
        "picks": [
            "Who gets a read: any name the zone store has warmed, on a tab "
            "whose rows are price-structure bands. The %d tabs whose rows are "
            "not bands say n/a instead of being ranked: %s."
            % (len(na_tabs), ", ".join(na_tabs) or "none"),
            "THE CEILING is whatever price meets first going UP — unbroken "
            "supply at or above the print plus any demand band price has "
            "already fallen through (broken support is resistance). A band "
            "with fewer than %d touches is NOT the ceiling, the same rule the "
            "room gate and the phone use. It is not hidden either: nothing "
            "PROVEN overhead is served as UNTESTED, never as clear, and the "
            "stat names the nearest untested band and says when the print is "
            "standing inside one."
            % AG.LID_MIN_TOUCHES,
            "THE FLOOR is the nearest demand band at or BELOW the print, plus "
            "the next demand band whose top sits under that band's floor — "
            "\"another one right below it\". The gap between them is served as "
            "a % of the print; with no second band it is served as UNKNOWN, "
            "never as zero. A band price has fallen through is not a floor: it "
            "is counted overhead.",
            "THE FLOOR APPLIES NO PROVEN-LID FILTER, unlike the ceiling above: "
            "it is the demand read the room gate uses, so a band with fewer "
            "than %d touches still counts as the floor under the print, while "
            "the same band overhead would be served as UNTESTED rather than as "
            "the ceiling. That is why ONE stat line can call the same price "
            "range untested overhead and a floor N%% wide — two questions "
            "about one band, not a contradiction."
            % AG.LID_MIN_TOUCHES,
            "The bands are BOARD geometry on CLOSED bars — swing %s, merge "
            "%s, half-width %s — the same bands the demand boards and the "
            "alerts name, never a second geometry computed for this panel."
            % (geom.get("swing_window"), _pct(geom.get("merge_pct")),
               _pct(geom.get("half_width_pct"))),
            order_line,
        ],
        "stops": [
            "No stop, no target and no size: this is an ORDERING and a STAT. "
            "The stop beside a demand band stays the trade plan's own, %s "
            "under the band floor." % _pct(AG.STOP_BUFFER_PCT),
        ],
        "alerts": alerts,
        "note": _DISCLAIMER,
    }


def _enterable_section() -> dict:
    """🎯 ENTERABLE — who is enterable right now, and what makes a row WATCH or
    BLOCKED.

    Every line is built from the ENFORCING constant or from the module's own
    measured verdict: `alert_gates` for the two standing gates and the floor
    states, `premarket_entry` for the two measured drags and their rates,
    `enterable` for the reason codes, the tab map and the study line. Nothing
    is typed here — a constant change or a re-run moves this panel with it.
    The verdict call is guarded on its own so a half-written MEASURED cannot
    take the rules built from constants off the page.
    """
    from . import enterable as EN
    from . import premarket_entry as PE

    try:
        verdict = EN.measured_verdict() or {}
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: enterable verdict unavailable: %s", exc)
        verdict = {}

    na_tabs = sorted(k for k, v in EN.KIND_BY_TAB.items() if v == EN.KIND_NA)
    held = ", ".join(str(s) for s in AG.FLOOR_HELD_STATES)
    reversal = AG.direction_label(AG.PUSH_DIRECTIONS[0]) if AG.PUSH_DIRECTIONS else ""

    alerts = []
    for key in ("headline", "body", "fallback_note", "limits"):
        val = verdict.get(key)
        if isinstance(val, (list, tuple)):
            val = " ".join(str(x) for x in val if x)
        if val:
            alerts.append(str(val))
    if not alerts:
        alerts.append("MEASURED: the entry-timing study has not reported yet, "
                      "so nothing under this label is a measured claim.")
    alerts.append(
        "PUSHES: every demand push already passes these gates before the read "
        "runs — proximity, room, %s and the floor — so the read is RECORDED on "
        "the row rather than deciding it. A BLOCKED verdict on a push path "
        "means a bug, counted `skipped_not_enterable`; it is never the reason "
        "for a quiet phone." % (reversal or "direction"))

    return {
        "title": "Enterable — is this one worth an entry right now",
        "emoji": "🎯",
        "picks": [
            "READY wants all four at once: a demand band at or below the print, "
            "the print no more than %s above that band's top, at least %s of "
            "headroom to the first PROVEN band overhead, and the band floor "
            "%s. Those are the two standing phone gates and the one gate that "
            "measured — no new threshold was invented for this read."
            % (_pct(AG.ALERT_MAX_ABOVE_DEMAND_PCT), _pct(AG.ALERT_MIN_ROOM_PCT), held),
            "WATCH is READY carrying a measured DRAG, from the 2026-09-08 "
            "autopsy of his own 286 pushes: a reclaim from BELOW the band hit "
            "the floor stop %s of the time against %s for an arrival from "
            "above, and a day down between %s and %s closed above the alert "
            "print only %s of the time against %s on a normal day. A row is "
            "also WATCH when the floor cannot be read at all — unknown is not "
            "a failure on a board, and it fails CLOSED on the phone as it "
            "always has."
            % (_pct(PE.RECLAIM_STOP_PCT), _pct(PE.ARRIVAL_STOP_PCT),
               _pct(PE.WEAK_DAY_LO_PCT), _pct(PE.WEAK_DAY_HI_PCT),
               _pct(PE.WEAK_DAY_UP_PCT), _pct(PE.NORMAL_DAY_UP_PCT)),
            "BLOCKED says which gate failed, in one of these codes: %s. A floor "
            "that is readable and is not %s blocks; the state word comes from "
            "the sweep read itself, so a state nobody has measured can never "
            "read READY by omission."
            % (", ".join(EN.BLOCK_CODES), held),
            "KIND-AWARE. 🚀 breaking rows are graded on headroom to the NEXT "
            "lid alone — that is the existing gate on that kind and nothing "
            "was added to it. These tabs carry NO demand read at all and are "
            "never hidden by the filter, because their rows are pivots, highs, "
            "lids, events, options and value rather than demand reversals: %s."
            % (", ".join(na_tabs) or "none"),
            "A row with NO read — a name the store has not warmed, a legacy "
            "doc with no closed-bar tail — is SHOWN, placed last and counted "
            "\"without a read\". Unknown is never \"not enterable\", and the "
            "hidden count with its reasons is printed on the page so nothing "
            "disappears silently.",
        ],
        "stops": [
            "No stop, no target and no size: this is a READ and a FILTER. The "
            "stop beside a demand band stays the trade plan's own, %s under "
            "the band floor." % _pct(AG.STOP_BUFFER_PCT),
        ],
        "alerts": alerts,
        "note": _DISCLAIMER,
    }


def _explosive_section() -> dict:
    """🧨 Explosive read — the per-name read of a demand-band arrival's
    chance of making his move up toward the first supply band.

    Built from `explosive.MEASURED` through `explosive.measured_verdict()` and
    from the constants that enforce each gate. Nothing is typed here: a re-run
    of the study moves this panel with it, and a constant change moves it too.
    The verdict call is guarded on its own so a half-written MEASURED can never
    take the whole section (and the rules built from constants) off the page."""
    from . import explosive as EX
    from . import amd as AMD
    from . import mood as MD
    from sepa.breakout_audit import VOL_AVG_BARS

    try:
        verdict = EX.measured_verdict() or {}
    except Exception as exc:                                   # noqa: BLE001
        log.debug("rules_info: explosive verdict unavailable: %s", exc)
        verdict = {}

    status = str((getattr(EX, "MEASURED", None) or {}).get("status") or "")
    separates = status == EX.STATUS_SEPARATES

    if separates:
        order_line = (
            "ORDER: the boards rank on the measured score — the percentile "
            "rank of the features the study SELECTED, scored against the "
            "quantile edges frozen at that run. The score never re-fits on "
            "live data, and a name without a demand-band read sorts last "
            "rather than in the middle."
        )
    else:
        order_line = (
            "ORDER: there is no measured score yet, so the 🧨 label "
            "orders on FLOOR HELD first and then on headroom — CLEAR (nothing "
            "proven overhead) ahead of the rest, then the most room to the "
            "first proven band, then a name with no demand-band read last. "
            "That is floor-held + room, and it is NOT an explosiveness "
            "ranking; the chip says so on every surface that shows it."
        )

    alerts = []
    for key in ("headline", "body", "fallback_note", "limits"):
        val = verdict.get(key)
        if isinstance(val, (list, tuple)):
            val = " ".join(str(x) for x in val if x)
        if val:
            alerts.append(str(val))
    if not alerts:
        alerts.append("MEASURED: the study has not reported yet, so nothing "
                      "on this board is a measured claim.")
    alerts.append(
        "NOTHING HERE PUSHES, GATES OR BUYS. The read gates no phone alert and "
        "no paper lane; it orders boards and draws a chip. A name first under "
        "the 🧨 label has not been bought, has not been pushed and has "
        "not passed anything."
    )

    return {
        "title": "Explosive read — from the demand band toward supply",
        "emoji": "🧨",
        "picks": [
            "Who gets a read: a name with a demand band at or below the "
            "print. That is the only condition — the read is not gated on "
            "headroom and not gated on the stop, so a name sitting inside the "
            "band with nothing above it and a name whose floor has already "
            "broken both still carry the chip. What the row shows instead of "
            "a gate is the headroom and the floor state themselves.",
            "What the STUDY measured is narrower than what the board reads: "
            "its cohort keeps only arrivals carrying at least %s of headroom "
            "to the first PROVEN band overhead (CLEAR — nothing proven above "
            "— counts as unbounded headroom) and still printing above the "
            "plan stop, %s under the band floor. Those are the same two gates "
            "the phone uses, so the measurement describes the arrivals he is "
            "already shown, while the chip is drawn on the wider set."
            % (_pct(AG.ALERT_MIN_ROOM_PCT), _pct(AG.STOP_BUFFER_PCT)),
            "What it reads, all on CLOSED bars: RSI over %d sessions, traded "
            "volume against its own %d-bar and %d-day averages, the Keltner "
            "channel position, the AMD cycle grade and the median daily "
            "dollar volume over that same %d-day window. Every one of them is "
            "evaluated BEFORE the name is ranked, and none of them is "
            "live-tape data — the session's own volume is not in the number."
            % (MD.RSI_PERIOD, AMD.VOL_REF_BARS, VOL_AVG_BARS, VOL_AVG_BARS),
            "The floor read is the phone's own: the last %d closed bars plus "
            "today's print and low, and the band's floor must have HELD. Held "
            "/ swept / broken is stated on the row rather than hidden, and a "
            "reversal off a floor that broke is still listed."
            % AG.SWEEP_WINDOW_BARS,
            order_line,
        ],
        "stops": [
            "No stop, no target and no size: this is a board ORDER and a chip. "
            "The stop beside a demand band stays the trade plan's own, %s "
            "under the band floor." % _pct(AG.STOP_BUFFER_PCT),
        ],
        "alerts": alerts,
        "note": _DISCLAIMER,
    }


def BD_MIN_CONSEC() -> int:
    """Bonde's consecutive-quarter minimum, read from the module that enforces
    it rather than typed here."""
    from sepa.buyable_verdict import BONDE_MIN_CONSEC_Q
    return int(BONDE_MIN_CONSEC_Q)


def _sgn_pct(v) -> str:
    """A signed number with a real minus sign, for the panel's prose."""
    v = float(v)
    return ("+%.2f" if v >= 0 else "−%.2f") % abs(v)


def payload(section: Optional[str] = None) -> dict:
    secs = sections()
    if section:
        secs = {k: v for k, v in secs.items() if k == section}
    return {"sections": secs, "keys": list(SECTION_KEYS)}
