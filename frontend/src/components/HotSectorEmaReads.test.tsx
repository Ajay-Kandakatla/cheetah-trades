import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HOT_EMA_READS_PATH, HotSectorEmaReads } from './HotSectorEmaReads';

/* 🔥 Hot Sectors drilldown: the four EMA reads (2026-12-28). SYNTHETIC figures only. ONE request for the whole panel,
 * never one per name. NEGATIVES: off / junk / a failed read draw nothing; a name with no served read is not listed;
 * the cap is said; no verdict word. */

const read = (order: string, basis = 'daily') => ({
  state: 'ok', reason: null, basis, basis_text: basis === 'daily' ? 'daily completed bars' : 'weekly completed weeks', as_of: '2026-12-23',
  bars: 300, lookback: 5, close: 100,
  emas: [{ span: 9, value: 99, diff: 1, pct: 1.0101, side: 'above', then: 98, chg_pct: 1.0204, slope: 'rising' }],
  order: { text: order, strict: true }, compression: { pct: 3, prev_pct: 3.2, back_pct: 4, vs_prev: 'narrowing', vs_back: 'narrowing' },
});
const pair = (order: string) => ({ daily: read(order), weekly: read(order, 'weekly') });
const OK = {
  state: 'ok', as_of: '2026-12-23', basis_text: 'daily completed bars', weekly_text: 'weekly completed weeks', lookback: 5, asked: 4, read: 3,
  not_read: ['ZZZ'], max: 3, split_list_read: true, etf: 'XLK', etf_note: null, fault_text: null,
  reads: { AAA: pair('9 > 21 > 50'), BBB: pair('50 > 21 > 9'), XLK: pair('21 > 9 > 50'),
    CCC: { daily: { ...read('x'), state: 'unknown', reason: 'no saved daily bars', emas: [], order: null, compression: null }, weekly: null } },
};
const serve = (body: unknown, ok = true) => {
  const f = vi.fn(async (_u?: unknown) => ({ ok, json: async () => body }));
  vi.stubGlobal('fetch', f);
  return f;
};
const SYMS = ['AAA', 'BBB', 'CCC', 'ZZZ'];
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('HotSectorEmaReads', () => {
  it('ONE request carries every name and the sector; the ETF and each member get their own reads', async () => {
    const f = serve(OK);
    render(<HotSectorEmaReads symbols={SYMS} sector="Technology" />);
    await screen.findByTestId('hot-ema-reads');
    expect(f).toHaveBeenCalledTimes(1);
    const url = new URL(String((f.mock.calls as unknown[][])[0][0]), 'http://x');
    expect(url.pathname.endsWith(HOT_EMA_READS_PATH)).toBe(true);
    expect(url.searchParams.get('symbols')).toBe('AAA,BBB,CCC,ZZZ');
    expect(url.searchParams.get('sector')).toBe('Technology');
    expect(screen.getByTestId('hot-ema-reads-basis')).toHaveTextContent('daily completed bars as of 2026-12-23');
    expect(screen.getByTestId('hot-ema-reads-basis')).toHaveTextContent('3 of 4 names read · 1 not read (one request is capped)');
    expect(within(screen.getByTestId('hot-ema-reads-etf')).getByTestId('hser-etf-XLK-daily-order')).toHaveTextContent('21 > 9 > 50');
    expect(screen.getByTestId('hser-AAA-daily-order')).toHaveTextContent('9 > 21 > 50');
    expect(screen.getByTestId('hser-BBB-weekly')).toHaveTextContent('weekly completed weeks');
    expect(screen.getByTestId('hser-CCC-daily-unknown')).toHaveTextContent('Unknown: no saved daily bars');
    expect(screen.getByTestId('hot-ema-reads-names')).toHaveTextContent('Members: 3');
    expect(screen.queryByTestId('hot-ema-reads-ZZZ')).toBeNull();                  // NEGATIVE: not read, not listed, never guessed
    expect(screen.getByTestId('hot-ema-reads').textContent).not.toMatch(/bull|bear|buy|sell|signal|hot\b|cold\b/i);
  });

  it('a sector with no mapped ETF says so; an unread split list is said', async () => {
    serve({ ...OK, etf: null, etf_note: 'no sector ETF mapped', split_list_read: false });
    render(<HotSectorEmaReads symbols={SYMS} sector="Shipping" />);
    await screen.findByTestId('hot-ema-reads');
    expect(screen.getByTestId('hot-ema-reads-etf-note')).toHaveTextContent('Sector ETF: no sector ETF mapped');
    expect(screen.getByTestId('hot-ema-reads-basis')).toHaveTextContent('split list not read');
    expect(screen.queryByTestId('hot-ema-reads-etf')).toBeNull();
  });

  it('unavailable says why and lists nothing', async () => {
    serve({ state: 'unavailable', reads: {}, fault_text: 'Saved daily bars could not be read (RuntimeError).', asked: 0, read: 0, not_read: [] });
    render(<HotSectorEmaReads symbols={SYMS} />);
    await screen.findByTestId('hot-ema-reads');
    expect(screen.getByTestId('hot-ema-reads-fault')).toHaveTextContent('could not be read');
    expect(screen.queryByTestId('hot-ema-reads-names')).toBeNull();
  });

  it('NEGATIVE: off, junk, a non-200, a failed read and an empty list draw nothing; an empty list asks nothing', async () => {
    for (const body of [{ state: 'off' }, null, [], { members: [] }]) {
      const f = serve(body);
      const { container } = render(<HotSectorEmaReads symbols={SYMS} />);
      await waitFor(() => expect(f).toHaveBeenCalled());
      await Promise.resolve();
      expect(container.innerHTML).toBe('');
      cleanup();
    }
    serve(OK, false);
    expect(render(<HotSectorEmaReads symbols={SYMS} />).container.innerHTML).toBe('');
    cleanup();
    const f = serve(OK);
    expect(render(<HotSectorEmaReads symbols={[]} />).container.innerHTML).toBe('');
    expect(f).not.toHaveBeenCalled();
  });
});
