/* 🥇 LukCard — the chart switch (2026-12-23, spec lukcharts rev 2 §3.7 / §4.3). Ajay: "In LUK can you give me a page
 * like Gajjalas charts. These charts are hard to follow the trend". A tile with a served `chart` block draws through
 * LukCardChart (the 👀 Watch tile); every extra under the chart is printed exactly as before. NEGATIVES: no / junk
 * `chart` → the OLD PatternChart path exactly (its 🔀 dot is there, no luk-chart); an equal live answer rebuilds nothing
 * (the embedded frame is the SAME object [C18]); a moved price does. */
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LUK_BASE, type LukTile } from '../lib/luk';
import type { CardLiveQuote } from '../lib/cardLive';
import type { GgwRow } from '../lib/gajjalaWatch';

const rows: GgwRow[] = [];
vi.mock('./GajjalaWatchTile', async (orig) => {
  const real = await orig<typeof import('./GajjalaWatchTile')>();
  return { ...real, Tile: (p: Parameters<typeof real.Tile>[0]) => { rows.push(p.row); return real.Tile(p); } };
});
vi.mock('../hooks/usePromoOriginTags', async (orig) => ({
  ...(await orig<typeof import('../hooks/usePromoOriginTags')>()),
  usePromoOriginTags: () => ({ tags: {}, measured: null }),
}));
vi.mock('../lib/ggWatchList', () => ({
  useGgwList: () => ({ phase: 'owner_only', symbols: [], busy: null, msg: null, labels: null }),
  ggwHas: () => false, ggwFold: (s: string) => s, ggwTitle: (t: string) => t, GGW_ROUTINE_STATES: [], toggleGgw: vi.fn(),
}));
vi.mock('../hooks/useSignalWatchlist', async (orig) => ({
  ...(await orig<typeof import('../hooks/useSignalWatchlist')>()),
  useSignalWatchlist: () => ({ loaded: true, symbols: [], full: false, isHeld: () => false, has: () => false, add: vi.fn(), remove: vi.fn() }),
}));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { LukCard } from './LukCard';

function memStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: () => null, get length() { return m.size; },
  };
}
beforeEach(() => {
  rows.length = 0;
  vi.stubGlobal('localStorage', memStorage());
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})));
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const bars5 = Array.from({ length: 12 }, (_, i) => ({
  t: `2026-12-23 10:${String(i * 5).padStart(2, '0')}`, o: 4, h: 4.1, l: 3.9, c: 4 + (i % 2 ? 0.02 : -0.02), v: 1000,
}));
const BLINK = { state: 'closing_in', tier: 'imminent', blink: true, closeness: 1, tf: '5m', text: 'served blink', title: 't' };
const BLOCK = {
  tf: '5m', label: '5-min', default_tf: '5m', own_title: null,
  options: [{ tf: '1d', label: 'Daily' }, { tf: '60m', label: '60-min' }, { tf: '5m', label: '5-min' }, { tf: '1m', label: '1-min' }],
  order: ['1d', '60m', '5m', '1m'], live_tfs: ['1m', '5m', '60m'], axis: null, curve_labels: {}, level_src: 'luk_ma',
  lines: [], bands: [], markers: [], legend: [{ key: '1d_ema9', tone: 'ema9', text: 'served daily 9', dist_text: null, role: 'rule' }],
  as_of_text: null, frames_path: `${LUK_BASE}/frames/HQ?setup=pullback_short`,
};
const base = (extra: Record<string, unknown> = {}): LukTile => ({
  symbol: 'HQ', href: '/sepa/HQ', setup: 'pullback_short', state: 'aplus', state_label: 'served A+', side: 'short',
  side_text: 'served side words', setup_label: 'served setup label',
  frame_text: 'served frame', trigger_text: 'served trigger 4.10', stop_text: 'served stop 3.90',
  criteria: [{ key: 'c1', label: 'served crit', ok: true, value: 'v', need: 'n' }],
  chips: { tier_text: 'served tier chip' }, bars5, read_at_text: 'served read at', ema_blink: BLINK,
  lines: [{ price: 4.1, label: 'served TRIGGER', tone: 'stop' }], ...extra,
} as LukTile);
const q = (id: string) => screen.queryByTestId(id);
const now = (price: number) => ({ price, label: 'now', session: null, add_line: true, as_of_epoch: 1, as_of: 'x' });
const quote = (price: number): CardLiveQuote => ({ bar: null, prev_t: null, now: now(price) } as CardLiveQuote);
const el = (t: LukTile, live?: CardLiveQuote) => <MemoryRouter><LukCard tile={t} live={live} nowLabels={['now']} /></MemoryRouter>;

