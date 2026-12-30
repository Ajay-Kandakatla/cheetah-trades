/* DepthLadder — 📖 the IBKR order book price ladder (2026-11-29, spec l2book rev 2 §3.11, WP fe-book).
 * Ajay: "Let's do IBKR with API please". 🔴 outside Gajjala; DISPLAY ONLY, UNMEASURED, READ-ONLY.
 * NEGATIVES: no venue → no tag; a no_subscription book prints the served words and NO table; no levels and no text →
 * DEPTH_UI.failed; a null last marks nothing. */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { DEPTH_LADDER_ROWS, DEPTH_LADDER_ROWS_PHONE, DEPTH_UI, parseDepthBook, type DepthBook } from '../lib/depthBook';
import { DepthLadder } from './DepthLadder';

function mk(over: Record<string, unknown> = {}): DepthBook {
  return parseDepthBook({
    symbol: 'AAPL', state: 'ok', text: null, provider: 'fake', fake: true, banner: 'FAKE FEED', seq: 1,
    as_of_et: '10:00:00 ET',
    bids: [
      { price: 100.0, size: 300, cum: 300, venues: [{ mm: 'NSDQ', size: 200 }, { mm: 'ARCA', size: 60 }, { mm: 'BATS', size: 40 }] },
      { price: 99.99, size: 600, cum: 900, venues: [] },
    ],
    asks: [
      { price: 100.04, size: 150, cum: 150, venues: [{ mm: 'NSDQ', size: 150 }] },
      { price: 100.05, size: 450, cum: 600, venues: [] },
    ],
    best_bid: 100, best_ask: 100.04, mid: 100.02, spread: 0.04, spread_pct: 0.04, crossed: false,
    agg: {
      levels: 10, bid_total: 900, ask_total: 600, imbalance_pct: 20, largest_bid: [{ price: 99.99, size: 600 }],
      largest_ask: [{ price: 100.05, size: 450 }], added_bid: 100, pulled_bid: 50, added_ask: 0, pulled_ask: 25, note: 'n',
    },
    col_seq: 3, venues_seen: ['NSDQ'], honesty: 'h', coverage: 'c', ...over,
  })!;
}
const levels = (n: number, base: number, dir: 1 | -1) => Array.from({ length: n }, (_, i) =>
  ({ price: +(base + dir * i * 0.01).toFixed(2), size: 100 + i, cum: (i + 1) * 100, venues: [] }));

