# SEPA Contracts Spec — Locked As Of 2026-05-24

**Why this doc exists.** Ajay's real-money trading depends on the SEPA scoring
output (VCP, trend template, stage, RS, ADR, base count). Any refactor of the
codebase MUST preserve every contract listed here. This doc is the source of
truth for what "not broken" means. The companion regression test at
`backend/tests/test_sepa_contracts.py` asserts these contracts machine-readably.

If you change anything in this doc, you are changing trading logic. Bump the
version below and get explicit sign-off before merging.

**Version:** 1.8.0 (2026-07-10, lands with branch
`feat/patterns-audit-2026-07-10` — merging IS the sign-off) — **pattern
verdict layer: shooting-star reporting gate + ledger comparability** (§14).
Previous: 1.7.0 (2026-06-22) — **3-C cheat tag on qualifiers**
(`sepa.cheat`, TTLAC §7). Tags a qualifier forming the cup-completion cheat —
Minervini's earliest/aggressive entry — by book thresholds only (≥25% prior
advance p.133; a 10–40% base off the high p.119/p.133; 10-day volume below the
50-day p.226; a tight VCP coil p.132/134; NOT yet buyable, the cheat is
pre-breakout p.132). Rows carry `cheat_setup`/`cheat_detail`; the FE shows the
chip ONLY in a red (risk_off) regime with `buyable_count == 0`, the book's exact
use case (cheats form during corrections; leaders bottom first, p.123/p.133).
INFORMATIONAL only — the deterministic engine never reads it. Doc:
`docs/sepa/cheat_methodology.md`; locks: `test_cheat.py` +
`test_sepa_contracts.py` (thresholds + scanner attaches the tag). Prior 1.6.0
(2026-06-22) — the **Auto-Pilot intraday entry gate projects
today's volume on the intraday CURVE, not a flat ÷ session-elapsed**
(`sepa.intraday_volume`, TLSW p.229 "Extrapolating Volume Intraday"; the 1.5×
bar is unchanged, p.203). Intraday volume is front-loaded, so the old linear
projection over-credited a hot open — it bought CGNX at ~2× projected RelVol at
~10am, then it faded to 0.72× by the close. The curve is conservative-by-design
(`expected_session_volume_fraction(f) ≥ f`), so it can only make the gate
harder, and converges to the true RelVol at the close. Doc:
`docs/sepa/intraday_volume_methodology.md`; lock:
`test_trading_contracts.py::test_intraday_volume_projection_is_curve_aware_and_conservative`.
Prior 1.5.0 (2026-06-22) — §13: the **hold/sell verdict stop is anchored to
your ENTRY**, never widened on a loser (`position_lens._resolve_stop`, Minervini
pp.295/308-309/311). Auto stop = max(entry × 0.93, trade-plan stop); the old code
used the trade-plan stop alone (≈7% below the *current* price), so a breached entry
stop hid behind HOLD for an underwater holder (the ARM bug). Prior 1.4.0 (2026-06-22)
— §9d: **conviction rank** (`sepa.conviction`,
momentum-led, TLSW p.34/79) is the new default sort on the SEPA page, Leaderboard
and Breakouts board ("most return potential" = volume + dried volume + momentum);
`CONVICTION_WEIGHTS` locked 0.35/0.30/0.25/0.10. The climax/distribution gate now
also drives **ENTER**: `entry_exit._decide` returns AVOID for a climax-top
distribution at any stage (AMAT-class) and HOLD_WATCH for a churn breakout —
"same logic for buyable OR enter." Climax/exhaustion names have conviction
suppressed and are excluded from Top Picks. Prior 1.3.0 (2026-06-21) — §5b clause 9:
`distribution_selling` blocks
`is_buyable`. A name institutions are SELLING (climax-top distribution OR a churn
breakout that closed in the lower third on heavy volume, TTLAC p.188) is held out
of the Enter tier but stays `setup_ready`/`is_candidate` (watchlist). Row adds
`climax_distribution` / `distribution_selling` / `distribution_reason`; §9c reads
now gate Enter (not display-only). Prior 1.2.1 (2026-06-19) — `mvp_exhaustion` is now late-stage-gated:
`is_late_stage (≥4) AND (has_mvp OR climax)` (TTLAC §9 p.199 "late-stage
exhaustion vs early-stage breakout"). Catches late-stage price climaxes the
up-day count misses (MRVL); stops flagging early-base MVP/climax as a sell (the
§9 caveat). Prior 1.2 (2026-06-19) — MVP indicator (TTLAC §1 p.33, §9b) +
base-stage buy gate: §5b clause 4 excludes `is_avoid_stage` (base ≥5) not
`is_late_stage` (bases 3–4 tradeable, TTLAC §9 p.200); clause 8 `mvp_exhaustion`;
MVP near-base-bottom exception (§1 p.34); §3 adds `mvp`/`is_avoid_stage`.
Prior: 1.1 (2026-05-31) — §5b `is_buyable` volume-confirmed-breakout pillar
(book p.203) + §4 institutional-sponsorship rank demotion (book p.195).
Prior: 1.0 (2026-05-24).
**Anchor commit:** locked at the SHA of the first commit that adds this doc.

---

## 1. The blast radius — what CAN and CANNOT change

| Module path                              | Touched by Massive options migration? | Trading-critical? |
|------------------------------------------|---------------------------------------|-------------------|
| `backend/sepa/**`                        | ❌ NO                                  | ✅ YES             |
| `backend/options/**`                     | ✅ YES — full rewrite OK               | ❌ NO (display only) |
| `backend/main.py` SEPA route handlers    | ❌ NO                                  | ✅ YES             |
| `backend/main.py` `/options/*` handlers  | ✅ YES                                 | ❌ NO              |
| `frontend/src/hooks/useSepa.ts`          | ❌ NO — type shape locked              | ✅ YES             |
| `frontend/src/pages/Sepa.tsx`            | ❌ NO                                  | ✅ YES             |
| `frontend/src/pages/SepaCandidate.tsx`   | ⚠ partial — only the Options Flow tab body   | ✅ YES (rest of page) |
| `frontend/src/components/SepaCandidate*` | ❌ NO                                  | ✅ YES             |
| `frontend/src/components/SepaSignalChips`| ❌ NO                                  | ✅ YES             |
| `frontend/src/components/Options*`       | ✅ YES                                 | ❌ NO              |
| `frontend/src/hooks/useOptionsPulse.ts`  | ✅ YES                                 | ❌ NO              |

**Rule:** If a migration PR touches any row marked "❌ NO" under "Touched by"
AND "✅ YES" under "Trading-critical", the PR description must include an
explicit "WHY THIS SEPA CHANGE" section with justification.

---

## 2. SEPA scan response — `/sepa/scan` (GET + POST)

Returns the latest scan results. Top-level shape:

```json
{
  "as_of":              "ISO 8601 string | null",
  "generated_at":       "ISO 8601 string",
  "duration_sec":       "float (informational)",
  "universe_size":      "int",
  "analyzed":           "int",
  "candidate_count":    "int",
  "retry_count":        "int",
  "recovered_count":    "int",
  "permanent_failures": "list[{symbol: str, error: str, attempt: int, skipped?: true}]",
  "candidates":         "list[CandidateRow]   — is_candidate=true subset",
  "all_results":        "list[CandidateRow]   — full universe",
  "market_context":     "dict | null          — informational, may evolve"
}
```

**`permanent_failures` accounting (2026-08-25).** Every universe symbol that
produced no `all_results` row appears here — errors AND deliberate skips, so
`universe_size` reconciles against `all_results` exactly (69 of 1,746 names
used to vanish without a trace). Entries with `"skipped": true` are not
failures: the `error` string carries the reason — `no price data`,
`insufficient history (N bars < 220)`, `stale — last bar YYYY-MM-DD`,
`below institutional liquidity floor`, `trend template unavailable`,
`no cached research (fallback disabled)`, or
`benchmark ETF — excluded from scan by design` (`attempt: 0`).
`recovered_count` still means "failed then succeeded on retry" and never
counts skip records.

Both `candidates` and `all_results` arrays contain `CandidateRow` objects with
the schema in §3.

**Sort:** caller-controlled at read time. Backend does NOT pre-sort.

---

## 3. SEPA `CandidateRow` — the row contract

This is the contract every SEPA card / detail page reads. ALL listed fields
MUST be present on every row, even when null. Schema mirrors what
`backend/sepa/scanner.py:_analyze_symbol()` returns on the happy path.

```python
CandidateRow = {
    # ── Identity ─────────────────────────────────────────────────────────
    "symbol":           str,                  # uppercase ticker
    "name":             str | None,           # company long name
    "last_close":       float | None,         # most recent daily close
    "day_change_pct":   float | None,         # % change vs prior close

    # ── Composite score (Minervini-weighted) ─────────────────────────────
    "score":            float,                # 0 - 100, see §4 for weights
    "rating":           str,                  # STRONG_BUY | BUY | WATCH | NEUTRAL | AVOID
    "is_candidate":     bool,                 # see §5 for gate logic

    # ── Pillars ──────────────────────────────────────────────────────────
    "trend": {                                # Minervini Trend Template
        "symbol":         str,
        "pass_all":       bool,
        "passed":         int,                # 0 - 8
        "checks":         dict[str, bool],    # 8 named gates (see §6)
        "preferred":      dict[str, bool],    # bonus check, informational
        "price":          float | None,
        "ma50":           float | None,
        "ma150":          float | None,
        "ma200":          float | None,
        "week52_high":    float | None,
        "week52_low":     float | None,
        "pct_above_low":  float | None,
        "pct_below_high": float | None,
    },
    "rs_rank":          int | None,           # 1 - 99 IBD-style percentile
    "stage": {                                # Weinstein 4-stage classifier
        "stage":         int,                 # 1 | 2 | 3 | 4
        "label":         str,                 # Basing | Advancing | Topping | Decline
        "slope_up":      bool,                # 200-DMA slope direction
        "dist_200_pct":  float,               # % distance from 200-MA
    },
    "adr_pct":          float | None,         # Average Daily Range %

    # ── Setup ────────────────────────────────────────────────────────────
    "vcp":              VCPResult | None,     # see §7
    "power_play": {
        "is_power_play":        bool,
        "best_40d_gain_pct":    float | None,
    },
    "base_count": {                           # which base #
        "base_count":     int,                # 1, 2, 3, ...
        "is_early_base":  bool,               # ≤ 2 = good
        "is_late_stage":  bool,               # ≥ 4 = score penalty / label
        "is_avoid_stage": bool,               # ≥ 5 = buy-gate exclusion (TTLAC §9)
    },
    "mvp": {                                  # MVP indicator (TTLAC §1 p.33); null if n/a
        "has_mvp":          bool,             # up 12/15 + vol +25% + price +20% (15d)
        "up_days":          int,
        "price_pct":        float,
        "volume_pct":       float,
        "near_base_bottom": bool,             # window began near base low (buy exception)
    },
    "mvp_read": "continuation" | "exhaustion" | None,  # bullish | sell | n/a
    "mvp_exhaustion": bool,                   # MVP reverse/sell read (blocks buy gate)
    "entry_setup": {                          # null when no VCP and no Power Play
        "type":   "VCP" | "POWER_PLAY",
        "pivot":  float,
        "stop":   float,
    } | None,
    "trade_plan":       TradePlan,            # always present; see TradePlan spec

    # ── Volume ───────────────────────────────────────────────────────────
    "volume": {
        "last_vol":               int | None,
        "avg_vol_50":             float | None,
        "up_down_vol_ratio":      float | None,    # ≥ 1.3 = accumulating
        "accumulation":           bool,            # legacy binary flag
        "accumulation_strength":  "strong" | "accumulating" | "neutral" | "distributing" | None,
        "accumulation_days_25":   int | None,      # count over last 25 sessions
        "distribution_days_25":   int | None,
        "cmf_20":                 float | None,    # Chaikin Money Flow
        "cmf_signal":             "inflow" | "outflow" | "neutral" | None,
        "pocket_pivot":           bool,
        "pocket_pivot_detail":    dict | None,
        "high_vol_breakout":      bool,
        "is_drying_up":           bool,
        "vol_dryup":              float | None,
    },

    # ── Momentum + risk ──────────────────────────────────────────────────
    "dual_momentum": {                        # Antonacci 1m/3m/6m/12m
        "return_1m":    float | None,
        "return_3m":    float | None,
        "return_6m":    float | None,
        "return_12m":   float | None,
        "abs_mom_pass": bool,
        "beats_spy":    bool | None,
        "dm_score":     float | None,
    } | None,
    "sell_signals": {
        "action":                              "HOLD" | "WATCH" | "SELL",
        "severity":                            int,
        "signals":                             list[str],
        "climax_15d_gain_pct":                 float | None,
        "largest_1d_down_pct_stage2":          float | None,
        "largest_1w_down_pct_stage2":          float | None,
        "today_1d_return_pct":                 float | None,
        "today_1w_return_pct":                 float | None,
    },

    # ── Liquidity ────────────────────────────────────────────────────────
    "liquidity": {
        "liquid":           bool,
        "avg_dollar_vol":   float,
        "avg_shares":       float,
        "reason":           str,
    },

    # ── Categorical metadata ─────────────────────────────────────────────
    "is_etf":         bool,
    "etf_data":       ETFData | None,        # see ETFData spec
    "is_pioneer":     bool,
    "pioneer_themes": list[{ "id": str, "label": str }],
}
```

**Optional but commonly-present fields** (may be added without bumping the
contract version):

- `fundamentals` — CANSLIM C+A+I checks (gated behind `with_catalyst=True`)
- `moat` — Buffett-style economic moat score. Carries `as_of` (epoch seconds of
  the Yahoo read) since 2026-10-11: a failed read KEEPS the last good moat, so
  it can be older than the row (docs/sepa/moat_carry_forward.md)
- `catalyst` — earnings catalyst summary (book Ch.6 "Categories, Industry
  Groups, and Catalysts," p.95-116). Note: catalyst is a surfaced signal, not a
  scored gate.
- **Industry-group leadership** (additive, DISPLAY-only, 2026-06-09; book Ch.6
  p.102/108): `industry`, `sector`, `group_rs_rank` (int|null, 1=strongest RS in
  its industry group), `group_size` (int|null), `group_leader` (bool, top-3 &
  not a laggard), `is_laggard` (bool, RS trails the group's strongest by
  ≥`LAGGARD_RS_GAP`), `group_leader_symbol` (str|null). Written by
  `sepa/group_leadership.annotate()` as an additive post-pass; the v1 formula
  does NOT read them (no score/gate impact — §12-safe). Source: yfinance
  `industry` via `companies.store` cache (cache-only `get_many_cached`, never
  hits the scan hot path with a live fetch). Thresholds locked by
  `test_group_leadership_constants_locked`; full derivation:
  `docs/sepa/group_leadership_methodology.md` + RFC
  `docs/rfcs/001-industry-group-leadership.md`. Laggard policy is "caution chip
  only" (flag, never demote/exclude).
- `insider` — recent insider transactions
- `scanned_at` — per-row analysis timestamp (added by on-demand analyze path)
- `qualifier` — bool, added 2026-05-27. True when `trend.pass_all AND
  liquidity.liquid`. Matches Minervini's "Trend Template is a qualifier"
  semantics (book p. 79). The wider WATCHLIST tier; `is_candidate` remains
  the strict BUYABLE-NOW tier. Always: `is_candidate=True ⇒ qualifier=True`.
  Surfaced in the top-level scan response as `qualifier_count` and rendered
  in the SEPA hero stat strip alongside `candidate_count`. Additive; does
  not change `is_candidate` semantics or any scoring weight.
- **`buy_verdict`** (additive, DISPLAY-only, 2026-06-16): the combined
  Minervini-buyable + Bonde-sales **PASS / PARTIAL / FAIL** badge shown on every
  card and leading the detail Analysis tab. Written by
  `sepa/buyable_verdict.annotate()` as an additive post-pass (run AFTER
  enrichment so the Bonde pillar sees `fundamentals.sales`); the v1 formula does
  NOT read it (no score/gate impact — §12-safe). Shape: `{status, label, icon,
  tone, both_pass, buyable_now, sales_pending, minervini:{passed, buyable_now,
  stage, reason, cite}, bonde:{passed(bool|null), pending, strong, tier, score,
  growth_yoy_pct, accelerating, consecutive_growth_q, sales_led, reason, cite}}`.
  - **Minervini pillar** `passed` = the `qualifier` flag (Trend Template, p.79);
    `buyable_now` = the `is_buyable` gate (breakout buy point, pp.198-203). It is
    a *combination* of §5's already-locked gates — it introduces no new gate.
  - **Bonde pillar** `passed` = `growth_yoy_pct ≥ SALES_FLOOR_PCT (5%)` AND
    (`accelerating` OR `consecutive_growth_q ≥ BONDE_MIN_CONSEC_Q (2)`), reading
    the already-locked `sepa/sales.py` score (§ sales-confidence). `None` =
    sales not enriched (top-N only) → status stays honest (`sales_pending`),
    never a faked fail.
  - **Combined** `status`: `pass` when the Minervini pillar passes (`both_pass`
    when Bonde also passes); `partial` when exactly one pillar passes; `fail`
    when neither. Renders nothing for ETFs.
  Constants re-export `sales.py`'s floor/preferred (no drift) + one configured
  knob; locked by `test_buyable_verdict_constants_locked_and_display_only`. Full
  derivation: `docs/sepa/buyable_verdict_methodology.md`. Behavioral/regression:
  `tests/test_buyable_verdict.py`.

---

## 4. Score weights — LOCKED

`backend/sepa/scanner.py:60` — DO NOT CHANGE without bumping contract version
and discussing impact on Ajay's open positions.

```python
SCORE_WEIGHTS = {
    "trend_template": 30,   # 8/8 = 30, 7/8 = 26, 6/8 = 22 ...
    "rs_rank":        25,   # rs/99 * 25
    "stage_2":        10,
    "setup":          15,   # VCP or Power Play
    "fundamentals":   10,   # earnings quality — see note below
    "volume":          5,
    "liquidity_adr":   5,
}
# Sum = 100 + late-base penalty of -8 if applicable.
```

> **The `fundamentals` bucket = earnings quality (Minervini Ch.8, book p.140-159)**
> *(meaning changed 2026-06-08, weight unchanged at 10).* It used to be just the
> CANSLIM C+A+I count /3. It is now scaled by the **0-100
> `sepa/earnings_quality.py` score**, which *subsumes* C+A+I and adds the Code 33
> (EPS+sales+margin triple-acceleration, p.158-159), margin expansion (p.145-147),
> EPS/sales acceleration (p.140), and a sales-driven quality penalty for
> cost-cutting/one-time beats (p.141-144). `bonus = 10 × eq_score/100`. When eq is
> unscored (thin history / yfinance fallback) it falls back to the legacy
> `passed/3` bonus, so the prior signal is never lost. Full derivation +
> page cites: `docs/sepa/earnings_quality_methodology.md`. Thresholds locked by
> `test_sepa_contracts.test_earnings_quality_thresholds_locked`.

**Post-sum penalties** (applied to `score` AFTER the weighted sum, so the
weights above stay summed to 100):

| Penalty | Amount | Source |
|---|---|---|
| Late-stage base | −8 | exhaustion (≥4 bases) |
| Institutional-sponsorship demotion | −0 / −4 / −10 / −18 by avg daily $-vol tier | **book p.195** (added 2026-05-31) |
| Earnings-quality red flag | −4 (low-quality beat / inventory) · −6 (double trouble) | **book p.143, 155-157** (Ch.8, added 2026-06-08) |

> **Sponsorship tiers** (`scanner.SPONSORSHIP_TIERS`, locked by
> `test_sponsorship_penalty_tiers_locked`): ≥$100M → 0; $20M–$100M → −4;
> $5M–$20M → −10; <$5M → −18; unknown → 0. Book p.195: *"limit your selections
> to those displaying evidence of being supported by institutional buying."*
> The book gives the concept but **no $ number and no nominal share-price floor**
> (its "Cheap Trap", p.43, is about valuation, not share price). Bands are the
> user-approved (2026-05-31) codification — "tiered bands, stay book-pure, no
> price floor." This sinks thin single-digit names (CVGI ≈ $2.3M/day → −18)
> below liquid leaders without excluding them.

### Rating thresholds — LOCKED

`backend/sepa/scanner.py:48`

```python
def _rating_label(score: float) -> str:
    if score >= 85: return "STRONG_BUY"
    if score >= 70: return "BUY"
    if score >= 60: return "WATCH"
    if score >= 40: return "NEUTRAL"
    return "AVOID"
```

---

## 5. `is_candidate` (watchlist) + `is_buyable` (entry-now) gates — LOCKED

Two distinct tiers (book p.79 separates the *qualifier* from the *buy point*):

### 5a. `is_candidate` = the qualifier / watchlist (book p.79)

A row is `is_candidate: True` if and only if BOTH of:

1. `trend.pass_all == True` (all 8 Trend Template gates pass)
2. `liquidity.liquid == True` (institutional-grade liquidity)

> Book p.79: *"The Trend Template is a qualifier."* A "candidate" is a name worth
> **considering**, not necessarily buying today. (Fixed 2026-05-28 — `is_candidate`
> used to carry the strict gate below; that contradicted the book.)

### 5b. `is_buyable` = the strict "buy NOW" gate (book pp.79-83, 195, 198-204)

A row is `is_buyable: True` if and only if ALL of:

1. `trend.pass_all == True`
2. `stage.stage == 2` (Weinstein Stage 2 advancing)
3. `entry_setup is not None` (VCP or Power Play present)
4. `base_count` is None OR `base_count.is_avoid_stage == False` (bases ≤ 4 —
   **changed 2026-06-19**, was `is_late_stage` / ≤3). TTLAC §9 ~p.200: bases 3–4
   "can also work … treated more as trading opportunities"; only bases 5–6 are
   "extremely failure prone." Bases 3–4 stay buyable (still take the
   `is_late_stage` score penalty).
5. `liquidity.liquid == True`
6. **`volume.high_vol_breakout OR volume.pocket_pivot`** — a VOLUME-CONFIRMED
   breakout (**added 2026-05-31**).
7. **NOT extended past the pivot** — `ext_from_pivot_pct <= BUYABLE_MAX_EXT_PCT`
   (**3.0%**, user-approved 2026-06-09). `ext_from_pivot_pct` = % the last close
   sits above the **buy reference**: `entry_setup.pivot` for VCP / Power-Play (the
   stable base-high pivot), else `volume.recent_high` (the 21-bar breakout high)
   for a bare breakout. `None` reference ⇒ clause passes (degrades to the prior
   behavior). Pocket pivots form inside the base (≤ reference) so they always pass.
   **MVP near-base-bottom exception (2026-06-19, TTLAC §1 p.34):** an MVP run whose
   15-day window began near the base low (`mvp.has_mvp AND mvp.near_base_bottom`)
   is buyable even past the 3% cap — "in position to be bought immediately."
8. **NOT MVP exhaustion** — `mvp_exhaustion == False` (**added 2026-06-19**).
   `mvp_exhaustion = is_late_stage (base ≥4) AND (has_mvp OR climax)` — the TTLAC
   §9 p.199 "late-stage exhaustion move versus an early-stage breakout move" read.
   A late-stage base showing the full MVP footprint OR a pure price climax
   (`sell_signals.climax_run_25pct_in_3w`) is a SELL, never a buy — the climax leg
   blocks a late-stage blow-off the up-day count alone misses (e.g. MRVL base 4,
   +52%/3wk, 10/15 up). From an early/mid base (≤3) the same action is bullish (§9
   caveat), so it is NOT blocked here (the extension cap still governs it). See
   `docs/sepa/mvp_methodology.md`.
9. **NOT institutions-selling** — `distribution_selling == False` (**added
   2026-06-21**, Ajay: "if big institutions are selling, block this from coming
   up in the buy list"). `scanner._distribution_context` sets it when EITHER a
   climax-top distribution is active (`climax_distribution.is_distribution`) OR
   the most-recent volume-confirmed breakout is a clear **churn** — closed in the
   lower THIRD (`volume.BREAKOUT_GATE_CHURN_LOC = -0.30`) on heavy volume (TTLAC
   p.188, "heavy volume on a down day → large investors liquidating"). Stricter
   than the chart's lower-half "suspect" warning, so ordinary intraday fades and
   big net-positive moves stay buyable. The name stays `setup_ready` /
   `is_candidate` (watchlist) — only the strict Enter tier excludes it. See
   `docs/sepa/climax_distribution_methodology.md` → "Gating".

> Book p.224 verbatim: *"You want to buy as close to the pivot point as possible
> without chasing the stock up more than a few percentage points."* The book gives
> no exact number; **3%** is the user-approved house value, shared with the pivot
> meter (`frontend/src/lib/pivotTiming.ts` `BUY_ZONE_PCT`) so the gate, the meter's
> "Extended" line, and the WAIT-on-extended banner agree. **Fixes the 2026-06-09
> ARCB/VECO real-money bug**: a high-volume breakout that ran well past its pivot
> read `is_buyable=True` even though clause 6 (`high_vol_breakout` = close above the
> 21-bar high, no upper bound) ignored distance-to-pivot. Extended names now drop to
> `is_candidate` / `setup_ready` (watchlist), not the buyable tier. Additive row
> fields `ext_from_pivot_pct` and `is_in_buy_zone` surface the reason + feed the
> leaderboard live re-check. Locked by `test_buyable_rejects_extended_past_pivot`.

> Book p.203 verbatim: *"the point at which you want to buy is when the stock
> moves above the pivot point **on expanding volume**."* A breakout on
> below-average volume is NOT a Minervini buy (p.203-204: *"almost every failed
> base structure can be traced back to some faulty characteristic that was
> overlooked"*). This drops CVGI-class single-digit names that pass 8/8 but are
> breaking out on thin volume from the buyable tier — they stay `is_candidate`.

Source: `backend/sepa/scanner.py` (`_analyze_symbol` full + fast paths).
Contract test: `test_is_candidate_gate_logic` + `test_is_buyable_gate_logic`.

**Why this matters:** the /sepa list ranks by `score` and the buyable tier flags
what's actionable today. Both feed Ajay's real-money decisions.

### 5c. `setup_ready` + breakout recency — the toggleable "Enter" (2026-06-02)

`is_buyable` is the canonical STRICT gate (today's volume-confirmed breakout) and
is unchanged. Two additive fields let the FE relax the SAME-DAY breakout
requirement without touching the strict gate (user: *"it's ok to not have high
volume breakout… they may have a breakout in the past week sometime"*):

- **`setup_ready`** (row, `scanner._is_setup_ready`) = is_buyable gates **1–5
  minus** the volume-breakout clause (#6). The "in a proper base, waiting for the
  trigger" tier. `is_buyable == setup_ready AND (high_vol_breakout OR pocket_pivot)`.
- **`volume.days_since_breakout`** (int | null) = bars since the most recent
  volume-confirmed breakout within `BREAKOUT_RECENCY_LOOKBACK` (**15**); `0` =
  today, `null` = none in window. A bar is a breakout when its volume > 1.5× the
  trailing 50-day average AND its close exceeds the prior-21-bar high (the same
  test as `high_vol_breakout`, vectorized). At the last bar it equals
  `high_vol_breakout`.

The FE **Breakout** toggle maps to:

| Mode | Enter set |
|---|---|
| **Today** (default, book-strict) | `is_buyable` |
| **≤1wk** | `setup_ready AND days_since_breakout ≤ 5` |
| **Any** | `setup_ready` (no trigger gate) |

The 15-bar horizon and the ≤5 "1-week" threshold are pragmatic recency
operationalizations, **not** verbatim book numbers — Minervini's canonical buy
point is the breakout day itself (p.203). Contract: `test_breakout_window.py`
(`make contracts-breakout`) + `test_setup_ready_is_buyable_minus_breakout`.

> **Data-integrity dependency — the phantom-bar guard (2026-06-02).** Gate #6
> reads the LAST cached daily bar. Before the regular session prints, the bulk
> snapshot can echo the prior day's completed aggregate into a bar stamped with
> *today's* date — two adjacent bars with byte-identical close AND volume. The
> duplicate close already sits inside `recent_high`, so `last_close > recent_high`
> (the breakout test in `volume.analyze`) becomes mathematically impossible:
> `high_vol_breakout` reads `False` for the **entire universe** and `is_buyable`
> collapses to ~0. This silently masks every real breakout. Guarded two ways in
> `backend/sepa/prices.py`: `patch_latest_closes` refuses to append a snapshot bar
> that duplicates the prior stored session, and `load_prices` strips a trailing
> exact-duplicate bar at read time (`_drop_phantom_tail`) so the cache self-heals
> on the next scan. Regression: `backend/tests/test_phantom_bar.py`
> (`test_phantom_suppresses_breakout_guard_restores_it`), run via
> `make contracts-phantom`. Two real sessions never share volume to the share, so
> the guard only ever drops placeholders.

> **Staleness floor — delisted / halted / renamed (2026-06-02).** `_analyze_symbol`
> (and the fast path) drop any symbol whose newest bar is older than
> `prices.STALE_MAX_CALENDAR_DAYS` (**14** ≈ 10 trading days) BEFORE scoring. A
> delisted name keeps a frozen last bar in the cache (the patcher bumps its TTL
> but appends nothing because the feed returns NotFound), and that frozen bar can
> read as a pocket pivot / breakout and leak straight into the buyable tier — e.g.
> **CFLT** stopped trading 2026-03-16 on an M&A volume spike yet scored
> `is_buyable` ~3 months later with a dead chart. The gap between an active name
> (last bar 0–3 days old) and a delisted one (months) is large, so 14 days clears
> weekend / holiday / transient-patch-gap noise. `prices.is_stale(df, asof=…)`;
> regression in `test_phantom_bar.py` (`test_is_stale_*`).

> **Foreign head cut (2026-09-29).** `load_prices`/`bulk_cached_frames` drop a curated foreign head: bars of a different security under a reused / reorganised ticker (`sepa.symbols.FIRST_SESSION`, and a RENAMES target's head that fails `splice_history`'s gap/ratio tests), via `prices._cut_foreign_head`; a symbol in neither map is returned unchanged. Evidence: `docs/sepa/dual_momentum_data_audit_2026_09_29.md`; regression `backend/tests/test_foreign_head_cut_2026_09_29.py`.

> **Stored window floor, day-matched overwrite, closed-day settle (2026-12-19).** `load_prices` never stores less than `prices.DEFAULT_PERIOD`; a shorter request is sliced on return (`_store_period`, `_window`). `patch_latest_closes` overwrites today's stored bar by its day whatever its stamp, and first settles the last closed market day to Massive's grouped-daily final bar for the names it was given (`settle_closed_bars`); an older day, or a name no patch reached, is settled by the weekend's full refetch. The append guard and the read guard share one echo test (`_is_phantom_echo` → `_drop_phantom_tail`). Evidence: `docs/sepa/price_history_volume_fix_2026_12_19.md`; regressions `backend/tests/test_price_store_window_2026_12_19.py`, `backend/tests/test_price_patch_settle_2026_12_19.py`.

### 5d. The green **ENTER** verdict requires Stage 2 (2026-06-02)

The per-card **decision verdict** (`entry_exit.decision` — the green/amber banner
"In the buy zone … Enter with a close-basis stop") and the **pivot meter**
(`frontend/src/lib/pivotTiming.ts`, the `GO · at pivot on volume` pill) are
SEPARATE code paths from `is_buyable`. Before this fix `entry_exit._decide`
consulted stage **only to reject Stage 3/4** — so a **Stage 1 base** that fired a
one-day pocket-pivot/volume pop with price sitting at the pivot read
`actionable + volume-confirmed → ENTER`, **contradicting the same card's WATCH
verdict and `S1 · Basing` label** (the **SMCI** case, 2026-06-02).

> **Book — only buy Stage 2.** Stage 1 is the neglect/basing phase (p.69); the buy
> comes on the **Stage 1→2 transition** confirmed by the Trend Template (p.79) and
> a breakout on expanding volume (p.203). A volume pop *inside* a Stage 1 base is
> exactly the false-start the template filters out.

**Contract:** `ENTER` (green) may fire only when the name is book buyable-eligible:

- Backend `entry_exit.build_entry_exit` takes `setup_ready` (the scanner's
  `_is_setup_ready`: Trend Template 8/8 + Stage 2 + setup + not late + liquid) and
  `_decide` gates the ENTER branch on it; standalone (no `setup_ready` passed) it
  falls back to `stage == 2`. A non-eligible in-zone name returns **WAIT** ("still
  basing (Stage 1) — not a confirmed Stage 2 advance") / **HOLD_WATCH**, never ENTER.
- Frontend `pivotTiming` mirrors the gate: an at/above-pivot name that is not
  `is_buyable`/`setup_ready` (or, fallback, `stage.stage === 2`) downgrades from
  `GO`/`AT_PIVOT` to the new **`NOT_STAGE2`** state ("Wait · not Stage 2 yet")
  instead of flashing a green GO.

This keeps the banner + meter in lock-step with `is_buyable` and the Stage label —
no more WATCH-but-ENTER cards. Contracts: `test_entry_decision_stage2.py` +
`test_enter_verdict_requires_stage2` (in `test_sepa_contracts.py`) +
`pivot-meter` frontend contract (`scripts/contracts.mjs`). Methodology:
`docs/sepa/entry_decision_methodology.md`.

> **Earnings blackout wired into the scan (2026-09-29, MU).** `build_entry_exit`
> always implemented the pre-earnings blackout (`PREEARNINGS_BLOCK_DAYS` = 3,
> verdict step 2 → **WAIT** "Earnings in Nd — don't enter naked"), but neither
> scanner call site passed `earnings_date`, so it never fired (MU, reporting
> 2026-09-30 AMC, read actionable on 09-29). Both paths (`_analyze_symbol` full
> scan, `_hot_recompute` fast scan) now pass `scanner._next_earnings_date(sym,
> earnings_map)`; the map is ONE cached read per scan of Mongo
> `earnings_calendar` via `earnings_watch.bulk_map()` (the FE 📅 chip's source,
> today..+30d). Past / unparseable / missing dates → None → the card is exactly
> as before. Blackout length and verdict order unchanged. Contracts:
> `test_scanner_feeds_earnings_date_to_entry_exit` (in `test_sepa_contracts.py`)
> + `tests/test_earnings_blackout_2026_09_29.py` (AST source guard on both call
> sites).
>
> **Round 2 (same day, critic).** (1) The on-demand callers now pass the same
> one-read map (`earnings_map = await asyncio.to_thread(sc._earnings_map)` /
> `scanner._earnings_map()`): `POST /sepa/analyze` (the card's **Rescan**
> button — it writes its row back into the latest scan, so it used to WIPE the
> blackout the scan had set), `POST /sepa/rescan`, the `GET /sepa/candidate`
> fallback and `position_lens`. NOT changed (outside the fix list, reported):
> the `/sepa/verdicts` batch helper `_analyze_for_verdict`. (2) The source guard
> pins the keyword VALUE (`earnings_map` bound from `_earnings_map`, or the
> helper call; `earnings_date=_next_earnings_date(symbol, earnings_map)`), and
> end-to-end tests drive the real `scan_universe` / `scan_universe_fast` loops —
> incl. the retry and fast-fallback submits — and the real `sepa_analyze_one`
> body; each call site mutated to `None` fails a test. (3) Days-to-earnings is
> counted on the **America/New_York** calendar (`entry_exit.et_date`, also used
> by the scanner's past-date drop): on UTC a scan after 20:00 ET (EDT) blocked a
> report 4 days out a day early and dropped a same-day report as "past".
> `PREEARNINGS_BLOCK_DAYS` and the verdict order are unchanged.

---

## 6. Trend Template — 8 gates LOCKED

**Source of truth:** Mark Minervini, *Trade Like a Stock Market Wizard* (McGraw-Hill, 2013),
**book p. 79** — the "Trend Template" box listing the 8 criteria. Verified verbatim against
the printed list 2026-05-27.

> Quote from book p. 79 (verbatim): *"It's important to point out that a stock must
> meet all eight of the Trend Template criteria to be considered in a confirmed
> stage 2 uptrend."*
>
> Note also book p. 79 prelude: *"The Trend Template is a qualifier."* — i.e., this
> set of 8 criteria yields the screened universe Minervini then runs fundamentals +
> setup analysis against. It is NOT his definition of "ready to buy."

Code location: `backend/sepa/trend_template.py:58-69`. Identifiers are exact dict keys.

| # | Book p.79 criterion | Code expression |
|---|---|---|
| 1 | Stock price above both 150-day (30-week) AND 200-day (40-week) MA | `price > MA150 and price > MA200` |
| 2 | 150-day MA above 200-day MA | `MA150 > MA200` |
| 3 | 200-day MA trending up **at least 1 month** (preferably 4–5 months) | `MA200_today > MA200_22_bars_ago` (22 bars = 1 mo) |
| 4 | 50-day (10-week) MA above both 150-day and 200-day | `MA50 > MA150 > MA200` |
| 5 | Stock price above 50-day MA | `price > MA50` |
| 6 | Stock price **at least 30% above** 52-week low | `pct_above_low >= 30` |
| 7 | Stock price **within 25% of** 52-week high | `pct_below_high <= 25` |
| 8 | RS rank (IBD) **≥ 70** (preferably 80s–90s) | `rs_rank >= 70` |

Preferred (book p.79, criterion 3 parenthetical "preferably 4–5 months minimum"):
- `ma200_trending_up_5mo`: `MA200_today > MA200_110_bars_ago` (110 bars ≈ 5 mo)

```python
passed = sum(checks.values())  # 0 to 8
```

---

## 7. VCP rules — LOCKED

**Source of truth:** Mark Minervini, *Trade Like a Stock Market Wizard*,
**Chapter 10 "A Picture Is Worth a Million Dollars," pp. 198–203.** Verified
2026-05-27.

> **Book p. 198 (definition):** *"A common characteristic of virtually all
> constructive price structures (those under accumulation) is a contraction
> of volatility accompanied by specific areas in the base structure where
> volume contracts significantly."*
>
> **Book p. 198 (contraction count):** *"During a VCP, you will generally see
> a succession of anywhere from **two to six contractions**... Typically,
> most VCP setups will be formed by two to four contractions, although
> sometimes there can be as many as five or six."*
>
> **Book p. 199 (shrinkage rule):** *"I like to see each successive
> contraction contained to **about half (plus or minus a reasonable amount)**
> of the previous pullback or contraction."*
>
> **Book p. 200 (base width):** *"that is **four to seven weeks** in duration"*
> (Darvas-style flat base). Bases can range 3–60 weeks per p. 197.
>
> **Book p. 186 (max correction):** *"the correction for a healthy stock from
> peak to low will be contained within **25 to 35 percent** and during severe
> bear market declines could be as much as **50 percent**, but the less, the
> better. A correction of more than 50 percent is generally too much."*
>
> **Book p. 202 (worked example — VIVO "40W 31/3 4T"):** 40-week base,
> 31% deepest correction, 3% final pullback, 4 contractions.
> Earlier in the same example (p. 201–202): 31% → 17% → 8% → 3% sequence.
>
> **Book p. 203 (volume):** *"Tightness in price... should be accompanied
> by a significant decrease in trading volume."* Buy point: *"when the stock
> moves above the pivot point on expanding volume."*

Code location: `backend/sepa/vcp.py`. Contracts: `backend/tests/test_vcp.py`
(behavioral, synthetic series) + `tests/test_sepa_contracts.py::test_vcp_constants_locked`
(source guard). Full spec: **`docs/sepa/vcp_methodology.md`**.

> **Downstream consumer — Demand Zones (2026-06-07).** `backend/supply_demand/
> demand_zones.py` reads `base_low`, `pivot_buy_price`, and `base_depth_pct` off
> `vcp.detect` to build the `/demand-zones` price bands. Renaming or dropping any
> of those three fields breaks the demand-zone band — guarded by
> `tests/test_supply_demand.py::test_zone_source_is_the_locked_vcp_detector` and
> the base→zone mapping tests. Spec: `docs/supply_demand/demand_zones_methodology.md`.

> **Base-window rewrite (2026-06-01).** The detector now measures the base on
> the **most recent CONTRACTING consolidation**, not high-to-low across the
> whole 325-bar window. Book p.205: *"the contractions will be smaller from left
> to right as supply is absorbed."* The old whole-window measure read every
> momentum leader as 60–94% deep → `too_deep` → **zero VCPs** (see "Resolved
> gaps" below).

| Rule | Book source | Threshold in code (current) |
|---|---|---|
| Search horizon (max base age) | p.197 "3 to as many as 60 weeks" | 325 bars (≈65 wks) — SEARCH window, not the base |
| Recent-base isolation | p.205 "smaller from left to right" | maximal suffix of contractions with decreasing depth |
| Min / max contractions | p.198–199 "two to six" | 2 ≤ n ≤ 6 |
| End-to-end tightening | p.199 "about half ± reasonable amount" | final ≤ 0.6 × first contraction |
| Tight right side (final contraction) | p.202 example "3 percent" | ≤ 12% |
| Maximum base depth | p.186 ">50% generally too much" | base ≤ 40% (else `too_deep`) |
| Minimum base depth | p.198 "say, 25 percent" / handle ~5% | base ≥ 5% (sub-handle = flat line) |
| Ideal base depth (flag) | p.186 "25 to 35 percent" | 8%–35% (`ideal_depth_range`) |
| Pivot quality — prior advance | p.197 "forms after an advance" | ≥ 20% from pre-base low to base high |
| Volume drying (flag) | p.205 "volume contracts" | final_vol / base_vol < 0.8 |

**`has_base = True`** requires ALL of (code, vcp.py current logic):
- `n_contractions >= 2`
- end-to-end tightening — `final ≤ 0.6 × first` contraction depth
- `base_depth_pct >= 5` (deep enough to be a real pullback)
- `too_deep == False` (base ≤ 40%)
- `tight_right_side == True` (final contraction ≤ 12%)
- `pivot_quality_ok == True` (≥ 20% prior advance)

> **Configured thresholds — NOT book numbers (acknowledged 2026-06-09 audit).**
> Several gates above operationalize qualitative book guidance with chosen
> numbers; the page cites anchor the *concept*, not the figure:
> - **`too_deep` = 40%** is deliberately *tighter* than the book's **50%**
>   "generally too much" line (p.186, ideal 25-35%). It rejects 40-50% bases the
>   book would still tolerate in weak tapes — a recall/precision trade we own.
> - **pivot prior-advance ≥ 20%**: p.197 only says a base "forms after an
>   advance" (qualitative, no %). The 20% is chosen, like the 12% right-side
>   ceiling and the 0.6× end-to-end tightening.
> - **final ≤ 0.6× first** codifies p.199's "about half (plus or minus a
>   reasonable amount)"; **0.8** volume-dry ratio codifies p.205's "volume
>   contracts."
> None of these are "Minervini said 40/20/0.6"; they are our codifications and
> may be tuned without contradicting the book.

**Resolved gaps** (2026-05-27 audit → fixed 2026-06-01, locked by `test_vcp.py`):
1. ✅ Whole-window depth → now isolates the most recent contracting base
   (`test_measures_recent_base_not_full_window`).
4. ✅ `pivot_quality` now measures the pre-base low up to the base's left-side
   high, not an unrelated window low.

**Open** (acceptable): the 5-bar swing window is tight, so weekly-scale Ts in
very long bases may be missed; first-contraction magnitude is captured by the
overall depth gate rather than a separate "≈25%" rule.

---

## 8. Weinstein Stage classifier — LOCKED

**Source of truth:** Minervini Ch 5 "Trading with the Trend," **pp. 65–77**.
Stan Weinstein 4-stage framework as adopted by Minervini (book p. 64-65 cites
Weinstein's *Secrets for Profiting in Bull and Bear Markets*, 1988).

> **Book p. 66 (four stages):**
> 1. Stage 1 — Neglect phase: consolidation
> 2. Stage 2 — Advancing phase: accumulation
> 3. Stage 3 — Topping phase: distribution
> 4. Stage 4 — Declining phase: capitulation
>
> **Book p. 69 (Transition Stage 1→2, "Transition Criteria"):**
> 1. Stock price above both 150-day and 200-day MA.
> 2. 150-day MA above 200-day MA.
> 3. 200-day MA has turned up.
> 4. Series of higher highs and higher lows.
> 5. Large up weeks on volume spikes vs low-volume pullbacks.
> 6. More up weeks on volume than down weeks on volume.
>
> **Book p. 71–72 (Stage 2 characteristics):** price above 200-day, 200-day
> in uptrend, 150-day above 200-day, 50-day above 150-day, volume spikes
> on up days/weeks vs contractions on pullbacks.
>
> **Book p. 74–76 (Stage 3 characteristics):** widening volatility, major
> price break on volume since stage 2 start, may undercut 200-day, 200-day
> losing upward momentum and flattening.
>
> **Book p. 75 (Stage 4 characteristics):** vast majority of price action
> below 200-day, 200-day in definite downtrend, near/at 52-week lows,
> lower lows and lower highs, short MAs below long MAs.

Code location: `backend/sepa/stage.py`. Decision tree:

| Stage | Condition | Book reference |
|-------|-----------|----------------|
| **2** (Advancing) | `slope_up AND price > MA50 > MA150 > MA200` **AND** volume confirms (not distributing, no CMF outflow) | p. 71-72 (geometry **and volume**) |
| **3** (Topping — geometry) | `price < MA50 AND price > MA200 * 0.9 AND MA150 > MA200` (slope-agnostic) | p. 74 (200-day "loses upside momentum, flattens, rolls over"; price "may undercut its 200-day") |
| **3** (Topping — volume override) | Geometry says Stage 2 BUT `vol.accumulation_strength == 'distributing'` OR `vol.cmf_signal == 'outflow'` | p. 74-76 (distribution is a stage-3 tell) |
| **4** (Decline)   | `slope_down AND price < MA50 < MA150 < MA200` | p. 75 |
| **1** (Basing)    | Default — any non-matching state | p. 67 |

Slope = MA200 today vs MA200 22 bars ago. `slope_up = today > prior`.
22 bars ≈ 1 month, matching book p. 79 trend template criterion #3.

**Stage-3 slope fix (2026-06-09, book-audit, explicit user sign-off).** The
geometric Stage-3 branch previously required a *rising* 200-day MA
(`slope_up`). That is backwards for a top: **book p.74** — *"The 200-day moving
average will lose upside momentum, flatten out, and then roll over into a
downtrend"* and price *"may undercut its 200-day."* So a genuinely topping name
whose 200-day had flattened/rolled over matched neither this branch nor Stage 4
(which needs a fully-inverted stack) and fell through to **Stage 1 "Basing,"**
masking the top. The branch is now **slope-agnostic** and instead requires the
prior Stage-2 stack to still be intact (`MA150 > MA200`) — the structural marker
that separates a *post-advance top* from a *post-decline base* (where the stack
is recovering from inversion, `MA150 ≤ MA200`). The earlier cite "lost MA50 but
still above MA200" was also corrected: **p.74 describes the 200-day rolling
over and price undercutting it, and does not mention the 50-day MA.**

> **Buy-side-safe by construction.** This branch can only return Stage 3, never
> Stage 2, so it cannot manufacture a buy signal (`is_buyable` and the ENTER
> verdict both require `stage == 2`). It only refines the Basing-vs-Topping label
> feeding the holding / sell-side read — and Topping is the more cautious,
> book-correct label for a stalling post-advance name. Quantified against the
> latest scan the day it shipped: **1 of 105 names (VRTX) moved Basing→Topping;
> 0 names moved into Stage 2.** Behavioral + regression locks:
> `backend/tests/test_stage_classifier.py`
> (`test_stage3_flat_200_rollover_is_topping_not_basing`,
> `test_stage3_branch_never_returns_stage2`). Bumping the contracts version is
> not required (the formula is now MORE faithful to the book — the original was a
> documented gap), matching the precedent of the 2026-05-28 volume-confirmation
> refinement below.

**Volume confirmation rule (added 2026-05-28, with explicit user sign-off).**
Pre-fix behaviour: classify only inspected MA geometry + 200-DMA slope.
A name with perfect Stage 2 MA stack but actively-distributing volume
was returned as `stage: 2`, directly contradicting book p.71-72 verbatim:

> *"Volume spikes on big up days and big up weeks are contrasted by
> volume contractions during normal price pullbacks. There are more up
> days and up weeks on above-average volume than down days and down
> weeks on above-average volume."*

That description IS Stage 2; its absence rules it OUT. Post-fix, when
`stage.classify(df, vol=...)` is called with the output of
`volume.analyze(df)`, a Stage-2-by-geometry result is downgraded to
Stage 3 (Topping) when **either** of the following volume signals fires:

- `vol.accumulation_strength == 'distributing'` — more selling pressure
  than buying over the recent window
- `vol.cmf_signal == 'outflow'` — Chaikin Money Flow signals
  institutional money exiting

> **How `accumulation_strength == 'distributing'` is decided** is its own
> locked spec: **`docs/sepa/distribution_methodology.md`** (v1.0, 2026-05-31).
> Short version: distribution is **volume-primary** (up/down vol ratio + CMF),
> not a distribution-day count — the count is only a `ratio < 1` gated
> backstop. Enforced by the `test_distribution_*` cases in
> `test_sepa_contracts.py`.

Downgrade payloads include two extra keys (`volume_disagreement: True`,
`volume_reason: <human-readable explanation citing the book pages>`)
so a downstream caller can surface WHY a name was reclassified.

**Backwards-compat.** `stage.classify(df)` with no `vol=` kwarg behaves
exactly as before — pure geometry. The contracts regression suite
(`backend/tests/test_sepa_contracts.py`) continues to pass against the
no-vol code path. `backend/sepa/scanner.py` was updated to compute
`vol = volume.analyze(df)` BEFORE calling `stage.classify(df, vol=vol)`
in both the full-scan and fast-scan paths.

**Why this is a contracts §12 change** despite being a refinement, not a
rewrite: it changes the **set of names returned with `stage: 2`** in
the SEPA scan output. Names previously labelled Stage 2 with distributing
volume (e.g. ANTX on 2026-05-28) now return Stage 3. Strict
`is_candidate` gate (§5) requires Stage 2, so those names also drop out
of the candidate list. Bumping contracts version not required (formula
is now MORE faithful to the book — the original was a documented gap),
but explicit user sign-off was obtained before edit.

---

## 9. Base count — LOCKED

**Source of truth:** Minervini Ch 5, **pp. 80–83** ("Where Are We on This
Mountain? The Base Count").

> **Book p. 80–81:** *"After a run upward, there is profit taking, causing
> a temporary pullback, during which the stock builds a base."* Multiple
> bases stack along a Stage 2 advance.
>
> **Book p. 81 (late-stage rule):** *"Generally, this occurs after three to
> five bases have formed along the stage 2 uptrend. The later-stage bases
> coincide with the point at which the stock's accumulation phase has
> become too obvious."*
>
> **Book p. 81 (early-base bias):** *"Bases 1 and 2 generally come off a
> market correction, which is the best time for jumping on board a new
> trend. As the stock makes a series of bases along the stage 2 uptrend,
> base 3 is a little more obvious but usually still tradable. By the time
> a fourth or fifth base occurs (if it gets that far), the trend is becoming
> extremely obvious and is definitely in its late stages."*

Code location: `backend/sepa/base_count.py`:

- Lookback: 504 bars (≈2 years) — practical horizon for a complete Stage 2 run
- New base counted when: new 50-day rolling high reached AFTER ≥15 bars of
  consolidation (≈3 weeks, matching book minimum base duration) AND >30 bars
  since last base break
- `is_early_base = base_count <= 2` ← book p. 81 "Bases 1 and 2"
- `is_late_stage = base_count >= 4` ← book p. 81 "a fourth or fifth base...
  definitely in its late stages." Triggers -8 score penalty in scanner.
- `is_avoid_stage = base_count >= 5` ← **TTLAC §9 ~p.200** *"bases 3 and 4 can
  also work, but are later in the cycle … Bases 5 or 6 are extremely failure
  prone and should be viewed as opportunities to sell."* (**added 2026-06-19**.)
  This — NOT `is_late_stage` — is the **buy-gate exclusion** (§5b clause 4): bases
  3–4 stay tradeable. The `is_late_stage` (≥4) label/penalty is unchanged.

> **Honesty (TTLAC §9 audit, 2026-06-19):** this detector is a pragmatic
> 50-day-high heuristic, not a parsed base structure. It UNDER-counts climactic
> blow-off rallies (which never form a 15-bar consolidation, so they read as base
> 1). The MVP exhaustion gate (`mvp_exhaustion`, §5b clause 8) is the safety net
> that blocks buying those. Full base-count refactor + P/E-expansion confirmation
> are deferred. See `docs/sepa/mvp_methodology.md`.

---

## 9b. MVP indicator — LOCKED (TTLAC §1 p.33 / §9 p.199)

David Ryan's MVP / "ants" continuation footprint over the trailing 15 days, with
the reverse/sell read in late stage. Constants LOCKED in
`test_mvp_constants_locked`; full methodology in `docs/sepa/mvp_methodology.md`.

- `MVP_UP_DAYS_MIN = 12` (up 12 of 15 days) ← TTLAC §1 p.33
- `MVP_PRICE_PCT_MIN = 20.0` (+20% over 15 days) ← TTLAC §1 p.33
- `MVP_VOLUME_PCT_MIN = 25.0` (+25% volume over the window) ← TTLAC §1 p.33
- `MVP_WINDOW = 15`

Row fields: `mvp` (footprint + `near_base_bottom`), `mvp_read`
(`continuation` | `exhaustion` | null), `mvp_exhaustion` (blocks the buy gate).
Score: exhaustion −8; continuation off an early base +3.

---

## 9c. Breakout footprint + climax distribution (2026-06-21)

Two paired "whose hands?" reads. They **never feed the SEPA score** (ranking
unchanged), but as of 2026-06-21 they **gate the Enter tier** — see §5b clause 9
(`distribution_selling` blocks `is_buyable`; the name stays a candidate/watch).
Page cites in `docs/sepa/breakout_footprint_methodology.md` +
`docs/sepa/climax_distribution_methodology.md`; constants locked in
`test_breakout_footprint_constants_locked` + `test_climax_distribution_constants_locked`;
the gate is locked in `test_distribution_gate.py` + `test_distribution_blocks_buyable` below.

- **`breakouts[].footprint`** (`sepa.volume.breakout_footprint`) — who fired each
  breakout: `hands` ∈ {`heavy_institutional`, `institutional`, `light`,
  `suspect`} from close-location + volume + the up/down run-up (TTLAC p.186;
  churn p.188). `emerging` (`sepa.volume.emerging_breakout`) flags a breakout
  setting up under the pivot (p.203 / VCP) — a watch, not a buy.
- **`climax_distribution`** (`sepa.climax_distribution.detect`) — who's SELLING a
  climax run: `read` ∈ {`distribution_underway`, `climax_extended`, `none`} from
  the climax gain, up-day dominance, and the heavy-down-day / churn / reversal /
  exhaustion-gap tells (TTLAC pp.187-188). REGRESSION-guarded so a clean all-up
  run reads `climax_extended`, never `distribution`.

### Breakout-board `setup_note` — "extended, wait for a pullback" (2026-06-22)

`breakout.board()` rows carry `setup_note` explaining WHY a SETUP row isn't
buyable, so the Breakouts page can say *"extended +X% past the $Y pivot — wait
for a pullback"* instead of a bare SETUP badge (Ajay 2026-06-22). It reuses the
SAME `scanner.ext_from_pivot_pct` + `BUYABLE_MAX_EXT_PCT` (3%) the gate uses, so
it fires for exactly the names `is_buyable` dropped for extension (TLSW p.224 —
don't chase >a few % past the pivot). `{"kind": "extended", ext_pct, pivot}` or
`None`. Distribution names (`distribution_selling`) are excluded — that's their
own held-out reason. Display-only; no score/gate change. Locked in
`test_breakout_board.py::test_setup_note_*`.

---

## 9d. Conviction rank + climax-aware ENTER (2026-06-22)

**Conviction rank** (`backend/sepa/conviction.py`) — a 0–100 number that ranks the
SEPA page, the Leaderboard and the Breakouts board by "most return potential" from
the three signals Ajay named (volume + dried volume + momentum) plus a
reward:risk closer. **Momentum-led** per the book's SEPA ranking (TLSW p.34 SEPA
ranking, p.79 RS leadership). It is the new **default sort** on all three surfaces;
the prior sorts stay as options. Full derivation + page cites in
`docs/sepa/conviction_methodology.md`.

`CONVICTION_WEIGHTS` (LOCKED, `test_conviction_weights_locked`):

| Leg | Weight | Inputs | Book |
|---|---|---|---|
| momentum | **0.35** | `rs_rank`, `dual_momentum.abs_mom_pass`, `beats_spy` | TLSW p.34/79/96/111, Ch.9 |
| coil | **0.30** | `vcp.tightness`, `volume.vol_dryup`, `vcp.has_base` | TLSW p.198/203/206/226 |
| demand | **0.25** | `accumulation_strength`, `cmf_signal`, `up_down_vol_ratio`, breakout/pocket-pivot | TLSW p.203 |
| reward_risk | **0.10** | `risk_to_stop_pct`, `ext_from_pivot_pct` | TLSW p.224 |

Momentum is the heaviest leg by contract (`w["momentum"] == max(w.values())`).
Row carries `conviction` (sort key) + `conviction_detail` (legs, `lead`,
`suppressed`, `suppress_reason`, `weights`).

**Suppression** — a climax-top distribution (`climax_distribution.is_distribution`,
TTLAC pp.186-188) or an MVP exhaustion (`mvp_exhaustion`, §9 p.199) is a SELL, not
a buy: conviction × `SUPPRESS_MULT (0.15)`, `suppressed: true`. So a climax name
sinks to the bottom of every list regardless of its raw RS.

**Climax-aware ENTER verdict** (the "same logic for buyable OR enter" fix) —
`entry_exit._decide` now consults the climax/distribution gate at **every stage**,
not just Stage 3/4:

- `climax_distribution.is_distribution` → **AVOID** (red) — "sell into strength,
  don't initiate" (TTLAC pp.186-188). A Stage-2 climax (AMAT-class, +37% with 70%
  up days) reads AVOID, never ENTER.
- `distribution_selling` without climax (a churn breakout) → **HOLD_WATCH** (amber)
  — the weaker tell; Watch, not Avoid.

Locked in `test_sepa_contracts.py::test_conviction_weights_locked` +
`::test_climax_distribution_blocks_enter_and_conviction`, behavioral coverage in
`test_sepa_conviction.py` and `test_entry_decision_stage2.py`. **Top Picks**
ranks within tier by `conviction` and excludes `distribution_selling` from the
backfill (`test_top_picks.py`).

---

## 10. Liquidity floor + ADR — LOCKED

`backend/sepa/adr.py`:

- ADR period: 20 bars
- Liquidity gate — ONE floor: **50-day avg $-volume >= $20M**. `liquid: bool` is
  what the gate exposes. `avg_shares` is still computed and reported on the row
  but **no longer decides anything**.
- **CHANGED 2026-09-11 — the share-count leg is deleted.** The rule used to be
  `avg_dollar_vol >= $20M **OR** avg_shares >= 200k`, and the OR made the
  $-volume floor decorative: **925 of 3,738 rows passed on the share leg alone**,
  365 of them under $5, ARAI reading `liquid=True` on **$148,074/day**.
  Ajay asked for OR -> AND; measured first, AND also deleted **53 high-priced
  institutional names** (NVR $6,405/sh on 32k shares, SEB $4,309, FCNCA $2,150,
  WTM, MKL, MTD) — the opposite cohort from the manipulation risk he asked to be
  protected from. Deleting the leg removes the identical 925 thin names and keeps
  all 53. Full write-up + re-runnable script:
  [`docs/trading_safety_floors.md`](trading_safety_floors.md),
  `backend/studies/liq_leg_impact.py`. Pinned by AST in
  `tests/test_safety_floor.py::test_adr_liquidity_has_no_or_leg`.
- A scan with `require_liquidity=True` (default) skips non-liquid names entirely.
- The on-demand analyze path uses `require_liquidity=False` so detail pages
  work for typed-in tickers outside the universe (RYOJ, NOK, etc).

### 10a. Manipulation-safety floors on the ENTRY path — LOCKED (2026-09-11)

`backend/trading/safety_floor.py` — the single source of truth, consulted by
`trading/entries.py::_evaluate`, which is the ONE function every stock lane
(minervini auto-entry, demand-zone, zone-edge, hot-pullback, catalyst, manual)
funnels through on its way to the broker.

| Floor | Value | Behaviour |
|---|---|---|
| `MIN_SHARE_PRICE` | **$2.00** | HARD block, every lane |
| `MIN_CAP_USD` | **$700M** | HARD block when the cap is KNOWN; WARN when unknown |
| `MIN_DOLLAR_VOL` | **$20M/day** | WARN on the entry path (HARD in `sepa/adr`) |
| `THIN_DOLLAR_VOL` | **$5M/day** | WARN, "one whale order moves this" |

Before this, `_evaluate` enforced `price > 0` and nothing else — it had already
filled **SABR at $2.24 on 2026-09-09** (11,043 shares, stopped out −4.46% /
−0.74R). The cap floor equals the S/D board floors and is pinned equal by
`test_cap_floor_agrees_with_the_sd_boards`.

---

## 11. The Massive options migration — explicit non-impact

The $200 Massive plan upgrade only touches what's in `backend/options/**` and
`frontend/src/components/Options*` + `useOptionsPulse.ts`. The migration:

1. Removes the lazy `_massive_options_disabled` flag (no longer needed —
   the new key returns 200, not 401).
2. Removes the yfinance fallback for options chains, since Massive is now
   ~30× faster.
3. Adds new fields to the SOIR row (e.g. greeks aggregates, UOA flag).
4. Drops the 8-second poll loop in `OptionsFlowPanel.tsx` — Massive returns
   synchronously.

**Nothing in §2-§10 changes.** The regression test at
`backend/tests/test_sepa_contracts.py` is run before AND after every options
migration commit to prove nothing leaked. CI gate to be added.

---

## 11b. Derived scanners — Pullback to MA (2026-06-05)

A **derived scanner** reads the latest persisted scan and recomputes a view
from cached bars — it does **not** touch `scanner.py` or the money-path scan.
`dual_momentum.py` was the first; **`pullback_ma.py`** is the second.

- **What:** Stage-2 leaders making a brief, low-volume pullback toward the
  rising 50-day MA (Minervini "tennis ball" re-entry). **Universe: S&P 500
  only** (`UNIVERSE_MODE="sp500"`) — the broad daily scan filtered to index
  members.
- **Gate (book p.79 structural subset):** `last_close > ma50 AND ma50 > ma150
  > ma200 AND last_close > ma200`, then within `+PULLBACK_ZONE_CEILING%` of the
  50-day and retraced `≥ MIN_PULLBACK_PCT` from the 25-day recent high. It is
  intentionally **looser** than `is_candidate` (no RS≥70 / 30%-above-low hard
  gate) so the page surfaces a wider watch tier; full-SEPA names get a `SEPA`
  flag.
- **Columns:** Pullback % (retrace from 25-day high), % from MA50, RS 3M
  (`dual_momentum.return_3m`), Vol Ratio (today ÷ 20-day avg vol; `< 1.0×` =
  contracting, book p.72).
- **Configured constants (LOCKED by `test_pullback_ma_constants_locked`):**
  bands tight `<5` / mid `5–8` / deep `>8`; `VOL_AVG_LOOKBACK=20`;
  `RECENT_HIGH_LOOKBACK=25`; `PULLBACK_ZONE_CEILING=8.0`; `VOL_HEALTHY_MAX=1.0`;
  `UNIVERSE_MODE="sp500"`.
  These are operationalized from the user spec (2026-06-05), **not** invented
  Minervini precision — see `docs/sepa/pullback_ma_methodology.md`.
- **Cron + serve:** `sepa.cli pullback-scan` (weekdays 4:50pm ET, after the
  4:30 fast-scan) writes `latest_pullback.json` to the shared `cheetah-scans`
  volume; `GET /sepa/pullback-ma` serves it, falling back to live `compute()`.
- **Feature:** catalog id `pullback-ma` (`access/store.py`, `CATALOG_VERSION=4`).
- **Contracts:** `backend/tests/test_pullback_ma.py` (behavioral) +
  `test_sepa_contracts.py::test_pullback_ma_constants_locked` /
  `::test_pullback_ma_gate_is_book_structural_subset`.

**Rule for future derived scanners:** if you reuse the scan but recompute a
view, build a sibling module (like these two), keep `scanner.py` untouched,
lock any thresholds with a source-guard, and ship a methodology doc.

---

## 11c. Market Gauge (2026-06-05; Economic block wired to FRED 2026-06-06)

OUR OWN general-market health read — **not** a clone of any paid indicator
(those formulas are undisclosed; we will not reverse-engineer a real-money
signal). Educational, not advice.

- **Output:** 0–100 score + Constructive / Caution / Risk-Off + a Minervini
  exposure band. Renders on `/market-gauge` AND as a top-right nav badge on
  **every** page (`MarketGaugeBadge`).
- **13 pillars (weights sum 100, 6 categories):** Quant = index trend in-gear
  (p.79) 15 + VIX 8 · Trend-tech = distribution 6 + follow-through 4 (p.248) ·
  Breadth 6 · Flow & Liquidity = net $-vol + CMF aggregate 8 · Sentiment =
  options put/call SOIR 6 · Alt-data = insider cluster-buy breadth 4 · **Economic
  (FRED) = yield curve `T10Y3M` 8 + CPI YoY `CPIAUCSL` 9 + unemployment `UNRATE`
  9 + Fed-funds `FEDFUNDS` 8 = 34** · Macro = regime + news 9. All REAL data or
  honestly neutral.
- **Economic block is HEAVY (34/100 — Ajay 2026-06-06):** the macro block now
  outweighs the price-trend block. The 9 non-economic pillars were trimmed
  proportionally (×66/89) to keep the sum at 100; the old weights live in git.
- **Economic data is REAL, from FRED** (free key): `backend/sepa/fred.py` reads
  the four series above, cited by series id, cached in-process 24 h. Key is the
  `FRED_API_KEY` env var (in `backend/.env`, never hardcoded). No key → the four
  pillars degrade to neutral (`"n/a — set FRED_API_KEY"`), never faked. The
  yfinance `^TNX`/`^IRX` proxy (and its ×10/NaN hack) was **replaced** by FRED
  `T10Y3M`.
- **NOT wired (flagged in `config.not_wired`, never faked):** true order-flow /
  dark-pool tape, fear/greed index. (CPI / jobs / Fed-funds / FRED yield are now
  WIRED — no longer in `not_wired`.)
- **Exposure bands** restate Minervini pp.304–305 (scale down in weak tapes,
  pyramid up when in gear, pace re-entry) — educational, NOT advice.
- **Configured (NOT book-cited):** the O'Neil-style distribution/FTD numbers
  (`DIST_TOPPING=5`, `FTD_UP_PCT=1.4`, windows) — we don't hold *How to Make
  Money in Stocks* — AND the FRED economic thresholds (Fed ~2% target, Sahm-rule
  rising unemployment, tightening-vs-easing, curve inversion): the FRED *data* is
  authoritative, the macro *interpretation* is standard-macro, not book-derived.
  All locked by `test_market_gauge_locked`.
- **Code:** `sepa/market_gauge.py` (`compute()` / `get_gauge()`, 5-min cache) +
  `sepa/fred.py` (FRED reader, 24 h cache); `GET /market/gauge`. `scanner.py` and
  the daily scan untouched (Rule #2); no new cron.
- **Contracts:** `backend/tests/test_market_gauge.py` (behavioral, incl. FRED
  pillars + graceful degradation) + `test_sepa_contracts.py::test_market_gauge_locked`.

---

## 11d. Cross Junctions (2026-06-06)

Confluence screen on the Leaderboard — names that are SIMULTANEOUSLY:
1. a **SEPA candidate** (`is_candidate`, trend template + liquidity, p.79),
2. **consistently ranked** (leaderboard `persistence_pct ≥ 50` over `≥ 4` of the
   14-day window's days), and
3. a **Pullback-to-MA** candidate (`pullback_ma._evaluate_row`).

**Universe order (Ajay 2026-06-06):** S&P 500 first; if the S&P set is `< 6`,
broaden the pullback leg to the Russell 1000. Each row tags its `junction_universe`.

- **Junction score** = `0.45·SEPA + 0.30·pullback + 0.25·persistence` (configured,
  locked by `test_cross_junctions_locked`). Sortable by any leg on the FE.
- Returns **full candidate rows** so `SepaCandidateCard` keeps every chip
  (BUY/STRONG_BUY, conviction, whales, volume, VCP tightness…).
- **Code:** `sepa/cross_junctions.py` (`compute` / `get_cross_junctions`, 5-min
  cache); `GET /sepa/cross-junctions`. Derived from the scan + the rank
  leaderboard; `scanner.py` and the daily scan untouched (Rule #2).
- **Contracts:** `backend/tests/test_cross_junctions.py` +
  `test_sepa_contracts.py::test_cross_junctions_locked`.
- **Empty is valid:** when no consistently-ranked leader is currently pulling back
  (extended/cautious tape → leaders are stretched above their MAs), the section is
  empty by design — not a bug.

---

## 11e. Weekly Gauge + next-day outlook + pre-open cron (2026-06-06)

Multi-horizon companion to the daily Market Gauge (§11c). **Reads the regime
across timeframes; does NOT forecast price.**

- **Weekly gauge** (`market_gauge.compute_weekly()`): the SAME Minervini concepts
  on **weekly bars** (SPY/QQQ resampled `W-FRI`). 5 weekly pillars, **weights sum
  100** (separate `config.weekly_weights`): weekly Trend Template 45, weekly
  distribution 20, weekly momentum 15, weekly follow-through 10, macro 10.
- **Weekly MAs are book-grounded, not configured:** Minervini **p.79** gives the
  weekly equivalents in parentheses verbatim — 50-day **(10-wk)**, 150-day
  **(30-wk)**, 200-day **(40-wk)**. The weekly *lookbacks/magnitudes* (8-wk
  distribution window, 4-wk topping, +2.5% weekly FTD, ±8% momentum) ARE configured.
- **Next-day outlook** (`_outlook()`): conditions-based — exposure-band label
  (pp.304–305) + daily/weekly note + a `watch` list of regime-flip triggers
  (distance to the 67/34 cutoffs, distribution nearing topping, absent FTD, VIX
  percentile, daily↔weekly divergence, pre-market gap). Carries the literal phrase
  **"not a prediction of where price closes"** — locked.
- **Implied open = SPY/QQQ ETF pre-market print, NOT futures** (no index-futures
  feed exists). `prices.bulk_snapshot`, freshness-guarded ≤18h; `null` + "not
  wired" when unavailable. Index futures listed in `config.not_wired`.
- **Pre-open cron:** `sepa.cli market-gauge-preopen` — **Mon–Fri 8:32am ET**
  (`backend/crontab`, container TZ America/New_York) → `run_and_persist()` upserts
  Mongo `market_gauge` (`_id:"latest"`). `get_gauge()` prefers the fresh pre-open
  doc (<20h) so the **nav badge shows the morning read all day** (daily score +
  weekly chip + `pre-open HH:MM ET` stamp); `?force=true` recomputes live.
- **Code:** `sepa/market_gauge.py` (+`compute_weekly`/`_outlook`/`_premarket_gap`/
  `run_and_persist`/`load_persisted`), `sepa/cli.py`, `crontab`; FE
  `MarketGauge.tsx` (weekly section + outlook), `MarketGaugeBadge.tsx` (weekly chip
  + stamp), `useMarketGauge.ts`. `scanner.py` untouched (Rule #2).
- **Contracts:** `backend/tests/test_market_gauge.py` (weekly + outlook behavioral)
  + `test_sepa_contracts.py::test_weekly_gauge_locked` (source guard).

---

## 11f. Auto-Pilot risk management — automated, book-faithful exits (2026-06-11)

Standing-order risk management for real-money positions: stop, target, size
and breakeven ratchet are decided **before** entry, then executed by orders
resting at Alpaca. **Source:** Minervini, *Trade Like a Stock Market Wizard*
(2013), Ch.13, printed pp.291–315. Full spec + verbatim page anchors:
`docs/sepa/risk_management_methodology.md`.

**The math lives in exactly one place:** `backend/trading/risk_rules.py` —
PURE (no I/O, no broker, no Mongo), every constant page-cited. The exit
engine (`trading/exit_engine.py`), the entry path (`trading/entries.py`) and
the `/trading/*` router (`trading/api.py`) call into it and never re-derive a
number. Editing `risk_rules.py` is a methodology change: Rule #4 + the §12
sign-off process apply.

### The rules — LOCKED (condensed from the methodology doc)

| Rule | Value | Page |
|---|---|---|
| Initial stop set before entry, executed without hesitation | always | p.295, p.301–302 |
| Stop band — normal / difficult market (default **7%**) | 7–8% / 5–6% | p.311 |
| **Absolute maximum stop — no rule, request or override exceeds it** | **10%** | p.299, p.301 |
| Stop from real trade history (≥ 20 closed trades) | half the average gain, capped at 10% | p.299 |
| Reward:risk floor / stretch | **2:1** / 3:1 | p.301 |
| Profit-taking band — normal / difficult | 15–20% / 10–12% | p.311 |
| Stop → breakeven | price ≥ entry + **3×** initial risk | p.308 |
| Stops never widen; difficult regime only tightens | — | p.308–309 |
| Position count / position size | max **5** / **25%** of equity | p.312 |
| Losing-streak governor | size ×0.5 after 3 consecutive stop-outs, ×0.25 after 6; a winner steps back up | p.304 |
| Never average down | adds allowed only above average cost | p.304–305, p.308 |
| Earnings shield | entry refused ≤ 7 days to the report unless explicitly overridden | pp.296–297 (disaster-plan logic) |

### Engine safety invariants — LOCKED

1. **The engine never self-buys.** Every entry is user-confirmed via
   `POST /trading/enter`; the reconciler only protects and exits what is
   already held.
2. **Stops and targets rest AT the broker** (Alpaca GTC stop / bracket
   legs), never only in this process — a dead Mac cannot miss a stop.
3. **Armed gate.** `armed` defaults to **false**. Disarmed, the engine
   places NOTHING anywhere (entries, stops, ratchets, flattens) — it writes
   what it *would* have done to `trade_ledger` as `dry_run: true` rows.
4. **The 10% cap is absolute** (`ABS_MAX_STOP_PCT = 10.0`): it clamps user
   requests, the half-average-gain stop, every path. Difficult regime can
   only tighten (≤ 6%), never widen.
5. **Paper vs live comes from env** (`ALPACA_PAPER`, default paper); every
   ledger row carries its page cite.

- **API:** `GET /trading/status` · `POST /trading/arm` · `GET /trading/preview`
  (pure math, NO order, `blocked[]` reasons) · `POST /trading/enter` ·
  `POST /trading/flatten/{symbol}` · `POST /trading/flatten-all?confirm=yes` ·
  `GET /trading/ledger`.
- **Mongo:** `trading_config` (single doc `_id:"config"`: `armed` default
  false, `consecutive_losses`, `processed_order_ids`); `trade_ledger` rows
  `{ts, kind, symbol, detail, dry_run, cite}`.
- **Contracts:** `backend/tests/test_risk_rules.py` (behavioral — the p.308
  worked example exact, cap/band/target/sizing sweeps),
  `backend/tests/test_trading_engine.py` (fake-broker engine behavior: armed
  gate, adopt-and-protect, breakeven ratchet, entry refusals),
  `backend/tests/test_trading_contracts.py` (source-guard on the constants +
  page cites; functional 10%-cap and 2:1 sweeps). All host-runnable
  (stdlib-only): `make contracts-trading`, chained into `make contracts`.
- **Known issue (skip-marked BUG-REPORT in test_risk_rules.py):** cent
  rounding can collapse a sub-dollar stop onto the entry price
  (`initial_stop(0.37, requested_pct=1)` → stop 0.37 == entry). No exposure
  in practice (the liquidity floor keeps sub-dollar names out); fix needs
  sign-off per Rule #4.

### 11f-bis. Auto-Entry funnel (2026-06-12; RS floor + scan trust 2026-07-12)

Invariant 1 above was superseded on 2026-06-12 by **auto-entry**
(`trading/auto_entry.py`, full spec `docs/sepa/auto_entry_methodology.md`):
the engine may buy Ajay's own SEPA picks, but ONLY through
`entries.enter()` (armed gate, sizing, never-average-down and the earnings
shield all re-apply; contract-tested no-direct-broker-order invariant).

Funnel — LOCKED (`test_trading_contracts.py` engine-params block):

| Gate | Value | Provenance |
|---|---|---|
| `is_buyable` scan rows only | — | Trend Template p.79 + Stage 2 + pivot + volume breakout + ≤3% extension (p.224) |
| Score floor | `AUTO_MIN_SCORE = 85` (`auto_min_score` override) | owner rule 2026-07-09, failure autopsy |
| **RS floor** | `AUTO_MIN_RS = 80`, missing `rs_rank` fails closed (`auto_min_rs` override) | **p.79 criterion 8: floor 70, "preferably in the 80s or 90s"** — engine floor sits at the preferred band (owner sign-off 2026-07-12; winners RS 87+, 3 of 4 losers ≤ 82) |
| **Scan trust** | fresh (today or prev trading day) AND `universe_size ≥ MIN_RS_UNIVERSE = 500` | owner rule 2026-07-12 — `rs_rank` is universe-relative; small/stale scans sit out (`untrusted_scan`) |
| Volume gate | actual ≥ 1.5× avg50 anytime; projection trusted only after 60 min | TLSW p.229 |
| Timing | first pivot-clear in first half of session, else close-confirm next morning | owner rule (hybrid trigger) |
| **Leaky pivot** | ≥2 failed pokes above the pivot in last 10 bars (latest ≤5 ago) → intraday path suppressed; close-confirm exempt; missing bars fail OPEN | **Minervini X 2026 "pivot leakage"** (owner numbers, 2026-07-12) |
| **Progressive exposure** | ALL entries pilot-sized 0.5× until last 5 closed trades net positive; `min()`-composes with p.304 streak in `risk_rules.position_size`; cfg `progressive_exposure` | **TLSW pp.307-308 pilot buys** + Minervini X "last 4 or 5 stocks" (2026-07-12) |
| **Pyramid adds** | held name buyable again at a pivot ABOVE avg cost → same trigger gates → `entries.enter(top_up=True)` completes to full size, never past the p.312 ceiling; own slot, consumes daily cap; ledger `auto_pyramid`; cfg `pyramiding` | **TTLAC §3 "Add and Reduce" + §5 scale-up; TLSW pp.307-308** (2026-07-12; §3 constant-$-risk stop raise deferred) |

`GET /trading/status → auto_entry.rules` serves this table as data
(`rules_list()`); the Trading-page ⓘ panel renders it verbatim so the UI
cannot drift from the code. Also fixed 2026-07-12: `get_config()`'s
whitelist silently stripped `auto_min_score`/`auto_min_rs` — overrides now
pass through (regression-locked).

---

## 11g. Racing to R1/R2 board (2026-06-12)

`backend/sepa/racing.py`, `GET /sepa/racing` — Leaderboard + Portfolio
section tracking qualifier names that broke their PIVOT and now sit between
the pivot and R2 ("I may have missed the pivot but I think these are good
stocks to get into" — Ajay 2026-06-12).

- **Display-only.** Feeds NO score, changes NO gate, and the Auto-Pilot
  does NOT trade off it. The book buys near the pivot (TLSW pp.198-203);
  rows past the buy range are shown honestly as chases, not entries.
- **R ladder REUSES the position_lens convention** (`risk = entry - stop`,
  `backend/sepa/position_lens.py:188`) — for a setup row:
  `risk = pivot - setup_stop`, `R1 = pivot + 1*risk`, `R2 = pivot + 2*risk`.
  No new R math was invented.
- **Buy-range cap MIRRORS the scanner's own gate**:
  `racing.RACING_BUY_RANGE_PCT = 3.0` == `scanner.BUYABLE_MAX_EXT_PCT`
  (`backend/sepa/scanner.py:140`). One number, two modules — cross-locked
  in `tests/test_sepa_contracts.py::test_racing_board_locked` so neither
  can drift alone.
- Inclusion: `qualifier`/`is_candidate` truthy + valid setup
  (`pivot > 0`, `stop > 0`, `stop < pivot`) + live strictly past pivot and
  strictly below R2. Leg = `to_r1` below R1, else `to_r2`.
- Inputs: one `scanner.load_latest()` + ONE `prices.bulk_live_prices()`
  call; projected RelVol via `live_gate` for at most 30 shown rows, each
  failure-isolated. 60s in-process cache; every value NaN-guarded.
- Behavioral tests: `backend/tests/test_racing.py` (leg boundaries, ladder
  math, +3.0% inclusivity, clamping, NaN safety, sort, cache TTL).

---

## 13. Hold/sell verdict — stop anchored to entry (2026-06-22)

`position_lens._resolve_stop(entry, plan_stop, user_stop)` sets the stop the
hold/sell verdict (PositionSignal → `/sepa/position-lens`) measures against. The
protective stop is **anchored to your ENTRY** and only ever **raised**, never
widened on a loser (Minervini **pp.295, 308-309, 311**):

- `user_stop` → honored (the holder's explicit line), source `user`.
- else if `plan_stop > entry × 0.93` (a winner whose trail rose above the entry
  stop) → the trail, source `trade_plan_trail`.
- else → `entry × 0.93` (the 7% floor), source `entry_7pct`.

i.e. the auto stop = **max(entry 7% stop, trade-plan stop)** — never looser than
7% from entry. The `minervini_7pct` row field always carries `entry × 0.93`.

**Bug fixed:** the old code used `plan_stop` alone (≈7% below the *current* price),
so for an underwater holder a **breached entry stop hid behind a HOLD** (ARM: entry
$445.43 → stop $414.25 breached at $404.69, but the displayed stop was $382.39).
The verdict stays **deterministic + auditable** — the brain writes the explanation,
never the verdict. Locked: `tests/test_position_lens_stop.py` +
`tests/test_sepa_contracts.py::test_position_lens_stop_anchored_to_entry`.

---

## 12. How to extend this doc safely

### The hard rule (added 2026-05-25 after the RFC 001 lesson)

**SEPA's core formula is locked. Never change `SCORE_WEIGHTS`, the 8 trend
template gates, the VCP rules, the stage classifier, the rating tier
thresholds, or the `is_candidate` gate without explicit user sign-off
*before* any code is written.**

This rule exists because Ajay traded real positions against the v1.0
SEPA formula in early 2026 and any silent drift in the math directly
affects his live decisions. The trade-off "we'll backtest and revert if
bad" is unacceptable because the backtest fires AFTER candidate ratings
have already shifted on a live deploy.

**Operational consequence**: any agent or contributor who's tempted to
"upgrade" SEPA — even with a backtest showing the new weights are
"better" — must instead build a **SEPA v2 page** (separate route,
separate score table, separate UI) where the new formula runs in
parallel without affecting the v1 list. The user evaluates v2 over
weeks/months of live observation, then decides whether to promote v2
to default — never the other way around.

### What's safe to change (no RFC required)

* **Data source swaps**: e.g. yfinance → Massive for the same input fields.
  The output values must agree within rounding tolerance, validated by
  the same regression test. Example: 2026-05-24 CANSLIM swap from
  yfinance to Massive financials (`backend/sepa/canslim.py`). Same
  `passed: X/3` output, same component weight, just faster + more
  reliable input. **2026-09-30: Massive vX financials → v1 fundamentals**
  (`backend/sepa/massive_fundamentals.py`; vX sunsets 2026-10-09). Same
  formulas, same thresholds, same output shape. Values agree on unaffected
  names (AAPL, MU, HRMY, PLTR identical); they differ where vX was
  DEFECTIVE — mixed pre/post-split EPS bases (SMCI A −0.55 → 49.99 now
  passes; NVDA, AVGO, CMG, WMT, CRWD), recycled-ticker history (RKT carried
  Rock-Tenn), omitted quarters (CRWV, ORCL, ASO) and garbage derived-Q4 share
  counts. Every moved number and its cause:
  `docs/sepa/massive_fundamentals_v1.md` § "Old vs new".
  **2026-10-08: the revenue line follows v1's statement template** (semantic
  change 7): a financial-template row (banks, brokers, card lenders — no
  `interest_expense` / `research_development` key) reads revenue −
  cost_of_revenue = the 10-Q's total net revenue (BAC Q2-2026
  31,558 M, not v1's gross 49,393 M); every other row keeps v1 `revenue`; 8 CIK
  picks (C adds other income) + a 39-name hold ledger (shown `*` on 🛡️;
  critic round 2 2026-10-08: no other income in the rule, CACC pick, BDC/CBSH holds). Same formulas, same
  thresholds (sales 5 / 25 / 100 locked); filing-correct input moves 13 held
  banks fail → pass on the Bonde pillar (MEASURED dry run). Contract:
  `test_revenue_line_contract_2026_10_08`; record
  `docs/sepa/revenue_lines_2026_10_08.md`.
* **Adding optional new fields** to `CandidateRow` that the formula
  doesn't read. Frontend can surface them as chips, but the SCORE
  calculation must not change.
* **UI/display changes** (chip styling, tooltips, drill-in modals) —
  pure presentation, no scoring impact.

### What requires explicit sign-off + SEPA v2 path

* Changing `SCORE_WEIGHTS` values
* Changing rating tier thresholds (85/70/60/40)
* Changing the `is_candidate` gate logic
* Adding a new score component (even at small weight)
* Changing VCP detection thresholds (contraction count, depth, pivot quality)
* Changing trend template (adding a 9th gate, modifying the 8 existing)
* Changing the Stage classifier decision tree
* Changing the base count rules

For any item in the second list, the workflow is:

1. **Propose**: agent writes RFC in `docs/rfcs/NNN-*.md` describing the
   change, but explicitly recommends building it as a SEPA v2 page first.
2. **Confirm scope**: user confirms whether to (a) implement on SEPA v2
   only, (b) reject entirely, or (c) [rare] promote directly to v1 with
   full backtest + version bump.
3. **Build SEPA v2 page**: new route (e.g. `/sepa-v2`), new score
   computation in `backend/sepa/scanner_v2.py` (or behind a flag), new
   regression test snapshot. v1 SEPA stays untouched.
4. **Live observe**: user runs both side-by-side for N weeks.
5. **Decide**: only after observation does the user authorize promoting
   v2 to v1.

Adding a NEW optional field (e.g. new categorical metadata) does NOT require
the RFC — it's additive and won't break existing readers. Just document it
in §3 under "Optional but commonly-present fields".

Removing or renaming a field IS a breaking change. RFC required.

## 12. Analysis-tab composite Cheetah Verdict (2026-06-16)

The SEPA detail page **Analysis** tab leads with the **Cheetah Verdict** — a
composite **BUY / WATCH / AVOID** timing call (shown as "🐆 Cheetah Verdict:
…") combining **Minervini SEPA** (Trend Template + pivot
breakout) and **Pradeep Bonde / Stockbee** (Episodic Pivot, 4% breakout,
momentum burst, group leadership, and the anti-thesis **sell** signals).

- This is a **frontend-only synthesis** over fields the scan payload already
  carries (`trend.checks`, `rs_rank`, `volume.*`, `day_change_pct`,
  `stage.dist_200_pct`, `dual_momentum.*`, `sell_signals.*`,
  `group_rs_rank`/`group_leader`). No backend field is added or changed; no
  scanner gate is affected. The composite verdict is **not** a scanner
  qualifier — `is_candidate` / `is_buyable` (§5a/§5b) are untouched.
- Logic LOCKED in `frontend/src/lib/cheetahVerdict.ts` (`computeCheetahVerdict`),
  unit-tested in `cheetahVerdict.test.ts` (incl. the edge case: Minervini passes
  but a Bonde sell signal fires → must NOT be BUY). Thresholds + cites in
  `docs/sepa/cheetah_verdict_methodology.md`.
- Composition rule: an anti-thesis from **either** framework (broken trend or a
  Bonde hard sell) forces AVOID; BUY requires **both** legs to confirm.
- The pre-existing backend `buy_verdict` (Minervini buyable qualifier p.79 +
  Bonde *sales* test) is retained beneath the composite as the **fundamental
  gate** detail.

## 14. Pattern verdict layer — shooting-star reporting gate + ledger comparability (2026-07-10)

Forward-ledger audit of `pattern_observations` (2026-06-10 → 2026-07-09,
n=1,194 docs; full findings in `docs/scalping_methodology.md` → "Forward-ledger
audit 2026-07-10"). Both sources re-verified verbatim against thepatternsite.com
on 2026-07-10 (cup.html, ShootingStar.html). INFORMATIONAL layer — nothing here
feeds `is_candidate`/`is_buyable` or the deterministic engine.

- **Shooting star reporting gate** (`patterns/candles_daily.py`): the
  `bearish_warning` read fires ONLY when the close sits within the lowest
  third of the trailing yearly high-low range (`YEARLY_BARS=252`,
  `YEARLY_MIN_BARS=200`, `YEARLY_LOW_FRAC=1/3`), per Bulkowski's own bucket
  ("near random" 59% overall, rank 55/103; earns its keep "within a third of
  the yearly low"). Our ledger without the gate: 34.7% direction-hit, n=326 =
  the qualifier universe's unconditional 5-bar down-rate. Guards:
  `test_candles_daily.py::test_shooting_star_high_in_yearly_range_is_silent`
  (the regression), `::test_shooting_star_fires_near_yearly_low`,
  `::test_yearly_low_gate_constants_locked`.
- **Bearish engulfing is deliberately UNgated** — it measured a real edge in
  the same hostile universe (62.4%, n=237; his rank 5/103). Guard:
  `::test_bearish_engulfing_near_highs_still_fires`.
- **Cup-with-handle detector formulas UNCHANGED** (geometry faithful to
  cup.html; forming→confirm 61%, 51/83). Its 35.3% target-before-stop (n=17)
  is bracket geometry (median stop 9.4% from entry vs ~20.7% for double/triple
  bottom) + the page's own disclosed lesson ("47% … dropped substantially
  within two months"; throwback 62%) — carried verbatim on every CWH record as
  `stat` (`CWH_POST_BREAKOUT_STAT` in `patterns/detector.py`) and surfaced in
  the SEPA chip tooltip. Guards: `test_patterns.py::test_cup_with_handle_confirmed`,
  `::test_cited_constants_locked`, `SepaPatternChip.test.tsx`.
- **Accuracy comparability** (`patterns/history.py::accuracy()`): confirmed
  rows now report `median_target_dist_pct`, `median_stop_dist_pct`,
  `expectancy_pct` (gross avg win% − avg loss% per DECIDED trade, no costs)
  and `conventions.bracket_note`. Contract: `target_before_stop_pct` must
  never be compared across patterns without the distances — a driftless random
  walk scores ~42% on the cup's bracket vs ~64% on the double bottom's. Guard:
  `test_pattern_history.py::test_accuracy_aggregates`.
- **Explicitly deferred (Rule #1):** O'Neil prior-uptrend (≥30%) and
  breakout-volume gates on the cup await the HTMMIS source PDF — Bulkowski
  himself downplays prior rise ("I don't pay much attention to this
  guideline", cup.html). Any change to CWH stop/target conventions is a
  trade-plan decision — Ajay's call.

### 14a. Time-to-resolution (2026-08-26)

`patterns/history.py::_grade_pattern` stamps `bars_to_resolution` on newly
graded confirmed observations: the 1-based bar count from entry (the flag-day
close) to the first target/stop touch, null when the 21-bar window expired
with neither. It duplicates the grader's original `bars_to_outcome` under the
explicit name the accuracy API aggregates. `accuracy()` confirmed rows add
`median_bars_to_target` / `median_bars_to_stop` plus `conventions.bars_note`.

- **Append-only contract holds:** historical graded docs are NEVER rewritten
  or re-graded. The medians read a doc's own grading-time `bars_to_outcome`
  as a fallback (all 251 live resolved confirmed docs carried it as of
  2026-08-26, verified in Mongo); docs with neither field are skipped and the
  medians degrade to null — the API tolerates absence everywhere.
- **Comparability caveat inherited:** the medians race each pattern's OWN
  bracket (§14) — a nearer target resolves in fewer bars by construction, so
  the medians are never compared across patterns raw, and small n means noisy
  medians. Said out loud in `conventions.bars_note`.
- Guards: `test_pattern_history.py::test_grade_confirmed_bars_to_resolution_target_bar_3`,
  `::test_grade_confirmed_bars_to_resolution_stop_bar_2`,
  `::test_grade_confirmed_neither_has_null_bars_to_resolution` (negative),
  `::test_accuracy_median_bars_mixes_new_and_legacy_docs`, and the absence
  tolerance asserts in `::test_accuracy_aggregates`.

---

## Chart Maps — "Strong VCP" study board (2026-08-16)

Ajay flagged AVGO on this board: *"our SEPA VCP has a problem.. We are not
differentiating between Institution selling vs not selling.. Its not stage 2
now."* The original filter asked only two questions — setup type is `VCP` and
`vcp.tightness >= 70` — and AVGO passed both on tightness 85 while failing
almost every other criterion (`is_candidate` False, RS 43, base #6
`is_avoid_stage`, up/down volume 0.91, 11 down days vs 10 up on above-average
volume). Of 265 names passing the old filter, only **17** survive the corrected
gates: 209 failed the trend template, 23 were late-stage bases, 11 were not
Stage 2, 5 were distributing.

**Contract** (`chart_maps/board.py::strong_vcp_reject`, returns the reason or
`None`):

1. `entry_setup.type == "VCP"` and `vcp.tightness >= STRONG_TIGHTNESS` (70) —
   contractions "correct less and less … on successively lower volume", TTLAC
   §6 (ebook p.110); dry-up TLSW p.226.
2. `is_candidate` — the Trend Template comes FIRST, TLSW p.34 (template p.79).
3. `rs_rank >= MIN_RS_RANK` (70) — "no less than 70, but preferably in the 90s",
   TTLAC §6 (ebook p.106) crit. 7; TLSW p.79. Carried separately so a rejection
   can NAME it.
4. `stage.stage == 2` — Stage 2 is accumulation, Stage 3 is distribution
   (TLSW p.66; TTLAC §6 ebook p.104). Institutions selling IS Stage 3.
5. `not base_count.is_avoid_stage / is_late_stage` — "by the time a fourth or
   fifth base occurs … abrupt base failures", TLSW p.81.
6. `volume.up_down_vol_ratio >= MIN_UP_DOWN_VOL_RATIO` (1.0) AND
   `dn_days_on_avg_vol <= up_days_on_avg_vol` AND not `distributing` —
   TLSW p.71-72 verbatim. Checked DIRECTLY because `accumulation_strength`
   only reads "distributing" at ratio <= 0.70, so AVGO's 0.91 said "neutral".

Guards: `test_sepa_contracts.py::test_chart_maps_vcp_gate_constants_locked`,
`::test_chart_maps_vcp_enforces_every_book_gate`,
`::test_chart_maps_vcp_gates_are_documented`. Regression:
`test_chart_maps.py::test_REGRESSION_the_exact_AVGO_row_is_rejected`.
Methodology: `docs/sepa/chart_maps_vcp_gates.md`.

**Open, NOT changed:** `sepa/stage.py` downgrades Stage 2 → 3 only on
`accumulation_strength == "distributing"` or `cmf_signal == "outflow"`, so AVGO
stays Stage 2 despite failing p.71-72's own up-days-vs-down-days test. Adding
`dn_days_on_avg_vol > up_days_on_avg_vol` to that downgrade would align it with
the book — but `stage.py` feeds Auto-Pilot's entry gate, so it changes what the
engine buys with real money. Ajay's call, not a side effect.

## 15. Market-cap coverage — the shares cache is a gate input (2026-09-11)

`sepa/volume_movers.py`'s `shares_cache` started as a **display** cache (Volume
Movers turnover, 2026-06-15) and its own docstring still says "DISPLAY-ONLY:
never feeds the scanner score." That is true of the *score*. It stopped being
true of the **universe**: since 2026-09-03, `supply_demand.zone_store.big_cap_universe`
reads `market_cap` out of this cache to decide which names get bands at all.

A display cache may be sparse. A gate input may not.

**Measured 2026-09-11**: 710 of 2,651 full-universe names (26.8%) had no usable
`market_cap` — 671 with no row, 39 with `market_cap: None`. 331 of them traded
over $50M/day. MU ($37.0B/day), TSM, LLY, SHOP, APH, AZO, CVNA, TGT, TEAM,
TTWO, SAP, ALNY, UAL, DVN and CAH had **zero** `zone_store` docs, therefore no
bands, no `demand_alert`, no `zone_bounce_alert`, no `supply_break_alert` and no
`zone_edge_entry` paper lane.

Two causes: `shares_for()` is lazy (it fetches only what a card render happens
to ask for, and nothing warmed the scan universe), and a partial row — shares
back, no `marketCap` — was honored for the full 7-day TTL.

**Fixed by coverage, not by loosening.** `sepa/cap_warm.py` warms the universe
weekly (Saturdays 08:10 ET) and derives a cap from shares (or float) × our own
cached last close when the provider reports none, tagged `cap_source`. A
float-derived cap understates, which is the safe direction against a `>= floor`
gate: it can under-admit, never over-admit.

That bound is **one-directional and enforced**: a float-derived cap is written
only when it CLEARS the floor. `trading/safety_floor.cap_block` (same day) HARD
-blocks an entry on a known sub-floor cap while an unknown cap only warns, so a
too-low estimate would refuse a buy the lanes should have been allowed to take.
`shares_outstanding x close` is the cap by definition and is written either way.

### Locked

* `MIN_CAP_USD = 700_000_000.0` in all six S/D modules — unchanged.
  `tests/test_cap_floor.py` pins them equal.
* `big_cap_universe`'s fail-closed comparison — unchanged, and its **source
  text** is now pinned by
  `test_supply_demand_contracts.py::test_big_cap_universe_still_fails_closed_on_an_unknown_cap`
  so that coverage work can never quietly become gate work.
* A reported cap is never overwritten by a derived one.
* Both writers of the row (`shares_for`, `cap_warm`) go through the same
  `cap_fields()` helper — otherwise the lazy one wins by recency and re-blinds
  a name the warm just fixed.

### Safe to change without sign-off

Warm cadence, batch size, worker count and budget — throttling knobs, no effect
on which names qualify.

### Requires sign-off

Anything touching `MIN_CAP_USD`, the fail-closed comparison, or the preference
order `reported > shares > float`. Admitting on a cap derived from something
that can *overstate* would be a genuine loosening of the floor and needs Ajay's
call, not a refactor.

Methodology: `docs/supply_demand/cap_coverage.md`.
Guards: `tests/test_cap_warm.py` (24 tests, both regressions mutation-verified),
`tests/test_supply_demand_contracts.py` (3 source guards), `tests/test_cap_floor.py`.

## 16. SEPA Short Term view — filters, deals, API (2026-12-24)

A research view beside the strict 8/8 list. It never changes the strict list, the live Cheat / High Tight Flag
tabs or their regime gate, A+ gates, the scanner, trades, the broker or pushes
(`tests/test_sst_live_unchanged.py`).

2026-12-24 refix: the protected-file check (#2) diffs the fixed range `35ff3adb..74961ad1` (the SEPA Short Term
build), not `35ff3adb..working tree`. The open-ended form went red for good once any later slice touched
`trading/` or `chart_maps/`, and then hid a real change. Later work on protected files is guarded by its own tests.

### Locked

* Eligibility (`sepa/short_term/filters.cap`, no switch) is apart from visibility (`filters.apply`, the switches).
  A cap only moves a row down. No switch makes a capped name Ready or Buy-ready.
* Never Ready / Buy-ready: a confirmed, contested or suspect cash deal; a tripwire hit on an unchecked name; a stop
  more than `SST-F6.stop_max_pct` (10%) from the entry; no stop below the pivot; a market in correction (sections
  1–3 cap at Watch, `state_uncapped` kept).
* Unknown is never a fail: unknown RS, liquidity, market state or 200-day direction is shown and tagged.
* A deal is invisible before its SEC acceptance time; an `as_of` build sees no later bar or filing.
* An empty price read is an error, never "0 names". NaN never reaches a reply.
* The view writes nothing: no Mongo, no file, no network except the regime read the live tabs already make.
* Signed-out requests get 401.

### Safe to change without sign-off

Ranking ties, words, the memo TTL (it follows `chart_maps.fallen_tab`).

### Requires sign-off

Any number in `sepa/short_term/rules.py` (most are UNMEASURED), a switch default, a deal status, and anything that
lets a capped row become eligible.

Methodology: `docs/sepa/short_term_view.md`, `docs/sepa/short_term_rules.md`.
Guards: `tests/test_sst_api.py`, `tests/test_sst_core.py`, `tests/test_sst_live_unchanged.py`.
