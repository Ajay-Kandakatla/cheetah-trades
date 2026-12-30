import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SupportLevels } from './SupportLevels';

/* The Support tab's "Last 24 hours" read (Ajay 2026-12-29). The tab prints what
 * the server says it did: how much was found and not drawn, the stop the engine
 * computed, the bars the read used. Prices are made up. */

vi.mock('./PatternChart', () => ({
  PatternChart: ({ tile }: any) => <div data-testid="chart">{tile.symbol}</div>,
}));

const NOTE = 'not everything found is drawn: order blocks 2 of 10 — the 2 nearest the last price among the newest 4';
const TRADES_NOTE = 'Entry is the edge price reaches first; the stop sits beyond the far edge by a buffer of $0.0049 '
  + '(0.25 × the 5-minute ATR of 0.0197).';
const BASIS = 'What feeds this read: every 5-minute bar in the frame.';

/** A payload with none of the 2026-12-29 keys. */
const OLD: any = {
  symbol: 'TEST', name: 'Test Co', window: '6m', window_label: '6 months', windows: [],
  timeframe: '24h', timeframe_label: 'Last 24 hours', chart_span: '192 x 5-minute bars',
  recent_bars: 21, levels_bar_label: '5-minute', last_price: 2.2, atr: 0.0197,
  as_of: '2026-09-23 12:15:00', data_through: '2026-09-23',
  tile: { symbol: 'TEST', href: '/sepa/TEST', bars: [], bands: [], lines: [], markers: [], stats: [], why: 'x' },
  supports: [], overhead: [], standing_in: null, levels_capped: false,
  overlay: { drawn: { order_block: 2, bos: 1 }, found: { order_block: 10, bos: 15 } },
  trade_levels: [
    { kind: 'demand', lo: 2.14, hi: 2.21, source: 'swing', touches: 3,
      trade: { side: 'long', entry: 2.21, stop: 2.14, target1: 2.36, target_basis: '2R measured',
               rr: 2.0, risk_pct: 3.39, stop_buffer: 0.0049, buffer_basis: 'ATR' } },
  ],
  mood: { score: 60, label: 'test', components: {}, unavailable: [] },
  signal: {
    action: 'BUY', mood: 60, mood_label: 'test', blockers: [],
    reasons: ['mood 60 (test)', 'stop 2.14 = 3.39% risk, 2.0R to 2.36'],
    level: { lo: 2.14, hi: 2.21, where: 'inside', distance_pct: 0 },
    trade: { entry: 2.21, stop: 2.14, target1: 2.36, rr: 2.0, risk_pct: 3.39 },
  },
  smc: {
    note: 'n', sweeps: [], breaks: [], order_blocks: [],
    setups: [{
      direction: 'bullish', score: 80, narrative: 'story',
      legs: {
        aggressive: { entry: 2.2, stop: 2.1, risk_pct: 4.5, rr: 2 },
        conservative: { entry: 2.15, stop: 2.1, risk_pct: 2.3, rr: 4 },
        aggressive_tight: { entry: 2.2, stop: 2.09, risk_pct: 5, rr: 1.8 },
      },
    }],
  },
  note: 'served note', disclaimer: 'Not advice.',
};

/** The same payload as the 2026-12-29 server sends it. */
const NEW: any = {
  ...OLD,
  overlay: { ...OLD.overlay, note: NOTE },
  trade_levels: [{ ...OLD.trade_levels[0],
    trade: { ...OLD.trade_levels[0].trade, stop_exact: 2.1351, stop_shown: '$2.1351' } }],
  trade_levels_note: TRADES_NOTE,
  signal: {
    ...OLD.signal,
    reasons: ['mood 60 (test)', 'stop 2.1351 = 3.39% risk, 2.0R to 2.36'],
    trade: { ...OLD.signal.trade, stop_exact: 2.1351, stop_shown: '$2.1351' },
  },
  smc: { ...OLD.smc, found: { order_block: 10, bos: 15, sweep: 10 } },
  read_basis: BASIS,
};

const noop = () => {};

async function show(payload: any, tf = '24h') {
  vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve({
    ok: true, status: 200,
    json: async () => (String(url).includes('/chart-maps/support') ? payload : {}),
  })));
  const { container } = render(
    <SupportLevels symbol="TEST" window="6m" tf={tf} onSymbol={noop} onWindow={noop} onView={noop} />);
  await waitFor(() => expect(screen.getByTestId('chart')).toBeTruthy());
  return container;
}

const text = (c: Element) => (c.textContent || '').replace(/\s+/g, ' ');
const tradeRow = (c: HTMLElement) =>
  Array.from(c.querySelectorAll('.sl-trades tbody tr td')).map((td) => (td.textContent || '').trim());

beforeEach(() => vi.restoreAllMocks());
afterEach(() => vi.unstubAllGlobals());

describe('the chart note', () => {
  it('prints the served count of what was found and not drawn', async () => {
    const c = await show(NEW);
    expect(text(c)).toContain(` · ${NOTE}`);
    expect(text(c)).not.toMatch(/nearest two of each kind/);
  });

  it('NEGATIVE: found > drawn with no served note claims nothing', async () => {
    const c = await show(OLD);
    expect(text(c)).toContain('drawn: 2 order block, 1 bos');
    expect(text(c)).not.toMatch(/nearest two of each kind|more exist than are drawn|not everything found/);
  });
});