describe('DepthLadder', () => {
  it('asks above the middle (highest first, best ask just above), bids below best first, with their classes', () => {
    const { container } = render(<DepthLadder book={mk()} last={null} phone={false} />);
    const kids = Array.from(container.querySelector('.depth-ladder')!.children);
    const seq = kids.map((k) => (k.classList.contains('depth-mid') ? 'mid' : k.getAttribute('data-side') ?? k.className));
    expect(seq).toEqual(['depth-head', 'ask', 'ask', 'mid', 'bid', 'bid', 'depth-agg']);
    const asks = container.querySelectorAll('.depth-row--ask');
    const bids = container.querySelectorAll('.depth-row--bid');
    expect(asks[0].querySelector('.depth-px')!.textContent).toBe('100.05');
    expect(asks[1].querySelector('.depth-px')!.textContent).toBe('100.04');
    expect(bids[0].querySelector('.depth-px')!.textContent).toBe('100.00');
    expect(bids[0].classList.contains('depth-row')).toBe(true);
    expect(asks[1].getAttribute('data-side')).toBe('ask');
  });

  /* 2026-12-08 book lean (spec booklean rev 2 §4.2, WP fe-lean). Ajay: "reg the order flow can you implement a bullish
   * vs bearish signal realtime sec on sec calculation based on ask vs spread." 🔴 outside Gajjala; DISPLAY ONLY;
   * UNMEASURED. The lean block carries no data-side (C6), so the file's OWN mapping reads it by its class. */
  const servedLean = () => ({
    label: 'served label', tag: 'UNMEASURED', step_s: 1, span_s: 60,
    lean: Array.from({ length: 60 }, (_, i) => (i === 59 ? 0.72 : null)),
    mark: Array.from({ length: 60 }, (_, i) => (i === 59 ? 'buy' : 'gap')),
    now: { t: 5, as_of_et: '10:00:00 ET', side: 'buy', lean: 0.72, pct: 72, text: 'served text', detail: 'served detail', title: 'served title' },
    whys: { gap: 'served gap' }, what: 'served what', honesty: 'served honesty',
  });
  it('C6 with book_lean: the lean block sits right after the middle row, before the bids; i.depth-bar still 4', () => {
    const { container } = render(<DepthLadder book={mk({ book_lean: servedLean() })} last={null} phone={false} />);
    const kids = Array.from(container.querySelector('.depth-ladder')!.children);
    const seq = kids.map((k) => (k.classList.contains('depth-mid') ? 'mid' : k.getAttribute('data-side') ?? k.className));
    expect(seq).toEqual(['depth-head', 'ask', 'ask', 'mid', 'depth-lean', 'bid', 'bid', 'depth-agg']);
    expect(container.querySelectorAll('i.depth-bar')).toHaveLength(4);
    expect(container.querySelectorAll('.depth-row')).toHaveLength(4);
    expect(screen.getByTestId('depth-lean-text').textContent).toBe('served text');
  });
  it('NEGATIVE (book lean): without book_lean the children are unchanged; junk book_lean draws nothing', () => {
    for (const over of [{}, { book_lean: null }, { book_lean: { lean: [], mark: [], now: {} } }]) {
      const r = render(<DepthLadder book={mk(over)} last={null} phone={false} />);
      const kids = Array.from(r.container.querySelector('.depth-ladder')!.children);
      const seq = kids.map((k) => (k.classList.contains('depth-mid') ? 'mid' : k.getAttribute('data-side') ?? k.className));
      expect(seq).toEqual(['depth-head', 'ask', 'ask', 'mid', 'bid', 'bid', 'depth-agg']);
      expect(r.container.querySelector('.depth-lean')).toBeNull();
      r.unmount();
    }
  });
  it('NEGATIVE (book lean): the empty-ladder branch prints no lean', () => {
    const { container } = render(<DepthLadder book={mk({ bids: [], asks: [], text: 'served words', book_lean: servedLean() })} last={null} phone={false} />);
    expect(screen.getByTestId('depth-empty').textContent).toBe('served words');
    expect(container.querySelector('.depth-lean')).toBeNull();
  });

  it('bar widths against the largest drawn size; cumulative sizes', () => {
    const { container } = render(<DepthLadder book={mk()} last={null} phone={false} />);
    const bars = Array.from(container.querySelectorAll<HTMLElement>('i.depth-bar')).map((b) => b.style.width);
    expect(bars).toEqual(['75%', '25%', '50%', '100%']);
    const cums = Array.from(container.querySelectorAll('.depth-row .depth-cum')).map((c) => c.textContent);
    expect(cums).toEqual(['600', '150', '300', '900']);
  });

  it('the venue tag: first code + "+n", title every venue with its size; NEGATIVE no venue → no tag', () => {
    const { container } = render(<DepthLadder book={mk()} last={null} phone={false} />);
    const tags = screen.getAllByTestId('depth-mm');
    expect(tags.map((t) => t.textContent)).toEqual(['NSDQ', 'NSDQ +2']);
    expect(tags[1].getAttribute('title')).toBe('NSDQ 200 · ARCA 60 · BATS 40');
    const noVenue = container.querySelectorAll('.depth-row--bid')[1];
    expect(noVenue.querySelector('[data-testid="depth-mm"]')).toBeNull();
  });

  it('the last mark on an ask, on a bid, and inside the spread on the middle row; NEGATIVE null → none', () => {
    const a = render(<DepthLadder book={mk()} last={100.05} phone={false} />);
    const marked = a.container.querySelectorAll('[data-last="1"]');
    expect(marked).toHaveLength(1);
    expect(marked[0].querySelector('.depth-px')!.textContent).toContain('100.05');
    expect(marked[0].textContent).toContain('◀');
    a.unmount();
    const b = render(<DepthLadder book={mk()} last={99.99} phone={false} />);
    expect(b.container.querySelector('[data-last="1"]')!.getAttribute('data-side')).toBe('bid');
    b.unmount();
    const m = render(<DepthLadder book={mk()} last={100.02} phone={false} />);
    expect(screen.getByTestId('depth-mid').getAttribute('data-last')).toBe('1');
    expect(screen.getByTestId('depth-lastpx').textContent).toBe(`${DEPTH_UI.last} 100.02 ◀`);
    m.unmount();
    const n = render(<DepthLadder book={mk()} last={null} phone={false} />);
    expect(n.container.querySelector('[data-last="1"]')).toBeNull();
    expect(screen.queryByTestId('depth-lastpx')).toBeNull();
  });

  it('spread and imbalance with sign', () => {
    const { unmount } = render(<DepthLadder book={mk()} last={null} phone={false} />);
    expect(screen.getByTestId('depth-spread').textContent).toBe(`${DEPTH_UI.spread} 0.0400 (0.040%)`);
    expect(screen.getByTestId('depth-imb').textContent).toBe(`${DEPTH_UI.imbalance} +20.0%`);
    unmount();
    const b = mk();
    render(<DepthLadder book={{ ...b, agg: { ...b.agg!, imbalance_pct: -7.25 } }} last={null} phone={false} />);
    expect(screen.getByTestId('depth-imb').textContent).toBe(`${DEPTH_UI.imbalance} -7.3%`);
  });

  it('the agg line: totals, added / left per side, the largest levels', () => {
    render(<DepthLadder book={mk()} last={null} phone={false} />);
    const t = screen.getByTestId('depth-agg').textContent!;
    expect(t).toContain('top 10 900 / 600');
    expect(t).not.toContain('Σ');
    expect(t).toContain(`${DEPTH_UI.added} 100 / 0`);
    expect(t).toContain(`${DEPTH_UI.left} 50 / 25`);
    expect(t).toContain(`${DEPTH_UI.largest} 99.99×600 / 100.05×450`);
  });

  it('2026-12-30: "top N" is the SERVED level count — NEGATIVE: another count is printed as served, never a typed 10', () => {
    const b = mk();
    render(<DepthLadder book={{ ...b, agg: { ...b.agg!, levels: 7 } }} last={null} phone={false} />);
    expect(screen.getByTestId('depth-agg').textContent).toContain('top 7 900 / 600');
    expect(screen.getByTestId('depth-agg').textContent).not.toContain('top 10');
  });

  it('the phone row count (and the desktop one)', () => {
    const book = mk({ bids: levels(20, 100, -1), asks: levels(20, 100.04, 1) });
    const d = render(<DepthLadder book={book} last={null} phone={false} />);
    expect(d.container.querySelectorAll('.depth-row--ask')).toHaveLength(DEPTH_LADDER_ROWS);
    expect(d.container.querySelectorAll('.depth-row--bid')).toHaveLength(DEPTH_LADDER_ROWS);
    d.unmount();
    const p = render(<DepthLadder book={book} last={null} phone />);
    expect(p.container.querySelectorAll('.depth-row--ask')).toHaveLength(DEPTH_LADDER_ROWS_PHONE);
    expect(p.container.querySelectorAll('.depth-row--bid')).toHaveLength(DEPTH_LADDER_ROWS_PHONE);
  });

  it('NEGATIVE: state no_subscription prints the served words and NO empty table', () => {
    const { container } = render(<DepthLadder book={mk({
      state: 'no_subscription', text: 'served: no depth subscription words', bids: [], asks: [],
    })} last={100} phone={false} />);
    expect(screen.getByTestId('depth-empty').textContent).toBe('served: no depth subscription words');
    expect(container.querySelector('.depth-ladder')).toBeNull();
    expect(container.querySelector('.depth-row')).toBeNull();
  });

  it('NEGATIVE: no levels and no text prints DEPTH_UI.failed', () => {
    render(<DepthLadder book={mk({ bids: [], asks: [], text: null })} last={null} phone={false} />);
    expect(screen.getByTestId('depth-empty').textContent).toBe(DEPTH_UI.failed);
  });
});
