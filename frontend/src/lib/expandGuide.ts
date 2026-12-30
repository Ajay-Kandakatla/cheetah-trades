/* ⓘ expandGuide — the words of the expanded chart's guide (2026-12-29, spec shared-expand rev 2 §3.8, package B).
 *
 * Ajay 2026-12-29: "Include compact tooltips/guide: EMA slope and stacking vs compression, MACD line/signal/histogram
 * and lag, volume-at-price vs time and estimated direction (not institutional identity)."
 *
 * Every sentence here must stay TRUE. Green / red comes from backend/orderflow/tape.py bar_sides (the direction of a
 * 1-minute candle), never the aggressor side. MACD: no alert, push or trading file reads it, but the Golden Cross tab
 * filters by its own (backend/chart_maps/golden_cross_tab.py) — so never write "no rule reads MACD". No percent is
 * typed here: the profile's own numbers are the served `title`. Display only, UNMEASURED. */
import type { TvcVProfile } from './tvcVProfile';

export const EXPAND_GUIDE_BUTTON = 'ⓘ Guide';
export const EXPAND_GUIDE_TITLE = 'What the lines on this chart mean';

export type ExpandGuideKey = 'ema' | 'vwap' | 'macd' | 'profile' | 'estimate' | 'zones' | 'book';
export type ExpandGuideLine = { key: ExpandGuideKey; head: string; text: string };

export const EXPAND_GUIDE_LINES: ReadonlyArray<ExpandGuideLine> = [
  { key: 'ema', head: 'EMA 9 / 21 / 50.',
    text: 'Slope: the line points where the average price is going. Stacked: 9 above 21 above 50 and spreading (or the reverse) is a trend. '
      + 'Compressed: the three close together, no trend; it can break either way. Averages follow price, so they turn late. '
      + 'This chart and the cards start the average differently, so EMA 50 can differ a little early in the day, and on Daily '
      + 'for a stock with a short history.' },
  { key: 'vwap', head: 'VWAP.',
    text: 'The average price paid today, weighted by volume. It restarts each day, so Daily has none.' },
  { key: 'macd', head: 'MACD 12 / 26 / 9.',
    text: 'Line: EMA 12 minus EMA 26. Signal: 9-bar EMA of that line. Bars: line minus signal. It is built from averages, so it lags. '
      + 'If it is not on the chart, add it under ƒ Indicators. Shown only: no alert reads it. The Golden Cross tab has its own MACD filter.' },
  { key: 'profile', head: 'Volume profile.',
    text: 'How much traded at each price, not when. Gold line: POC, the busiest price. Dotted lines: the value area.' },
  { key: 'estimate', head: 'Green / red is an estimate.',
    text: 'A 1-minute bar that closed up counts as buying, one that closed down as selling. It is not real buy and sell orders, '
      + 'and it does not show who traded or whether they were institutions.' },
  { key: 'zones', head: 'Shaded bands.',
    text: 'Supply (red) and demand (green) zones from daily bars. Price can go straight through one.' },
  { key: 'book', head: '📖 Book.',
    text: 'Resting orders from your IBKR depth feed, only on the venues it names. With no feed it says so. '
      + 'Best bid and ask are never shown as depth.' },
];

/** The MACD line's last sentence on a Gajjala ⤢ drawn with the House chart (which has no indicator menu). */
export const EXPAND_GUIDE_HOUSE_TAIL = 'Switch to TV at the top of the tab.';

export function expandGuideLines(house = false): ReadonlyArray<ExpandGuideLine> {
  if (!house) return EXPAND_GUIDE_LINES;
  return EXPAND_GUIDE_LINES.map((l) => (l.key === 'macd' ? { ...l, text: `${l.text} ${EXPAND_GUIDE_HOUSE_TAIL}` } : l));
}

/** The served profile `title`, one line per "\n"; junk or empty → no line. */
export function expandProfileLines(title: unknown): string[] {
  if (typeof title !== 'string') return [];
  return title.split('\n').map((s) => s.trim()).filter((s) => s !== '');
}

/* ── the volume profile's legend: always on screen while a profile is drawn, never only in a hover (a phone has none) ── */

/** What the served profile does not carry. The view says so; it never fills one in. */
export const EXPAND_NOT_SERVED = 'not served';
/** The served `method` key → the bars it was worked out from (== backend gajjala_watch/vprofile.METHOD). */
const PROFILE_BARS: Readonly<Record<string, string>> = { bar_direction_1m: '1-minute' };

export type ExpandProfileLegend = { what: string; facts: ReadonlyArray<{ key: 'source' | 'window' | 'bars' | 'as_of'; text: string }> };

/** The legend of ONE served profile. Every value is read off the block. The block names no price feed, so the legend says
 *  that too: what is known is only that the app had it stored. */
export function expandProfileLegend(p: TvcVProfile): ExpandProfileLegend {
  const m = p.method ?? '';
  const frame = Object.prototype.hasOwnProperty.call(PROFILE_BARS, m) ? PROFILE_BARS[m] : null;
  const window = p.from_et && p.to_et
    ? `${p.from_et} to ${p.to_et} ET${p.prev_missing ? ' (today only, no bars stored for the previous session)' : ''}` : EXPAND_NOT_SERVED;
  return {
    what: `📊 Green / red is up / down volume ESTIMATED from ${frame ? `${frame} ` : ''}bar direction: not aggressor-side trades, not institutional flow.`,
    facts: [
      { key: 'source', text: `Source: the app's stored profile, price feed ${EXPAND_NOT_SERVED}` },
      { key: 'window', text: `Window: ${window}` },
      { key: 'bars', text: `Bars behind it: ${frame ?? EXPAND_NOT_SERVED}${p.bars > 0 ? ` (${Math.round(p.bars).toLocaleString('en-US')} bars)` : ''}` },
      { key: 'as_of', text: p.as_of ? `${p.stale ? '⚠️ Not refreshed since' : 'As of'} ${p.as_of}` : `As of: ${EXPAND_NOT_SERVED}` },
    ],
  };
}