describe('the stop', () => {
  it('the trade table prints the served stop', async () => {
    const c = await show(NEW);
    expect(tradeRow(c)[4]).toBe('$2.1351');
  });

  it('NEGATIVE: a row without stop_shown prints the two-decimal stop', async () => {
    const c = await show(OLD);
    expect(tradeRow(c)[4]).toBe('$2.14');
  });

  it('the BUY card shows ONE stop number', async () => {
    const card = (await show(NEW)).querySelector('.sl-signal')!;
    expect(text(card.querySelector('.sl-signal-plan')!)).toContain('stop $2.1351 (3.39% risk)');
    expect(text(card.querySelector('.sl-why')!)).toContain('stop 2.1351 = 3.39% risk');
    expect(text(card)).not.toMatch(/2\.14(?!\d)/);
  });

  it('NEGATIVE: an older BUY card is unchanged', async () => {
    const card = (await show(OLD)).querySelector('.sl-signal')!;
    expect(text(card.querySelector('.sl-signal-plan')!)).toContain('stop $2.14 (3.39% risk)');
  });

  it('the table still scrolls sideways inside its own wrapper', async () => {
    const c = await show(NEW);
    expect(c.querySelector('.sl-trades .sl-scroll > table.sl-table')).toBeTruthy();
  });
});

describe('the sentence under the entry / stop table', () => {
  it('is the served one, verbatim', async () => {
    const c = await show(NEW);
    expect(text(c.querySelector('.sl-trades .cm-note')!).trim()).toBe(TRADES_NOTE);
  });

  it('NEGATIVE: absent or null falls back to a sentence with no number', async () => {
    for (const payload of [OLD, { ...NEW, trade_levels_note: null }]) {
      const c = await show(payload);
      const s = text(c.querySelector('.sl-trades .cm-note')!).trim();
      expect(s).toBe('Entry is the edge price reaches first; the stop sits beyond the far edge by a buffer, '
        + 'because a stop resting exactly on a visible level is the liquidity that gets taken. '
        + 'Size off the stop distance, not off conviction.');
      expect(s).not.toMatch(/\d/);
      expect(text(c)).not.toContain('ATR-scaled');
      cleanup();
    }
  });
});

describe('the foot of the tab', () => {
  it('the legend counts in the bars the levels were read at', async () => {
    const c = await show(NEW);
    expect(text(c.querySelector('.sl-legend')!)).toContain('touched inside the last 21 × 5-minute bars ·');
    expect(text(c.querySelector('.sl-legend')!)).not.toContain('sessions');
  });

  it('NEGATIVE: a daily read, or no served label, still says sessions', async () => {
    for (const levels_bar_label of ['daily', undefined]) {
      const c = await show({ ...OLD, levels_bar_label }, 'daily');
      expect(text(c.querySelector('.sl-legend')!)).toContain('touched inside the last 21 sessions ·');
      cleanup();
    }
  });

  it('an intraday frame says when its last minute printed', async () => {
    const c = await show({ ...NEW, last_minute_epoch: Date.now() / 1000 - 300 });
    expect(text(c.querySelector('.sl-asof')!)).toBe('Last minute printed 5m ago · bars through Sep 23');
  });

  it('NEGATIVE: a daily frame with a fetch time keeps its own words', async () => {
    const c = await show({ ...OLD, as_of: Date.now() / 1000 - 300, last_minute_epoch: null }, 'daily');
    expect(text(c.querySelector('.sl-asof')!)).toBe('Prices fetched 5m ago · bars through Sep 23');
  });

  it('NEGATIVE: an older intraday payload prints no age at all', async () => {
    const c = await show(OLD);
    expect(text(c.querySelector('.sl-asof')!)).toBe('bars through Sep 23');
  });

  it('read_basis prints after the legend', async () => {
    const c = await show(NEW);
    const el = screen.getByTestId('sl-read-basis');
    expect(el.textContent).toBe(BASIS);
    expect(c.querySelector('.sl-legend')!.compareDocumentPosition(el)
      & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('NEGATIVE: absent or null read_basis renders no element', async () => {
    await show(OLD);
    expect(screen.queryByTestId('sl-read-basis')).toBeNull();
    cleanup();
    await show({ ...NEW, read_basis: null });
    expect(screen.queryByTestId('sl-read-basis')).toBeNull();
  });
});

describe('Smart Money entry styles', () => {
  it('names the sweep-stop leg for what it is and leaves the other two alone', async () => {
    const c = await show(NEW);
    const names = Array.from(c.querySelectorAll('.sl-smc tbody tr td:first-child')).map((td) => td.textContent);
    expect(names).toEqual(['aggressive', 'conservative', 'aggressive · stop beyond the sweep']);
  });
});

describe('above the chart', () => {
  it('NEGATIVE: the new keys add nothing there', async () => {
    const above = (c: HTMLElement) => {
      const chart = c.querySelector('.sl-chart')!;
      const out: string[] = [];
      for (let el = chart.previousElementSibling; el; el = el.previousElementSibling) out.unshift(el.outerHTML);
      return out;
    };
    const before = above(await show(OLD));
    cleanup();
    const after = above(await show({ ...NEW, last_minute_epoch: Date.now() / 1000 - 300 }));
    expect(before.length).toBeGreaterThan(0);
    expect(after).toEqual(before);
  });
});
