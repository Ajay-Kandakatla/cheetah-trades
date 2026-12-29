/* HeaderIndexQuotes — SPY and QQQ in the page header, each with its daily EMA 9 / 21 / 50 (2026-12-28, header spec rev 2 §3.8)
 * and its intraday line: the 5-minute read, the session VWAP, the last 1-minute close across it (2026-12-29).
 *
 * Ajay 2026-12-28 (relayed by Dot): "show live QQQ and SPY quote and daily 9/21/50 EMA values visibly in the global header" ·
 * "Compact desktop and mobile, avoid crowding hamburger, clickable ticker and/or details".
 *
 * `bar` = a three-line tile per symbol in the desktop cluster. `strip` = one small table under the phone bar. Both print the
 * rows of the ONE tab-wide store (hooks/useIndexHeader.ts) and decide nothing: every price, word and note is
 * lib/indexHeader.ts's. Each symbol is one link to its SEPA page; the ⓘ detail sits beside the links, never inside one.
 * The daily side is facts only: position, slope, order, spread. The intraday line is three separate reads, all decided by
 * lib/indexIntraday.ts: the 5-minute word of the last completed bar, which no live trade changes; the price now against the
 * developing VWAP; and one completed minute. That line can fail alone: lines 1 and 2 never depend on it. */
import { EMA_TRIO } from '../lib/emaTrio';
import { HEADER_SYMBOLS, buildRow, stripState, type HeaderRow, type RowState } from '../lib/indexHeader';
import { EMPTY_READS, aboutFive, buildReads, type IntradaySnapshot, type Reads } from '../lib/indexIntraday';
import { EMA_LOOKBACK, type Dir, type EmaFrame, type Width } from '../lib/indexEmaRead';
import { useIndexHeader } from '../hooks/useIndexHeader';
import { useIndexIntraday } from '../hooks/useIndexIntraday';
import { InfoButton } from './InfoButton';
import { TickerLink } from './TickerLink';
import '../styles/headerIndex.css';

const DASH = '–';

/** The first seed failed: the same rows with nothing in them, so the words stay the library's. */
const NOTHING: HeaderRow[] = HEADER_SYMBOLS.map((s) => buildRow(
  s, { server_ms: 0, stale_print_sec: 0, prev_close_tol_pct: 0, calendar_reason: null, sessions: [], rows: {} },
  { last: null, reg: null }, 'connecting', 0,
));

const TAG: Record<RowState, string> = {
  no_read: '', no_quote: 'close', offline: 'offline', reconnecting: 'reconnecting', live: '', pre: 'pre', after: 'AH',
  overnight: '🌙', stale: 'stale', closed: 'closed',
};
type Both = { row: HeaderRow; reads: Reads };
const colorOf = (period: number) => EMA_TRIO.find((s) => s.period === period)?.color;

function Emas({ row, label }: { row: HeaderRow; label: boolean }) {
  return (
    <>
      {row.ema.map(({ period, text }) => (
        <span key={period} className="hix-ema" data-period={period}>
          {label ? <span className="hix-n">{period} </span> : null}
          <span className="hix-num" style={{ borderBottomColor: colorOf(period) }}>{text}</span>
        </span>
      ))}
    </>
  );
}

function Change({ row }: { row: HeaderRow }) {
  const text = row.change?.text ?? '';
  return <span className="hix-chg" data-dir={text[0] === '+' ? 'up' : text[0] === '−' ? 'down' : undefined}>{text}</span>;
}

/** Both symbols' intraday reads, or the empty ones: a fault here must not take the quotes and the daily EMAs with it. */
function readsOf(rows: HeaderRow[], intraday: IntradaySnapshot): { both: Both[]; about: string | null } {
  try {
    // Redrawn with the rows: on a trade, on an intraday frame, and on the header store's own 30 s clock.
    const now = Date.now() + intraday.offsetMs;
    return {
      both: rows.map((row) => ({ row, reads: buildReads(row.symbol, intraday, row.state, row.price, now) })),
      about: aboutFive(intraday.read),
    };
  } catch {
    return { both: rows.map((row) => ({ row, reads: EMPTY_READS })), about: null };
  }
}

