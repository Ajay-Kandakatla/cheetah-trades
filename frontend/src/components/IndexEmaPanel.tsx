/* IndexEmaPanel — the 🧭 strip's EMA facts beside each chart (2026-12-28, spec ema-overlay addendum §3.5).
 *
 * Ajay 2026-12-28: "a compact verdict on the RIGHT of each card (stack below on mobile)" · "Keep close and live read
 * distinct" · "never claim support held merely from a touch".
 *
 * Three reads, three dates, never merged: the daily close, the last completed week, and the live quote against the levels
 * stored at that close. It prints position, distance, direction, order and spread, and says so when one is unknown. No
 * verdict word, no good / bad colour, no threshold: only the three EMA swatches carry colour. An EMA he switched off
 * keeps its row, greyed: his choice hides a drawing, not a fact. */
import { EMA_TRIO, type EmaPeriod } from '../lib/emaTrio';
import {
  EMA_LOOKBACK, andList, nearestLevels, readEmaFrame, readQuote,
  type Dir, type EmaRow, type EmaSpread, type IzEmaRead, type IzEmaWeekly, type Level, type Width,
} from '../lib/indexEmaRead';
import type { CmIndexZoneEdge } from '../lib/chartMaps';
import '../styles/indexEma.css';

const px = (n: number) => n.toFixed(2);
const mag = (n: number) => px(Math.abs(n));
const money = (n: number) => `${n > 0 ? '+' : n < 0 ? '−' : ''}${mag(n)}`;
const plural = (n: number, noun: string) => `${n} ${noun}${n === 1 ? '' : 's'}`;

const ARROW: Record<Dir, string> = { up: '↑', down: '↓', flat: '=', unknown: '–' };

function Slope({ dir, back }: { dir: Dir; back: number }) {
  if (dir === 'unknown') return <td title={`needs ${plural(back, 'earlier value')}`}>{ARROW.unknown}</td>;
  const words = `${dir === 'flat' ? 'the same as' : `${dir} from`} ${plural(back, 'session')} ago`;
  return <td><span role="img" aria-label={words} title={words}>{ARROW[dir]}</span></td>;
}

function unknownText(r: EmaRow): string {
  if (r.have < r.period) return `unknown, needs ${r.period} daily bars (${r.have} here)`;
  return r.have === r.period ? 'unknown, starts on the next bar' : 'unknown, not enough history stored for this chart';
}

function Row({ r, on }: { r: EmaRow; on: boolean }) {
  const spec = EMA_TRIO.find((s) => s.period === r.period)!;
  return (
    <tr data-tone={r.tone} data-off={on ? undefined : 'true'}>
      <th scope="row">
        <i className="ixe-dot" style={{ background: spec.color }} aria-hidden="true" />
        {spec.label}
        {on ? null : <em className="ixe-off"> line off</em>}
      </th>
      {r.value === null ? <td colSpan={6} className="ixe-unknown">{` · ${unknownText(r)}`}</td> : (
        <>
          <td>{px(r.value)}</td>
          <td>{r.side}</td>
          <td>{r.diff === null ? '–' : money(r.diff)}</td>
          <td>{r.pct === null ? '–' : `${mag(r.pct)}%`}</td>
          <Slope dir={r.vsPrev} back={1} />
          <Slope dir={r.vsBack} back={EMA_LOOKBACK} />
        </>
      )}
    </tr>
  );
}

const WIDTH_WORD: Record<Exclude<Width, 'unknown'>, string> = { narrower: 'narrower than', wider: 'wider than', same: 'the same as' };

function spreadText(order: string | null, s: EmaSpread | null): string {
  if (!s || !order) return 'Spread unknown, needs all three EMAs';
  const ago = (n: number, was: number | null) => (was === null ? `${plural(n, 'day')} ago unknown` : `${plural(n, 'day')} ago (${px(was)}%)`);
  const one = ago(1, s.prev);
  const five = ago(EMA_LOOKBACK, s.back);
  const say = (w: Width, t: string) => (w === 'unknown' ? t : `${WIDTH_WORD[w]} ${t}`);
  const tail = s.vsPrev === s.vsBack && s.vsPrev !== 'unknown' ? `${say(s.vsPrev, one)} and ${five}` : `${say(s.vsPrev, one)}, ${say(s.vsBack, five)}`;
  return `Order ${order} · spread ${px(s.pct)}% of close, ${tail}`;
}

function levelText(l: Level | null, name: string, side: 'above' | 'below'): string {
  if (!l) return `No stored level ${side}`;
  return `${name} ${side}: ${l.source} ${l.lo === l.hi ? px(l.lo) : `${px(l.lo)} – ${px(l.hi)}`}, ${px(l.away)} away`;
}

/** "above 9 (…) and 50 (…), below 21 (…)" over the rows with a known side. */
function sidesText(rows: ReadonlyArray<EmaRow>, detail: (r: EmaRow) => string): string {
  return (['above', 'at', 'below'] as const).flatMap((side) => {
    const hit = rows.filter((r) => r.side === side);
    return hit.length ? [`${side} ${andList(hit.map((r) => `${r.period} (${detail(r)})`))}`] : [];
  }).join(', ');
}

