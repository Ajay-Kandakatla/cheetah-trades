/* 📖 DepthLadder — the price ladder of the IBKR order book (2026-11-29, spec l2book rev 2 §3.11, WP fe-book).
 *
 * Ajay 2026-11-29: "Do we have any live order book to render something like this" · "Let's do IBKR with API please".
 * 🔴 OUTSIDE Gajjala's playbook — Ajay chose it anyway. DISPLAY ONLY, UNMEASURED, READ-ONLY.
 *
 * Top to bottom: column heads · the asks, HIGHEST first (the best ask sits just above the middle) · the middle row
 * (spread, spread %, imbalance % with its sign, the last price) · the bids, best first. A row = price · size · cum · a
 * size bar · the venue tag (first venue + "+n", title = every venue with its size). The last price marks its row with
 * ◀ (inside the spread → the middle row). One compact line from `agg` underneath. Bids var(--positive), asks
 * var(--negative). Never a silent empty table: no levels → the served text, else DEPTH_UI.failed. Every number is
 * served; the FE types only the column heads and chrome words of DEPTH_UI. The totals read "top N": N = the served
 * `agg.levels` (depth.py AGG_LEVELS), never typed here.
 *
 * 2026-12-08 (spec booklean rev 2, WP fe-lean): the served Book lean block (DepthLean) sits right under the middle
 * row, before the bids, only when `book_lean` is served. 🔴 outside Gajjala, DISPLAY ONLY, UNMEASURED. */
import {
  DEPTH_LADDER_ROWS, DEPTH_LADDER_ROWS_PHONE, DEPTH_UI, depthBarPct, depthLastMark, depthPriceText, depthSizeText,
  type DepthBook, type DepthLevel,
} from '../lib/depthBook';
import { DepthLean } from './DepthLean';

const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const signed = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)}%`;

function venueTag(l: DepthLevel): { text: string; title: string } | null {
  if (!l.venues.length) return null;
  const more = l.venues.length - 1;
  return {
    text: more > 0 ? `${l.venues[0].mm} +${more}` : l.venues[0].mm,
    title: l.venues.map((v) => `${v.mm} ${depthSizeText(v.size)}`).join(' · '),
  };
}

function Row({ l, side, max, last }: { l: DepthLevel; side: 'ask' | 'bid'; max: number; last: boolean }) {
  const tag = venueTag(l);
  return (
    <div className={`depth-row depth-row--${side}`} data-side={side} data-last={last ? '1' : undefined}
         data-testid={`depth-row-${side}`}>
      <i className="depth-bar" style={{ width: `${depthBarPct(l.size, max)}%` }} aria-hidden="true" />
      <span className="depth-px">{depthPriceText(l.price)}{last ? <b className="depth-last" aria-label={DEPTH_UI.last}> ◀</b> : null}</span>
      <span className="depth-sz">{depthSizeText(l.size)}</span>
      <span className="depth-cum">{depthSizeText(l.cum)}</span>
      {tag ? <span className="depth-mm" title={tag.title} data-testid="depth-mm">{tag.text}</span> : <span className="depth-mm" />}
    </div>
  );
}

function AggLine({ book }: { book: DepthBook }) {
  const a = book.agg;
  if (!a) return null;
  const pair = (b: number | null, s: number | null) => (b == null && s == null ? null : (
    <>
      <span className="depth-agg-bid">{b == null ? '—' : depthSizeText(b)}</span>
      {' / '}
      <span className="depth-agg-ask">{s == null ? '—' : depthSizeText(s)}</span>
    </>
  ));
  const big = (xs: { price: number; size: number }[]) => xs.map((x) => `${depthPriceText(x.price)}×${depthSizeText(x.size)}`).join(', ');
  const parts: { k: string; label: string | null; node: JSX.Element }[] = [];
  const totals = pair(a.bid_total, a.ask_total);
  if (totals) parts.push({ k: 'tot', label: `${DEPTH_UI.top} ${a.levels}`, node: totals });
  const added = pair(a.added_bid, a.added_ask);
  if (added) parts.push({ k: 'add', label: DEPTH_UI.added, node: added });
  const left = pair(a.pulled_bid, a.pulled_ask);
  if (left) parts.push({ k: 'left', label: DEPTH_UI.left, node: left });
  if (a.largest_bid.length || a.largest_ask.length) {
    parts.push({
      k: 'big', label: DEPTH_UI.largest,
      node: (<><span className="depth-agg-bid">{big(a.largest_bid) || '—'}</span>{' / '}<span className="depth-agg-ask">{big(a.largest_ask) || '—'}</span></>),
    });
  }
  if (!parts.length) return null;
  return (
    <p className="depth-agg" data-testid="depth-agg">
      {parts.map((p, i) => (
        <span key={p.k} className="depth-agg-part">{i ? ' · ' : ''}{p.label ? `${p.label} ` : ''}{p.node}</span>
      ))}
    </p>
  );
}

export function DepthLadder({ book, last, phone }: { book: DepthBook; last: number | null; phone: boolean }) {
  const rows = phone ? DEPTH_LADDER_ROWS_PHONE : DEPTH_LADDER_ROWS;
  const asks = book.asks.slice(0, rows);
  const bids = book.bids.slice(0, rows);
  if (!asks.length && !bids.length) {
    return <p className="depth-empty" data-testid="depth-empty">{book.text ?? DEPTH_UI.failed}</p>;
  }
  const max = Math.max(0, ...asks.map((l) => l.size), ...bids.map((l) => l.size));
  const mark = depthLastMark(book, last, rows);
  const spread = fin(book.spread) ? depthPriceText(book.spread) : null;
  const pct = fin(book.spread_pct) ? `${book.spread_pct.toFixed(3)}%` : null;
  const imb = book.agg && fin(book.agg.imbalance_pct) ? signed(book.agg.imbalance_pct) : null;
  return (
    <div className="depth-ladder" data-testid="depth-ladder">
      <div className="depth-head" aria-hidden="true">
        <span className="depth-px">{DEPTH_UI.price}</span>
        <span className="depth-sz">{DEPTH_UI.size}</span>
        <span className="depth-cum">{DEPTH_UI.cum}</span>
        <span className="depth-mm" />
      </div>
      {asks.map((l, i) => ({ l, i })).reverse().map(({ l, i }) => (
        <Row key={`a${l.price}`} l={l} side="ask" max={max} last={mark?.where === 'ask' && mark.index === i} />
      ))}
      <div className="depth-mid" data-testid="depth-mid" data-last={mark?.where === 'mid' ? '1' : undefined}>
        {spread ? <span className="depth-spread" data-testid="depth-spread">{`${DEPTH_UI.spread} ${spread}${pct ? ` (${pct})` : ''}`}</span> : null}
        {imb ? <span className="depth-imb" data-testid="depth-imb">{`${DEPTH_UI.imbalance} ${imb}`}</span> : null}
        {fin(last) ? (
          <span className="depth-lastpx" data-testid="depth-lastpx">
            {`${DEPTH_UI.last} ${depthPriceText(last)}`}{mark?.where === 'mid' ? <b className="depth-last"> ◀</b> : null}
          </span>
        ) : null}
      </div>
      {book.book_lean ? <DepthLean lean={book.book_lean} /> : null}
      {bids.map((l, i) => (
        <Row key={`b${l.price}`} l={l} side="bid" max={max} last={mark?.where === 'bid' && mark.index === i} />
      ))}
      <AggLine book={book} />
    </div>
  );
}