/** The intraday line; nothing for a symbol that has no read at all. */
function IntradayLine({ row, reads: { five, vwap, one } }: Both) {
  if (row.state === 'no_read') return null;
  return (
    <span className="hix-l3" data-testid={`hix-5m-${row.symbol}`} data-read={five.state}>
      <span className="hix-n">5m</span> <b className="hix-five">{five.word}</b>
      {five.tag ? <>{' '}<span className="hix-tag">{five.tag}</span></> : null}
      {vwap.kind ? (
        <>
          {' '}
          <span className="hix-vwap" data-testid={`hix-vwap-${row.symbol}`} data-vwap={vwap.kind}>
            {vwap.kind === 'live' ? <span className="hix-now">now </span> : null}{vwap.text}
          </span>
        </>
      ) : null}
      {one.dir ? <>{' '}<span className="hix-1m" data-testid={`hix-1m-${row.symbol}`} data-cross={one.dir}>{one.text}</span></> : null}
    </span>
  );
}

/** The row's own label with the intraday sentences before its last one. */
function labelOf({ row, reads: { five, vwap, one } }: Both): string {
  const open = `Open ${row.symbol}.`;
  const said = [five.aria, vwap.aria, one.aria].filter(Boolean).join(' ');
  if (!said || row.state === 'no_read' || !row.ariaLabel.endsWith(open)) return row.ariaLabel;
  return `${row.ariaLabel.slice(0, -open.length)}${said} ${open}`;
}

function Tile({ row, reads }: Both) {
  return (
    <TickerLink ticker={row.symbol} showWatchlist={false} ariaLabel={labelOf({ row, reads })} className="hix-tile">
      <span className="hix-l1">
        <b className="hix-sym">{row.symbol}</b> <span className="hix-px">{row.price ?? DASH}</span> <Change row={row} />{' '}
        {row.state === 'no_read' ? null : (
          <span className="hix-tag" data-state={row.state}>
            {row.state === 'live' ? <i className="hix-dot" aria-hidden="true" /> : null}
            {`${TAG[row.state]} ${row.time}`.trim()}
          </span>
        )}
      </span>
      {row.state === 'no_read' ? null : (
        <span className="hix-l2">
          {row.basis ? <span className="hix-basis">{row.basis} </span> : null}
          <Emas row={row} label />
        </span>
      )}
      <IntradayLine row={row} reads={reads} />
    </TickerLink>
  );
}

function StripRow({ row, reads }: Both) {
  return (
    <TickerLink ticker={row.symbol} showWatchlist={false} ariaLabel={labelOf({ row, reads })} className="hix-row">
      <span className="hix-grid">
        <b className="hix-sym">{row.symbol}</b>
        <span className="hix-px">{row.price ?? DASH}</span>
        <Change row={row} />
        <span className="hix-tag" data-state={row.state}>{row.time}</span>
        <span className="hix-basis">{row.basis.replace(/^at /, '')}</span>
        <Emas row={row} label={false} />
      </span>
      <IntradayLine row={row} reads={reads} />
    </TickerLink>
  );
}

/* ── the ⓘ detail ────────────────────────────────────────────────────────────────────────────────────────────────── */
const ago = (n: number) => `${n} session${n === 1 ? '' : 's'} ago`;
const knownDir = (d: Dir) => (d === 'unknown' ? DASH : d);

function slopeText(f: EmaFrame, back: 'vsPrev' | 'vsBack', n: number): string {
  if (f.rows.every((r) => r[back] === 'unknown')) return DASH;
  return `${f.rows.map((r) => `${r.period} ${knownDir(r[back])}`).join(', ')} from ${ago(n)}`;
}
function compressionText(f: EmaFrame, of: string): string {
  if (!f.spread) return DASH;
  const { pct, prev, back, vsPrev, vsBack } = f.spread;
  const leg = (n: number, was: number | null, w: Width) => (was === null ? '' : ` · ${w === 'same' ? 'the same as' : `${w} than`} ${ago(n)} (${was.toFixed(2)}%)`);
  return `${pct.toFixed(2)}% of the ${of}${leg(1, prev, vsPrev)}${leg(EMA_LOOKBACK, back, vsBack)}`;
}

