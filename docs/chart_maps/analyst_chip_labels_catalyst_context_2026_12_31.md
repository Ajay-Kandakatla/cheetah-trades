# Analyst chip labels + catalyst context (2026-12-31)

Ajay: "on /sepa/CRML?tab=supply the header chip '🔭 Bullish · target not copied' is analyst consensus ... while daily chart
trend reads leaning bearish and entry verdict WAIT ... Make every analyst chip explicitly say Analyst: bullish (or respective
rating), visually distinguish technical direction with timeframe, entry verdict and hypothetical room from actual catalyst
context. Do not change any scores, gates or trading behavior. ... Catalyst panel should show dated sourced company and sector
catalysts separately, distinguish confirmed event from proposal/rumor, no auto bullish override. ... missing news must not mean
no catalyst."

Words and layout only. No score, gate, threshold, alert, scan, cron, broker or order path changed.

## What changed

| Piece | Where | Change |
|---|---|---|
| 🔭 analyst chip (every board) | `backend/sepa/analyst_targets.py` `chip()` | Leads with `🔭 Analyst:`; the full form adds the rating month `(YYYY-MM)`, `(YYYY-MM, old)` past `RATING_OLD_DAYS`, `(month ?)` when none. Unknown rating = `Analyst: rating ?`. No data = `Analyst: no data on file`. The hover opens with "Analyst opinion (broker consensus). Not the chart trend, not an entry verdict". State, tone, band and numbers are unchanged. Compact budget 32 → 44 characters (`COMPACT_MAX_CHARS`); the chip wraps on whole words. |
| 📊 estimate chip (SEPA cards) | `AnalystPulseChip.tsx` | `📊 Est` → `📊 Analyst est`; `⚠ PT↑` → `⚠ Analyst PT↑`. Labels only. |
| Supply / Support head | `SupportLevels.tsx`, `lib/supportReadChips.ts` | Four tagged groups: **Analyst opinion** · **Technical** (`▼ Daily trend: leaning bearish`, the served `trend_read` + `timeframe_bar_label`) · **Entry · hypothetical room** (served verdict + mood with its frame, 🎯, 🧨) · **Catalyst context**. The trend sentence now names its frame. |
| 📌 catalyst panel | `lib/curatedCatalysts.ts`, `CatalystContext.tsx`, SEPA Catalyst tab | Company and Sector sections apart; each row dated, sourced (link, published day, day read) and marked ✅ Confirmed event / 📝 Proposal · not final / 💬 Rumor · unconfirmed. One muted tone. Empty = "no catalyst on file (coverage is limited)". The explanation is in the ⓘ fold. |
| 🔍 political row, CRML | `backend/political/disclosures.json` (+ generated TS / JSON) | 92.5% → 100% of Tanbreez, with source and date. Category and `govtStake` unchanged (`inferred`, none). |

## Adding a catalyst row

Edit `frontend/src/lib/curatedCatalysts.ts`. Read the primary source first; copy its date and URL; set `readOn` to the day you
read it. Status follows the source: signed / completed = `confirmed`; letter of intent, request, plan = `proposal`; an
unattributed "reportedly" = `rumor`. Never write a direction word (the test refuses bullish / bearish / buy / sell).

## Sources read 2026-12-31

| Row | Source | Published |
|---|---|---|
| Velta acquisition (binding) + divestment LOI (non-binding) | criticalmetalscorp.com release | 2026-12-21 |
| Tanbreez pilot plant / lab | criticalmetalscorp.com release | 2026-12-04 |
| 100% of Tanbreez after the European Lithium merger (completed 2026-11-05) | criticalmetalscorp.com release | 2026-11-11 |
| Thailand asked Myanmar to suspend 33 mine sites; nothing agreed | Reuters, carried by Kitco | 2026-12-29 |
| Talk of China export curbs; no official restriction | Stocktwits news, no original source named | 2026-12-30 |

Not verified, so left out: the Reuters original (fetch refused; the Kitco copy was read), the date of Thailand's mining-chemical
export ban, "Myanmar agreed to review" (one secondary source only), and any SEC filing for the Velta terms (issuer release only).

## Tests

- `backend/tests/test_analyst_chip_labels_2026_12_31.py` — every state leads with "Analyst:", each rating copied with its month;
  negatives: unknown rating, stale rating, no month, no data, tone never raised.
- `frontend/src/lib/curatedCatalysts.test.ts`, `supportReadChips.test.ts`, `components/CatalystContext.test.tsx`.
