# 🎓 Stock Fessor — the observation lane (2026-12-24)

Ajay, 2026-12-24: *"Stock Fessor's missing cron means no coverage, not no edge. Enable only in an
isolated observation lane after calendar fixes; leave execution disabled."*

**Observing since {install date}. No sessions recorded before that.** The 2026-12-14 study found no
edge; that is a separate finding from this missing coverage, and the two are not merged here.

## State found (2026-12-24)

- The three job lines are in the repo `backend/crontab` (byte-identical, pinned by
  `tests/test_stockfessor_integration.py`). The **live** host crontab has none of them, so the lane has
  recorded nothing.
- `rules.SF_PUSH_MODE = "shadow"`. The package imports no push or trading module, and nothing under
  `backend/trading/` (or `push/subs.py`) names it.

## What "observation only" means

| | |
|---|---|
| Writes | its own four collections: `stockfessor_runners`, `stockfessor_days`, `stockfessor_pass`, `stockfessor_state` (lease). Nothing else |
| Never | push, order, Auto-Pilot lane, Watch seat, Gajjala doc |
| Cadence | list at 21:10 ET with a 04:02 catch-up; pass every 5 minutes 04:03–16:05; at most 24 names a pass |
| Off switch | `rules.SF_ENABLED`, or env `STOCKFESSOR_ENABLED=0` |

**One leak closed.** The `--cron` pass read minutes through `daytrading.data.load_intraday`, which
stores completed days in the SHARED 1-minute cache during the 🏁 grading catch-up. The `--cron`
branch now uses `run._observe_deps()`, whose minute reader is the existing read-only `_dry_minutes`
(cache read, else one Massive fetch, nothing stored). No other pass change.

## Calendar (after the half-day fix)

- Mon 12-28's day 1 is the 12-24 half day; 12-25 reads `closed`; a half-day walk fills by 13:00
  (`gajjala/ledger.fill_window`). The list built from a half day sees a short session, so the
  1,000,000-share floor admits fewer names.
- The Friday 21:10 nightly builds Friday; the Monday 04:02 catch-up builds Friday too.

## The crontab

- Repo `backend/crontab`: the three lines unchanged, his sentence added as a comment above them, and
  under the 15:45 reminder `45 12 * * 1-5 … market_hours.reminder close-early` (half days only; his call).
- **Never copy the repo crontab over the live one.** Comparing job lines only, that would also remove
  the daily 05:15 overnight-movers job, turn on `overnight.push`, and drop `--no-links` from overnight
  news (StockTwits requests).
- The host change is an ADDITIVE patch built against the 1,265-line host file read 2026-12-24: the
  three lines after `chart_maps.gajjala.nightly`, and the 12:45 line as a separate hunk he can drop.
  `patch --dry-run` passed on a copy, both whole and Stock-Fessor-only. The patch is kept in the repo
  at `backend/tests/fixtures/stockfessor/host_crontab_2026_12_24.patch` (moved 2026-12-24 out of the
  session scratchpad, byte-identical, so its test always runs).

## Install — HIS step, after the deploy that carries the half-day fix and this lane

Re-check the live file still matches the snapshot, apply the patch in place (the file is
bind-mounted, so keep the same inode), then restart the cron container. Installed before Mon 12-28
04:02 ET, the catch-up builds the 12-24 list.

## Visible effect

Names it qualifies get the "🎓 Stock Fessor" label on A+ cards and rows, owner only (his ask
2026-12-13, "Everywhere"). It never seats, sorts or gates. Keeping the labels while observing is his call.

## Rollback

Remove the three host lines; the lane stops. No stored data changes shape.

Tests: `backend/tests/test_stockfessor_observation_2026_12_24.py`.