function IntradayDetail({ row, reads: { five, vwap, one } }: Both) {
  const lines = ([
    ['five', five.line], ['five-why', five.why], ['five-num', five.num], ['vwap', vwap.line], ['one', one.line], ['check', vwap.check],
  ] as const).filter(([, text]) => text !== null);
  if (!lines.length) return null;
  return (
    <div className="hix-5m" data-testid={`hix-5m-detail-${row.symbol}`}>
      {lines.map(([name, text]) => <p key={name} data-line={name}>{text}</p>)}
    </div>
  );
}

function Detail({ row, reads }: Both) {
  const frames = [
    ...(row.completed ? [{ head: `Completed ${row.completed.asOf.slice(5)}`, of: 'close', f: row.completed.frame }] : []),
    ...(row.developing ? [{ head: 'Today so far', of: 'price', f: row.developing.frame }] : []),
  ];
  const line = (name: string, cell: (x: (typeof frames)[number]) => React.ReactNode) => (
    <tr key={name}><th scope="row">{name}</th>{frames.map((x) => <td key={x.head}>{cell(x)}</td>)}</tr>
  );
  return (
    <section className="hix-detail" aria-label={`${row.symbol} detail`}>
      <h4>{row.symbol}</h4>
      <p data-line="quote">{row.quoteLine}</p>
      {row.change ? <p data-line="change">{`${row.change.text} from the ${row.change.base} close`}</p> : null}
      <IntradayDetail row={row} reads={reads} />
      {frames.length ? (
        <table>
          <thead><tr><td />{frames.map((x) => <th key={x.head} scope="col">{x.head}</th>)}</tr></thead>
          <tbody>
            {EMA_TRIO.map((s) => line(s.label, ({ f }) => f.rows.find((r) => r.period === s.period)?.value?.toFixed(2) ?? DASH))}
            {line('Location', ({ f }) => f.position ?? DASH)}
            {line('Slope', ({ f }) => <>{slopeText(f, 'vsPrev', 1)}<br />{slopeText(f, 'vsBack', EMA_LOOKBACK)}</>)}
            {line('Order', ({ f }) => f.order ?? DASH)}
            {line('Compression', ({ f, of }) => compressionText(f, of))}
          </tbody>
        </table>
      ) : null}
      {row.note ? <p data-line="note">{row.note}</p> : null}
    </section>
  );
}

export function HeaderIndexQuotes({ variant }: { variant: 'bar' | 'strip' }) {
  const { rows: held, failed } = useIndexHeader();
  const intraday = useIndexIntraday();
  const rows = held ?? (failed ? NOTHING : null);
  if (!rows) return null;
  const { both, about } = readsOf(rows, intraday);
  const info = (
    <InfoButton inline sheet title="SPY · QQQ daily EMA and 5-minute read">
      {both.map((b) => <Detail key={b.row.symbol} {...b} />)}
      {about ? <p className="hix-about" data-line="five-about">{about}</p> : null}
    </InfoButton>
  );
  if (variant === 'bar') {
    return (
      <div className="hix hix--bar" role="group" aria-label="SPY and QQQ">
        {both.map((b) => <Tile key={b.row.symbol} {...b} />)}
        {info}
      </div>
    );
  }
  return (
    <div className="hix hix--strip" role="group" aria-label="SPY and QQQ">
      <div className="hix-table">
        <div className="hix-head hix-grid">
          <span className="hix-state">{stripState(rows)}</span>
          {EMA_TRIO.map((s) => <span key={s.period} className="hix-h" aria-label={s.label}>{s.period}</span>)}
        </div>
        {both.map((b) => <StripRow key={b.row.symbol} {...b} />)}
      </div>
      {info}
    </div>
  );
}