describe('🥇 LukCard — the chart switch', () => {
  it('with a served chart → luk-chart-HQ; every extra prints exactly as before', () => {
    const { container } = render(el(base({ chart: BLOCK })));
    expect(q('luk-chart-HQ')).toBeTruthy();
    for (const id of ['luk-side-HQ', 'luk-setup-HQ', 'luk-state-HQ', 'luk-frame-HQ', 'luk-trigger-HQ', 'luk-stop-HQ', 'luk-criteria-HQ',
      'luk-crit-HQ-c1', 'luk-chips-HQ', 'luk-chip-HQ-tier_text', 'luk-read-at-HQ']) expect(q(id), id).toBeTruthy();
    const root = container.querySelector('[data-testid="luk-tile-HQ"]')!;
    expect(root.getAttribute('data-side')).toBe('short');
    expect(root.className).toContain('luk-card-short');
    expect(q('ema-blink-dot-HQ')).toBeNull();
  });

  for (const [name, junk] of [['null', null], ['an array', []], ['no tf', { ...BLOCK, tf: '' }], ['no options', { ...BLOCK, options: [] }],
    ['absent', undefined]] as const) {
    it(`NEGATIVE: chart ${name} → the OLD PatternChart path exactly`, () => {
      render(el(base(junk === undefined ? {} : { chart: junk })));
      expect(q('luk-chart-HQ')).toBeNull();
      expect(q('ema-blink-dot-HQ')).toBeTruthy();
      expect(q('luk-trigger-HQ')).toBeTruthy();
      expect(rows).toHaveLength(0);
    });
  }

  it('NEGATIVE: no bars → no chart of either kind, the head row as before', () => {
    render(el(base({ chart: BLOCK, bars5: [] })));
    expect(q('luk-chart-HQ')).toBeNull();
    expect(q('luk-tile-link-HQ')).toBeTruthy();
  });

  it('[C18] a re-render with the same tile and an EQUAL live answer → the embedded frame is the SAME object', () => {
    const t = base({ chart: BLOCK });
    const r = render(el(t, quote(4.05)));
    const first = rows[rows.length - 1].frames.find((f) => f.tf === '5m')!;
    r.rerender(el(t, quote(4.05)));
    const second = rows[rows.length - 1].frames.find((f) => f.tf === '5m')!;
    expect(rows.length).toBeGreaterThan(1);
    expect(Object.is(first, second)).toBe(true);
  });

  it('NEGATIVE [C18]: a moved live price → a new embedded frame carrying the moved now line', () => {
    const t = base({ chart: BLOCK });
    const r = render(el(t, quote(4.05)));
    const first = rows[rows.length - 1].frames.find((f) => f.tf === '5m')!;
    r.rerender(el(t, quote(4.08)));
    const second = rows[rows.length - 1].frames.find((f) => f.tf === '5m')!;
    expect(Object.is(first, second)).toBe(false);
    expect(second.tile.lines.filter((l) => l.tone === 'now').map((l) => l.price)).toEqual([4.08]);
    expect(second.tile.bars).toBe(first.tile.bars);
  });
});