const MOVE_WORD: Record<Dir, string> = { down: 'lower', up: 'higher', flat: 'unchanged', unknown: 'unknown' };

function weeklyText(w: IzEmaWeekly): { text: string; title?: string } {
  const f = readEmaFrame({ asOf: w.week_end, closes: w.closes || [], curves: w.curves || [], have: w.weeks });
  const known = f.rows.filter((r) => r.value !== null);
  const parts: string[] = [];
  if (known.length) {
    parts.push(sidesText(known, (r) => px(r.value as number)));
    const groups = (['down', 'up', 'flat', 'unknown'] as const).map((d) => ({ d, p: known.filter((r) => r.vsBack === d).map((r) => r.period) })).filter((g) => g.p.length);
    const only = groups.length === 1 && known.length === EMA_TRIO.length ? groups[0].d : null;
    parts.push(only === 'down' || only === 'up'
      ? `all three ${MOVE_WORD[only]} than ${EMA_LOOKBACK} weeks ago`
      : `against ${EMA_LOOKBACK} weeks ago: ${groups.map((g) => `${andList(g.p)} ${MOVE_WORD[g.d]}`).join(', ')}`);
  }
  for (const r of f.rows) {
    if (r.value === null) parts.push(`${r.period}-week unknown, needs ${r.period} completed weeks (${w.weeks} stored)`);
  }
  parts.push(`${plural(w.weeks, 'week')} stored`);
  return {
    text: `Weekly, week ended ${w.week_end}${f.close === null ? '' : `, close ${px(f.close)}`}: ${parts.join(' · ')}`,
    title: known.some((r) => r.period === 50)
      ? `The 50-week average still carries part of its starting price after ${w.weeks} weeks, so a longer history gives a slightly different number.` : undefined,
  };
}

type Props = {
  symbol: string;
  /** The date and the closes of the bars the chart draws, and the curves drawn over them. */
  asOf: string | null; closes: number[]; curves: ReadonlyArray<{ tone: string; values: (number | null)[]; last?: number | null }>;
  /** The curves came from the stored history (false = computed on this page from the drawn bars). */
  served: boolean;
  read: IzEmaRead['ema_read'];
  /** The strip shows a live print (an older API sends one with no time). */
  hasQuote: boolean;
  /** The nearest bands of the set on screen. */
  ceiling?: CmIndexZoneEdge | null; floor?: CmIndexZoneEdge | null;
  on: ReadonlySet<EmaPeriod>;
};

export function IndexEmaPanel({ symbol, asOf, closes, curves, served, read, hasQuote, ceiling, floor, on }: Props) {
  const f = readEmaFrame({ asOf, closes, curves: [...curves], have: served ? read?.history_bars ?? undefined : undefined });
  const { above, below } = nearestLevels(f.close, f.rows, ceiling, floor);
  const quote = readQuote(read?.quote ?? { state: hasQuote ? 'undated' : 'no_quote' }, f.rows);
  const vs = quote.rows ? sidesText(quote.rows, (r) => `${money(r.diff as number)}, ${mag(r.pct as number)}%`) : '';
  const week = read?.weekly ? weeklyText(read.weekly) : null;
  const when = asOf ? `the ${asOf} close` : 'the close';
  return (
    <aside className="ixe" aria-label={`${symbol} EMA read`} data-testid={`index-ema-${symbol}`}>
      <p className="ixe-close">{`Daily close ${f.close === null ? 'unknown' : px(f.close)}${asOf ? ` · ${asOf}` : ''}`}</p>
      <p className="ixe-position"><strong>{f.position ?? 'Position unknown'}</strong></p>
      <table className="ixe-table">
        <thead>
          <tr>
            {['EMA', 'Level', 'Close is', 'Dollars from the EMA', 'Percent of the EMA'].map((h) => <th key={h} scope="col" aria-label={h} />)}
            <th scope="col">1 day</th><th scope="col">{`${EMA_LOOKBACK} days`}</th>
          </tr>
        </thead>
        <tbody>{f.rows.map((r) => <Row key={r.tone} r={r} on={on.has(r.period)} />)}</tbody>
      </table>
      <p data-line="spread">{spreadText(f.order, f.spread)}</p>
      {f.close === null ? null : (
        <>
          <p data-line="below">{levelText(below, 'Potential support', 'below')}</p>
          <p data-line="above">{levelText(above, 'Potential resistance', 'above')}</p>
        </>
      )}
      {served ? null : (
        <p data-line="basis">{`These EMAs start from this chart's own bars${read?.reason ? ` (${read.reason})` : ''}`}</p>
      )}
      <p data-line="weekly" title={week?.title}>
        {week ? week.text : `Weekly unavailable: ${read?.weekly_reason || 'none was served'}`}
      </p>
      <p data-line="quote">
        {quote.note ?? `${quote.head} · against the levels stored at ${when}: ${vs || 'none known'}`}
      </p>
    </aside>
  );
}
