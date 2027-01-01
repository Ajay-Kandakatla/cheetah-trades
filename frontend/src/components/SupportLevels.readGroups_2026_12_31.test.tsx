/* The four tagged reads of the Support head (2026-12-31). Ajay: "visually distinguish technical direction with timeframe,
 * entry verdict and hypothetical room from actual catalyst context". Mounted WITHOUT a router, as the other head tests do. */
import { render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SupportLevels } from './SupportLevels';

vi.mock('./PatternChart', () => ({ PatternChart: ({ tile }: any) => <div data-testid="chart">{tile.symbol}</div> }));

const AT = { state: 'no_copy', tone: 'muted', text: '🔭 Analyst: Bullish (2026-12) · target not copied',
  compact: '🔭 Analyst: Bullish · not copied', title: 't', band: null, discount_pct: null, as_of: {} };

const payload = (symbol: string, over: Record<string, unknown> = {}) => ({
  symbol, name: 'Name', window: '1y', window_label: '1 year', windows: [{ key: '1y', label: '1 year', bars: 252 }],
  recent_bars: 21, last_price: 3.7, bars_used: 252, short_history: null, timeframe_bar_label: 'daily',
  tile: { symbol, href: `/sepa/${symbol}?tab=supply`, bars: [], bands: [], lines: [], markers: [], stats: [], why: 'x' },
  supports: [], overhead: [], standing_in: null, levels_capped: false, note: 'n', disclaimer: 'd',
  trend_read: { direction: 'bearish', label: 'leaning bearish', why: ['price below EMA50'] },
  signal: { action: 'WAIT' }, mood: { score: -15.4, label: 'leaning bearish' }, ...over,
});

let body: Record<string, unknown>;
beforeEach(() => {
  vi.restoreAllMocks();
  vi.stubGlobal('fetch', vi.fn((url: string) => Promise.resolve({
    ok: true, status: 200,
    json: async () => (String(url).includes('/chart-maps/support') ? body
      : String(url).includes('analyst-targets/map') ? { items: { CRML: AT } } : {}),
  })));
});
afterEach(() => vi.unstubAllGlobals());

const mount = async (symbol: string, over?: Record<string, unknown>) => {
  body = payload(symbol, over);
  render(<SupportLevels symbol={symbol} window="1y" onSymbol={() => {}} onWindow={() => {}} />);
  await waitFor(() => expect(screen.getByTestId('sl-groups')).toBeTruthy());
  return screen.getByTestId('sl-groups');
};
const items = (id: string) => screen.getByTestId(id).querySelector('.sl-group-items') as HTMLElement;

describe('the four reads are apart', () => {
  it('CRML: analyst, technical with its timeframe, entry verdict, catalyst — each in its own tagged group, in that order', async () => {
    const g = await mount('CRML');
    expect([...g.querySelectorAll('.sl-group-tag')].map((t) => t.textContent))
      .toEqual(['Analyst opinion', 'Technical', 'Entry · hypothetical room', 'Catalyst context']);
    await waitFor(() => expect(within(items('sl-group-analyst')).getByTestId('at-chip').textContent)
      .toBe('🔭 Analyst: Bullish (2026-12) · target not copied'));
    expect(screen.getByTestId('sl-trend-chip').textContent).toBe('▼ Daily trend: leaning bearish');
    expect(screen.getByTestId('sl-entry-chip').textContent).toBe('Entry verdict (daily bars): ⏸ WAIT · mood -15.4');
    expect(within(items('sl-group-catalyst')).getByTestId('catctx-chip').textContent)
      .toBe('📌 Catalysts on file: 4 company · 2 sector · 3 not confirmed');
  });

  it('NEGATIVE: a Bullish analyst chip and a catalyst count never change the technical or entry words or tones', async () => {
    await mount('CRML');
    expect(screen.getByTestId('sl-trend-chip').className).toContain('neg');
    expect(screen.getByTestId('sl-entry-chip').textContent).toContain('WAIT');
    expect(screen.getByTestId('catctx-chip').className.split(' ')).toEqual(['cm-badge', 'catctx-chip']);
    expect(items('sl-group-technical').querySelector('[data-testid=at-chip]')).toBeNull();
    expect(items('sl-group-entry').querySelector('[data-testid=catctx-chip]')).toBeNull();
  });

  it('NEGATIVE: no trend, no signal, no mood, nothing on file → empty technical and entry groups, coverage-limited catalyst', async () => {
    await mount('ZZZZ', { trend_read: { direction: 'unknown', why: ['not enough bars'] }, signal: undefined, mood: null });
    expect(screen.queryByTestId('sl-trend-chip')).toBeNull();
    expect(screen.queryByTestId('sl-entry-chip')).toBeNull();
    expect(screen.getByTestId('catctx-chip').textContent).toBe('📌 no catalyst on file (coverage is limited)');
    expect(screen.getByTestId('catctx-chip').getAttribute('href')).toBe('/sepa/ZZZZ?tab=catalyst');
  });

  it('the trend sentence names its frame', async () => {
    await mount('CRML', { timeframe_bar_label: '15-minute' });
    expect(document.querySelector('.sl-trend')!.textContent).toContain('Technical trend · 15-minute bars:');
    expect(screen.getByTestId('sl-trend-chip').textContent).toBe('▼ 15-minute trend: leaning bearish');
  });
});
