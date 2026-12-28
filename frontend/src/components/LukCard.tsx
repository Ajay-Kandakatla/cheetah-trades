/* LukCard — one 🥇 Luk's setup card (2026-11-01, luk spec §3.10 / §3.13).
 *
 * <PatternChart> draws the served 5-minute bars with the served hourly-frame curves the way GajjalaBoard.tsx draws a
 * 🚩 tile (lukChartTile maps the served bars5 / curves5 / vol_avg5 onto the house CmTile keys — structural only), then
 * the served state label, the frame, the trigger / stop / R texts, the listed reason, every criterion ✓ / ✗ / · with
 * its served value and need, and the served chips (wrapping — 📱 430 px: the card is min-width: 0 and every chip
 * wraps). A `listed` card keeps its trigger / stop / R: listed is a rule saying "not A+", never a hidden plan. Every
 * word and number is SERVED; this file types none.
 *
 * 2026-11-01 — the house chips (🚀 growth, 🩳 short interest, 🧨 explosive, 🎯 enterable) are mounted by LukBoard
 * (one page-level bounce-room POST feeds the 🧨 / 🎯 reads) and handed in as `houseChips`; this card only PLACES
 * them: above the chart (PatternChart is told to skip its own copies via outerChips, so a card never shows a chip
 * twice) or in the head when there are no bars. 2026-12-27: + the 🔭 analyst chip, the same way (context only).
 *
 * 2026-11-11 — a served `not_reread: true` (strictly true) with a served sentence prints that sentence as an amber
 * .luk-not-reread pill in the pills row and replaces the bottom read-at line (the pill carries the same time). A blank
 * sentence → no pill, the plain line prints; this file types no word.
 *
 * 🔴 2026-11-12 (realtime cards, spec §3.5; his words are quoted in LukBoard.tsx — this file keeps clear of the tag
 * words the 11-11 source guard forbids). LukBoard hands in the card's quote from the house 30 s poll (`live`) and the served now labels;
 * cardLive.patchTile splices it (intraday bars are never patched — only the now line and the served `vs`). Under the
 * plan lines: the served `vs.text` and the served `vs.pct_text` (each only when served, and only on a card that
 * carries a served `live_level` — a stopped card gets no live words). A served `not_rung_text` prints as a
 * .luk-not-rung pill in the pills row. The state pill, `data-state` and the card order are never touched.
 *
 * 🏁 2026-11-12 (ended cards fold, lukend spec §3.7; his words are quoted in LukBoard.tsx). A served `trade_text` prints
 * as a .luk-trade pill in the pills row. A card with `ended` strictly true prints its served `ended_text` first in the
 * extras (.luk-ended-line) and, when the live poll latched it, the served vs words of that answer (`ended_vs_text`);
 * the card carries data-ended="true". This file types no word.
 *
 * 🥇 ↓ 2026-12-22 (luk shorts spec §3.8; his words are quoted in LukBoard.tsx). A card carries its served side key as
 * data-side; a short card (lukIsShort) also carries .luk-card-short. The served `side_text` and `setup_label` print as
 * .luk-side pills first in the pills row. The plan lines, chips and markers are the served short words — nothing here
 * changes by side, and this file types no word.
 *
 * 🥇 2026-12-23 (luk charts spec §3.7; his words are quoted in LukCardChart.tsx). A tile with a served `chart` block
 * (lib/lukCharts.parseLukChart) draws through LukCardChart — the 👀 Watch tile with its frames menu, ⤢ and the setup's
 * own averages; no block (or junk) → the PatternChart above exactly as before. `chart` and the block are memoised so an
 * equal live answer rebuilds nothing.
 *
 * 2026-12-25 (early-close review). A served `watch` block prints its words: the history words (an entry bar outside the
 * session, `history_only` strictly true) and the watch words (`ended` strictly true; skipped when the served
 * `trade_text` pill already says it) as pills, the exit words as a line — never on an ended card (served or latched by
 * the live poll), which states its own exit. Never folds or moves a card. */
import { useMemo, type ReactNode } from 'react';
import { ServedLink } from './SymbolLink';
import { ggHref } from '../lib/gajjala';
import { PatternChart } from './PatternChart';
import { LukCardChart } from './LukCardChart';
import { parseLukChart } from '../lib/lukCharts';
import type { OuterChip } from '../lib/cardLadder';
import { liveVsText, patchTile, type CardLiveQuote } from '../lib/cardLive';
import { LUK_CHIP_KEYS, lukChartTile, lukIsShort, lukLivePct, lukMark, lukText, type LukTile } from '../lib/luk';

/** The chips LukBoard mounts itself — PatternChart skips exactly these. */
export const LUK_OUTER_CHIPS: ReadonlyArray<OuterChip> = ['growth', 'short', 'explosive', 'enterable', 'analyst'];

export function LukCard({ tile: t, focus = false, houseChips = null, live, nowLabels }: {
  tile: LukTile; focus?: boolean;
  /** 🚀 / 🩳 / 🧨 / 🎯 mounted by LukBoard (prop-fed reads); null → none. */
  houseChips?: ReactNode;
  /** 🔴 this card's quote from the house card poll (useCardLive) + the served now labels; absent → the served tile. */
  live?: CardLiveQuote; nowLabels?: readonly string[];
}) {
  const chart = useMemo(() => (live ? patchTile(lukChartTile(t), live, nowLabels ?? []) : lukChartTile(t)), [t, live, nowLabels]);
  const block = useMemo(() => parseLukChart(t.chart), [t.chart]);
  const liveOn = !!t.live_level && typeof t.live_level === 'object';
  const liveVs = liveOn ? liveVsText(chart) : null;
  const livePct = liveOn ? lukLivePct(chart) : null;
  const notRung = lukText(t.not_rung_text);
  const house = houseChips ? (
    <span className="luk-house-chips" data-testid={`luk-house-chips-${t.symbol}`}>{houseChips}</span>
  ) : null;
  const chips = LUK_CHIP_KEYS.map((k) => [k, lukText(t.chips?.[k])] as const).filter(([, v]) => v);
  const notReread = t.not_reread === true ? lukText(t.not_reread_text) : null;
  const tradeText = lukText(t.trade_text);
  const ended = t.ended === true;
  const endedText = ended ? lukText(t.ended_text) : null;
  const endedVs = ended ? lukText(t.ended_vs_text) : null;
  const sideText = lukText(t.side_text);
  const setupLabel = lukText(t.setup_label);
  const history = t.watch?.history_only === true ? lukText(t.watch.history_text) : null;
  const watchEnded = t.watch?.ended === true;
  const watchText = watchEnded && !tradeText ? lukText(t.watch?.ended_text) : null;
  const exitText = watchEnded && !ended ? lukText(t.watch?.exit_text) : null;
  return (
    <div className={`luk-card luk-state-${(t.state || '').replace(/[^a-z_]/gi, '')}${lukIsShort(t) ? ' luk-card-short' : ''}${focus ? ' luk-focus' : ''}`}
         data-testid={`luk-tile-${t.symbol}`} data-state={t.state} data-side={lukText(t.side) ?? undefined}
         data-not-reread={notReread ? 'true' : undefined} data-ended={ended ? 'true' : undefined}
         data-history-only={history ? 'true' : undefined} data-watch-ended={watchEnded ? 'true' : undefined}>
      {chart.bars.length ? (
        <>
          {house}
          {block ? <LukCardChart tile={t} chart={chart} block={block} /> : <PatternChart tile={chart} outerChips={LUK_OUTER_CHIPS} />}
        </>
      ) : (
        <div className="luk-row-head">
          {ggHref(t.href) ? <ServedLink href={ggHref(t.href)!} data-testid={`luk-tile-link-${t.symbol}`}>{t.symbol}</ServedLink>
                           : <strong>{t.symbol}</strong>}
          {house}
        </div>
      )}
      <div className="luk-extras">
        {endedText ? <p className="luk-line luk-ended-line" data-testid={`luk-ended-${t.symbol}`}>{endedText}</p> : null}
        {endedVs ? <p className="luk-line luk-live" data-testid={`luk-ended-vs-${t.symbol}`}>{endedVs}</p> : null}
        <div className="luk-pills">
          {sideText ? <span className="luk-side" data-testid={`luk-side-${t.symbol}`}>{sideText}</span> : null}
          {setupLabel ? <span className="luk-side" data-testid={`luk-setup-${t.symbol}`}>{setupLabel}</span> : null}
          <span className={`luk-state luk-state-${(t.state || '').replace(/[^a-z_]/gi, '')}`}
                data-testid={`luk-state-${t.symbol}`}>{t.state_label}</span>
          {lukText(t.frame_text) ? <span className="luk-frame" data-testid={`luk-frame-${t.symbol}`}>{t.frame_text}</span> : null}
          {notReread ? <span className="luk-not-reread" data-testid={`luk-not-reread-${t.symbol}`}>{notReread}</span> : null}
          {notRung ? <span className="luk-not-rung" data-testid={`luk-not-rung-${t.symbol}`}>{notRung}</span> : null}
          {tradeText ? <span className="luk-trade" data-testid={`luk-trade-${t.symbol}`}>{tradeText}</span> : null}
          {history ? <span className="luk-not-reread" data-testid={`luk-history-${t.symbol}`}>{history}</span> : null}
          {watchText ? <span className="luk-trade" data-testid={`luk-watch-${t.symbol}`}>{watchText}</span> : null}
        </div>
        {exitText ? <p className="luk-line luk-muted" data-testid={`luk-watch-exit-${t.symbol}`}>{exitText}</p> : null}
        {lukText(t.trigger_text) ? <p className="luk-plan" data-testid={`luk-trigger-${t.symbol}`}>{t.trigger_text}</p> : null}
        {lukText(t.stop_text) ? <p className="luk-plan" data-testid={`luk-stop-${t.symbol}`}>{t.stop_text}</p> : null}
        {liveVs ? <p className="luk-line luk-live" data-testid={`luk-live-${t.symbol}`}>{liveVs}</p> : null}
        {livePct ? <p className="luk-line luk-live" data-testid={`luk-live-pct-${t.symbol}`}>{livePct}</p> : null}
        {lukText(t.listed_why) ? <p className="luk-line luk-why" data-testid={`luk-why-${t.symbol}`}>{t.listed_why}</p> : null}
        {t.criteria?.length ? (
          <ul className="luk-criteria" data-testid={`luk-criteria-${t.symbol}`}>
            {t.criteria.map((c) => (
              <li key={c.key} className={c.ok === true ? 'luk-ok' : c.ok === false ? 'luk-miss' : 'luk-unjudged'}
                  data-testid={`luk-crit-${t.symbol}-${c.key}`}>
                {lukMark(c.ok)} {c.label}
                {lukText(c.value) ? <> — {c.value}</> : null}
                {lukText(c.need) ? <span className="luk-muted"> ({c.need})</span> : null}
              </li>
            ))}
          </ul>
        ) : null}
        {chips.length ? (
          <div className="luk-chip-row" data-testid={`luk-chips-${t.symbol}`}>
            {chips.map(([k, v]) => (
              <span key={k} className="cm-badge cm-badge-muted luk-chip" data-testid={`luk-chip-${t.symbol}-${k}`}>{v}</span>
            ))}
          </div>
        ) : null}
        {!notReread && lukText(t.read_at_text) ? <p className="luk-line luk-muted" data-testid={`luk-read-at-${t.symbol}`}>{t.read_at_text}</p> : null}
      </div>
    </div>
  );
}

export default LukCard;
