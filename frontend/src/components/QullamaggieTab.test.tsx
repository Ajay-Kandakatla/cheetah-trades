/* 🇸🇪 Qullamaggie tab (2026-12-13, qulla spec §3.8 / §4 WP-4, tests F1–F6, F9). Ajay 2026-12-13: "Once done can you
 * implement Quallmaggies strategy please" · "I need his setup with scanners and watch list and find stocks like he does
 * and find other pages where his strategies are mentioned". 🔴 outside GG; display only.
 * The component with fetch stubbed and payloads built inline (the §3.6 shape): ONE GET, the landing row, the ⓘ fold, the
 * section switch with served counts, served tiles (his 10 / 20 / 50 SMA), rule chips, the plan fold, list / EP / 5-day
 * tables in the served order, every number from the payload.
 * NEGATIVES throughout: error / empty states, no NaN / null / undefined / Infinity text, no banned word, no ★, no
 * Buy / Enter / Trade / Order button, ONE fetch over ten minutes, rows never re-sorted, a card without a tile. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import QullamaggieTab from './QullamaggieTab';
import { QL_PATH, type QlPayload, type QlWatchRow } from '../lib/qullamaggie';
import { toneColor, type CmTile } from '../lib/chartMaps';

const BANNED_RE = new RegExp(['b' + 'ounce', 'will reverse', 'expected to', 'likely to', 'predict'].join('|'), 'i');

const bars = Array.from({ length: 60 }, (_, i) => {
  const c = 20 + i * 0.2;
  const d = new Date(Date.UTC(2026, 8, 1 + i));
  return { t: d.toISOString().slice(0, 10), o: c - 0.1, h: c + 0.3, l: c - 0.3, c, v: 1_000_000 + i };
});
const curve = (tone: 'sma10' | 'sma20' | 'sma50', label: string, off: number) => ({
  tone, label, values: bars.map((b, i) => (i < 5 ? null : b.c - off)),
});
const TILE = (symbol: string): CmTile => ({
  symbol, name: `${symbol} Corp`, href: `/sepa/${symbol}?tab=supply`, bars,
  bands: [{ kind: 'base', lo: 28, hi: 31.5, label: 'base 20d' }],
  lines: [{ price: 31.5, label: 'PIVOT', tone: 'buy' }, { price: 29.9, label: '1 ADR', tone: 'stop' }],
  markers: [], stats: [{ k: 'Rules met', v: '5/5' }], why: 'leg +42% · base 20d · 3 higher lows',
  curves: [curve('sma10', '10 SMA', 0.5), curve('sma20', '20 SMA', 1), curve('sma50', '50 SMA', 2)],
});

const rule = (ok: boolean | null, tag: string) => ({ ok, tag, url: 'https://qullamaggie.com/faq/' });
const WROW = (symbol: string, extra: Partial<QlWatchRow> = {}): QlWatchRow => ({
  symbol, name: `${symbol} Corp`, as_of: '2026-12-11', close: 31.2, rules_met: 5,
  rules: {
    leg: rule(true, 'STATED'), base: rule(true, 'STATED'), higher_lows: rule(true, 'INFERRED'),
    tightening: rule(true, 'INFERRED'), surfing: rule(true, 'INFERRED'),
  },
  vol_dry: { ratio: 0.42, met: true, tag: 'VENDOR' },
  pivot: 31.5, base_low: 28, depth_pct: 11.1, adr_pct: 5.2, sma10: 30.8, sma20: 30.1, sma50: 27.4,
  ceiling: 32.82, stop_floor: 29.86, earnings: null, flags: [], in_lists: ['g3', 'g6'],
  plan: [
    { text: 'Buy the break of the opening-range high (served P1).', tag: 'STATED', url: 'https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/' },
    { text: 'Gap over the base high → the 1-minute high (served P2).', tag: 'SECONDARY', url: null },
    { text: 'He risks 0.3–0.5% of the account (served P8).', tag: 'STATED', url: 'https://qullamaggie.com/faq/' },
  ],
  ...extra,
});

const READY: QlPayload = {
  status: 'ready', tab: 'qullamaggie', label: '\u{1F1F8}\u{1F1EA} Qullamaggie', display_only: true,
  headline: '\u{1F534} Outside Gajjala — NOT MEASURED yet. Display only.',
  verdict: null, as_of: '2026-12-11', expected_as_of: '2026-12-11', stale: false,
  built_at: '2026-12-11T21:06:10-05:00', ep_date: '2026-12-11', ep_pass: 'pace',
  market: {
    symbol: 'QQQ', as_of: '2026-12-11', close: 520.1, sma_fast: 515, sma_slow: 510, above: true, rising_fast: true,
    rising_slow: true, momentum: true, line: 'QQQ 10-day above 20-day, both rising — his momentum market. (served M)',
    tag: 'STATED-T',
  },
  lists: [
    { key: 'g1', label: '1-month', lookback: 22, top_pct: 2, ranked: 5600, count: 2, over_cap: false, cap: 50,
      over_cap_line: null, filtered: { price: 4, unknown: 1, dollar_vol: 70, adr: 35 }, candidates: 112,
      rows: [
        { symbol: 'ZZZ', name: 'Zed', close: 12, gain_pct: 140.2, rank_pct: 99.9, adr_pct: 8.1, dollar_vol: 45_000_000, in_lists: ['g1'], rules_met: 2, must: false },
        { symbol: 'AAA', name: 'Aye', close: 31.2, gain_pct: 60.5, rank_pct: 98.5, adr_pct: 5.2, dollar_vol: 120_000_000, in_lists: ['g1', 'g3'], rules_met: 5, must: true },
      ], empty: 'No 1-month names on 2026-12-11 (served E1).' },
    { key: 'g3', label: '3-month', lookback: 67, top_pct: 2, ranked: 5500, count: 0, over_cap: false, cap: 50,
      over_cap_line: null, filtered: { price: 0, unknown: 0, dollar_vol: 0, adr: 0 }, candidates: 0, rows: [],
      empty: 'No 3-month names on 2026-12-11 above $1, $10M and 5% (served E3).' },
    { key: 'g6', label: '6-month', lookback: 126, top_pct: 2, ranked: 5400, count: 51, over_cap: true, cap: 50,
      over_cap_line: '51 names — more than his 50; he tightens the floors. (served OC)',
      filtered: { price: 1, unknown: 0, dollar_vol: 40, adr: 16 }, candidates: 108,
      rows: [{ symbol: 'BBB', name: 'Bee', close: 44, gain_pct: 220, rank_pct: 99.8, adr_pct: 6.3, dollar_vol: 2_100_000_000, in_lists: ['g6'], rules_met: null, must: null }],
      empty: null },
  ],
  watchlist: {
    count: 3, rules_total: 5, tile_cap: 50, empty: null,
    rows: [
      WROW('AAA'),
      WROW('CCC', {
        rules_met: 3,
        rules: {
          leg: rule(true, 'STATED'), base: rule(true, 'STATED'), higher_lows: rule(false, 'INFERRED'),
          tightening: rule(null, 'INFERRED'), surfing: rule(true, 'INFERRED'),
        },
        earnings: { date: '2026-12-15', days_to: 1, soon: true }, flags: ['earnings_soon', 'extended_last'],
      }),
      WROW('DDD', { rules_met: 4 }),
    ],
    tiles: [TILE('AAA'), TILE('CCC')],
  },
  p5: {
    gainers: { label: '5-day gainers — his parabolic short list. This app does not short. (served G)', count: 2,
      filtered: { price: 10, unknown: 2, shares: 30, dollar_vol: 40, adr: 50 }, cap_unknown: 1,
      rows: [
        { symbol: 'PPP', name: 'Pea', close: 9, g5_pct: 180, streak: 5, streak_move_pct: 150, cap: 900_000_000, size_met: false, drop_met: null, tags: ['streak'] },
        { symbol: 'QQX', name: 'Qux', close: 4, g5_pct: 120, streak: 2, streak_move_pct: 30, cap: null, size_met: null, drop_met: null, tags: [] },
      ], empty: null },
    losers: { label: '5-day losers — his parabolic reversal list. (served L)', count: 0,
      filtered: { price: 0, unknown: 0, shares: 0, dollar_vol: 0, adr: 0 }, cap_unknown: 0, rows: [],
      empty: 'No 5-day losers on 2026-12-11 (served EL).' },
  },
  ep: {
    date: '2026-12-11', pass: 'pace', built_at: '2026-12-11T10:00:12-05:00', all_gappers: 9, count: 1,
    filtered: { no_print: 3, type: 2, price: 2, no_bars: 1 },
    rows: [{
      symbol: 'EEE', name: 'Eee Bio', gap_pct: 18.4, last: 11.8, prev_close: 9.97, last_trade_et: '09:19',
      pm_shares: 800_000, adv_shares: 2_000_000, pm_vol_x: 0.4, pace_x: 1.25, pace_minutes: 20, full_by: true,
      adr_pct: 6.1, stop_cap_pct: 9.15, stop_floor: 10.72, dollar_vol: 25_000_000, g3_pct: 4.2, g6_pct: -10,
      prior_gaps: ['2026-10-02'], sales_yoy_pct: 42.1, sales_read: null,
      catalyst: { kind: 'news', date: '2026-12-11', text: 'Phase 3 met its endpoint (served C)', url: 'https://example.com/n' },
      catalyst_count: 2, earnings_today: null,
      plan: [{ text: 'Buy the break of the first 1-minute candle\u2019s high. (served EP1)', tag: 'STATED', url: 'https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/' }],
    }],
    empty: null,
  },
  counts: { universe: 5700, read: 5600, short: 60, stale: 30, suspect: 10, type_unknown: 0 },
  store: { sessions: 179, from: '2026-03-27', to: '2026-12-11', missing: [], types_complete: true, splits_complete: true },
  thresholds: {
    PRICE_MIN: 1, DVOL_MIN: 10_000_000, ADR_MIN_PCT: 5, EP_PACE_MIN: 20, EP_GAP_MIN_PCT: 10, LIST_CAP: 50,
    BASE_PRICE_MIN: 1, BASE_SHARES_MIN: 40_000, BASE_DVOL_MIN: 1_500_000, BASE_ADR_MIN: 2.2,
    RULE_KEYS: ['leg', 'base', 'higher_lows', 'tightening', 'surfing'], RULES_TOTAL: 5,
  },
  built_under: {},
  lines: {
    honesty: 'His rules, from his own pages (served H).',
    display_only: 'Display only — no alert, no lane, no order. (served DO)',
    rules: [
      { text: 'Gain = close over the lowest low (served R1).', tag: 'STATED-T', url: 'https://www.youtube.com/@qullamaggie' },
      { text: 'Base 10–42 sessions (served R2).', tag: 'INFERRED', url: null },
    ],
    sources: [
      { key: 'timeless_setups', label: 'My 3 timeless setups (served S1)', url: 'https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/', kind: 'PRIMARY', reliability: 'Highest (served RL1)' },
      { key: 'deepvue', label: 'Deepvue preset (served S2)', url: 'https://deepvue.com/', kind: 'VENDOR', reliability: 'Low (served RL2)' },
    ],
    data: ['Ranked across 5,600 US common stocks and ADRs (every age, our daily store) — his TC2000 ranks his own list. (served U)', 'Store 179 sessions (served D2).'],
    measured: ['NOT MEASURED until the study runs (served MS).'],
  },
  unread: [],
};

function stub(body: unknown, ok = true) {
  const f = vi.fn(async (_u: RequestInfo | URL, _i?: RequestInit) =>
    ({ ok, status: ok ? 200 : 500, json: async () => JSON.parse(JSON.stringify(body)) }) as unknown as Response);
  vi.stubGlobal('fetch', f);
  return f;
}
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
/* The tab's own GETs. A served tile's PatternChart reads the app's shared tag / watchlist caches (growth tags, promo
 * tags, signal-lab watchlist, Watch symbols) — house chart plumbing, once each, never this tab's payload. */
const qlCalls = (f: ReturnType<typeof stub>) => f.mock.calls.filter((c) => String(c[0]).includes(QL_PATH));
async function mount() {
  const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=qullamaggie']}><QullamaggieTab /></MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.ql-board:not([data-state="loading"])')).not.toBeNull());
  return r;
}
const pick = (r: ReturnType<typeof render>, key: string) => { fireEvent.click(r.getByTestId(`ql-sec-${key}`)); };
const outsideFold = (c: HTMLElement): string => {
  const copy = c.cloneNode(true) as HTMLElement;
  copy.querySelectorAll('details').forEach((d) => d.remove());
  return copy.textContent || '';
};
const allViews = async (r: ReturnType<typeof render>): Promise<string> => {
  let text = '';
  for (const k of ['watch', 'g1', 'g3', 'g6', 'ep', 'p5_up', 'p5_down']) {
    pick(r, k);
    text += r.container.textContent || '';
  }
  return text;
};

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); try { localStorage.clear(); } catch { /* none */ } });

describe('🇸🇪 F1 the landing row', () => {
  it('ONE GET on QL_PATH (credentials, no-store); headline chip; market line green on momentum; as-of; no stale chip', async () => {
    const f = stub(READY);
    const r = await mount();
    expect(qlCalls(f)).toHaveLength(1);
    expect(String(f.mock.calls[0][0])).toContain(QL_PATH);
    expect(f.mock.calls[0][1]).toMatchObject({ credentials: 'include', cache: 'no-store' });
    expect(r.getByTestId('ql-headline').textContent).toBe(READY.headline);
    expect(r.getByTestId('ql-market').textContent).toBe(READY.market!.line);
    expect(r.getByTestId('ql-market').getAttribute('data-tone')).toBe('go');
    expect(r.getByTestId('ql-asof').textContent).toBe('as of 2026-12-11');
    expect(r.queryByTestId('ql-stale')).toBeNull();
  });
  it('NEGATIVE: momentum false → amber; stale → the stale chip; market null → no market line', async () => {
    const p = clone(READY);
    p.market!.momentum = false;
    p.market!.line = 'QQQ 10-day under 20-day (served M2)';
    p.stale = true;
    stub(p);
    const r = await mount();
    expect(r.getByTestId('ql-market').getAttribute('data-tone')).toBe('wait');
    expect(r.getByTestId('ql-stale').textContent).toBe('stale');
    cleanup();
    const q = clone(READY);
    q.market = null;
    stub(q);
    const r2 = await mount();
    expect(r2.queryByTestId('ql-market')).toBeNull();
  });
});

describe('🇸🇪 F2 the section switch + tiles', () => {
  it('served counts on every switch; default watch', async () => {
    stub(READY);
    const r = await mount();
    const labels = ['watch', 'g1', 'g3', 'g6', 'ep', 'p5_up', 'p5_down'].map((k) => r.getByTestId(`ql-sec-${k}`).textContent);
    expect(labels).toEqual(['Watchlist (3)', '1M (2)', '3M (0)', '6M (51)', 'EP (1)', '5d ↑ (2)', '5d ↓ (0)']);
    expect(r.getByTestId('ql-sec-watch').getAttribute('aria-selected')).toBe('true');
    expect(r.queryByTestId('ql-view-watch')).not.toBeNull();
    pick(r, 'g6');
    expect(r.queryByTestId('ql-view-watch')).toBeNull();
    expect(r.queryByTestId('ql-view-g6')).not.toBeNull();
  });
  it('a served tile renders an svg with exactly three MA paths — sma10, sma20, sma50 in their tones', async () => {
    stub(READY);
    const r = await mount();
    const card = r.getByTestId('ql-card-AAA');
    expect(card.querySelector('svg')).not.toBeNull();
    const strokes = Array.from(card.querySelectorAll('svg polyline')).map((pl) => pl.getAttribute('stroke'));
    for (const tone of ['sma10', 'sma20', 'sma50'] as const) {
      expect(strokes.filter((s) => s === toneColor(tone))).toHaveLength(1);
    }
    expect(strokes).toHaveLength(3);
  });
});

describe('🇸🇪 F3 rule chips + his plan', () => {
  it('✓ / ✗ / ? from ok true / false / null with the tag in the title; rules met n/total from the payload', async () => {
    stub(READY);
    const r = await mount();
    expect(r.getByTestId('ql-met-CCC').textContent).toBe('rules met 3/5');
    expect(r.getByTestId('ql-rule-CCC-leg').textContent).toContain('✓');
    expect(r.getByTestId('ql-rule-CCC-leg').getAttribute('title')).toContain('STATED');
    expect(r.getByTestId('ql-rule-CCC-higher_lows').textContent).toContain('✗');
    expect(r.getByTestId('ql-rule-CCC-higher_lows').getAttribute('title')).toContain('INFERRED');
    expect(r.getByTestId('ql-rule-CCC-tightening').textContent).toContain('?');
    expect(r.getByTestId('ql-rule-CCC-tightening').getAttribute('data-ok')).toBe('unknown');
    const order = Array.from(r.getByTestId('ql-rules-CCC').querySelectorAll('.ql-rule')).map((e) => e.getAttribute('data-testid'));
    expect(order).toEqual(['leg', 'base', 'higher_lows', 'tightening', 'surfing'].map((k) => `ql-rule-CCC-${k}`));
  });
  it('a served total other than 5 is printed as served (no typed 5)', async () => {
    const p = clone(READY);
    p.watchlist!.rules_total = 6;
    stub(p);
    const r = await mount();
    expect(r.getByTestId('ql-met-AAA').textContent).toBe('rules met 5/6');
  });
  it('flag chips: 📅 earnings in Nd from the served days_to; ⚠ extended; none on a clean row', async () => {
    stub(READY);
    const r = await mount();
    expect(r.getByTestId('ql-flag-earn-CCC').textContent).toContain('earnings in 1d');
    expect(r.getByTestId('ql-flag-ext-CCC').textContent).toContain('extended');
    expect(r.queryByTestId('ql-flag-earn-AAA')).toBeNull();
    expect(r.queryByTestId('ql-flag-ext-AAA')).toBeNull();
  });
  it('▸ His plan is closed by default and holds every served line with its tag chip', async () => {
    stub(READY);
    const r = await mount();
    const fold = r.getByTestId('ql-plan-AAA') as HTMLDetailsElement;
    expect(fold.tagName).toBe('DETAILS');
    expect(fold.open).toBe(false);
    expect(fold.querySelector('summary')!.textContent).toBe('▸ His plan');
    const items = Array.from(fold.querySelectorAll('li'));
    expect(items).toHaveLength(3);
    READY.watchlist!.rows[0].plan!.forEach((l, i) => {
      expect(items[i].textContent).toContain(l.text);
      expect(items[i].querySelector('.ql-tag')!.textContent).toBe(l.tag);
    });
    expect(items[0].querySelector('a')!.getAttribute('href')).toBe(READY.watchlist!.rows[0].plan![0].url);
    expect(items[1].querySelector('a')).toBeNull();
  });
});

describe('🇸🇪 F4 the list header', () => {
  it('ranked, filtered and the served floors; over_cap_line only when over_cap', async () => {
    stub(READY);
    const r = await mount();
    pick(r, 'g1');
    expect(r.getByTestId('ql-list-head-g1').textContent)
      .toBe('2 listed of 5,600 ranked · filtered: 4 under $1.00 · 1 unknown · 70 under $10.0M $vol · 35 under 5% ADR');
    expect(r.queryByTestId('ql-over-cap-g1')).toBeNull();
    pick(r, 'g6');
    expect(r.getByTestId('ql-over-cap-g6').textContent).toBe(READY.lists![2].over_cap_line);
    pick(r, 'g3');
    expect(r.getByTestId('ql-empty-g3').textContent).toBe(READY.lists![1].empty);
    expect(r.queryByTestId('ql-table-g3')).toBeNull();
  });
  it('change DVOL_MIN / ADR_MIN_PCT in the payload → the header changes (no typed number)', async () => {
    const p = clone(READY);
    p.thresholds!.DVOL_MIN = 20_000_000;
    p.thresholds!.ADR_MIN_PCT = 6;
    stub(p);
    const r = await mount();
    pick(r, 'g1');
    const h = r.getByTestId('ql-list-head-g1').textContent!;
    expect(h).toContain('70 under $20.0M $vol');
    expect(h).toContain('35 under 6% ADR');
    expect(h).not.toContain('$10.0M');
  });
  it('NEGATIVE: over_cap false with a stray line → no over-cap line', async () => {
    const p = clone(READY);
    p.lists![2].over_cap = false;
    stub(p);
    const r = await mount();
    pick(r, 'g6');
    expect(r.queryByTestId('ql-over-cap-g6')).toBeNull();
  });
});

describe('🇸🇪 F5 the ⓘ fold', () => {
  it('closed by default; every served line in it; every source a link with kind + reliability', async () => {
    stub(READY);
    const r = await mount();
    const note = r.getByTestId('ql-note') as HTMLDetailsElement;
    expect(note.tagName).toBe('DETAILS');
    expect(note.open).toBe(false);
    const fold = r.getByTestId('ql-fold');
    const L = READY.lines!;
    for (const t of [L.honesty!, L.display_only!, ...L.rules!.map((x) => x.text), ...L.measured!, ...L.data!]) {
      expect(fold.textContent).toContain(t);
    }
    const links = L.sources!.map((_, i) => r.getByTestId(`ql-source-${i}`));
    L.sources!.forEach((s, i) => {
      expect(links[i].querySelector('a')!.getAttribute('href')).toBe(s.url);
      expect(links[i].querySelector('a')!.textContent).toBe(s.label);
      expect(links[i].textContent).toContain(s.kind!);
      expect(links[i].textContent).toContain(s.reliability!);
    });
    expect(r.getByTestId('ql-rule-0').querySelector('.ql-tag')!.textContent).toBe('STATED-T');
  });
  it('NEGATIVE: the universe line and every fold sentence sit in the fold, not on the landing', async () => {
    stub(READY);
    const r = await mount();
    const land = outsideFold(r.container);
    expect(land).not.toContain('Ranked across');
    expect(land).not.toContain(READY.lines!.honesty!);
    expect(land).not.toContain('served S1');
  });
});

describe('🇸🇪 EP + 5-day tables', () => {
  it('EP: as of HH:MM ET (pass); every filter count incl. type; the row; the catalyst link; the plan fold', async () => {
    stub(READY);
    const r = await mount();
    pick(r, 'ep');
    expect(r.getByTestId('ql-ep-asof').textContent).toBe('2026-12-11 as of 10:00 ET (pace)');
    const head = r.getByTestId('ql-ep-head').textContent!;
    expect(head).toContain('2 not a US common stock or ADR');
    expect(head).toContain('3 no premarket print today');
    expect(head).toContain('1 listed of 9 gapping 10%+');
    const row = r.getByTestId('ql-row-ep-EEE');
    expect(row.textContent).toContain('+18.4%');
    expect(row.textContent).toContain('1.25×');
    expect(row.textContent).toContain('0.40×');
    expect(row.textContent).toContain('9.15%');
    expect(row.textContent).toContain('2026-10-02');
    expect(row.querySelector('a[href="https://example.com/n"]')!.textContent).toBe('Phase 3 met its endpoint (served C)');
    expect(r.getByTestId('ql-table-ep').querySelector('thead')!.textContent).toContain('First 20 min × ADV');
    expect((r.getByTestId('ql-plan-EEE') as HTMLDetailsElement).open).toBe(false);
  });
  it('NEGATIVE: EP with no catalyst says "nothing on file" (never "no news"); EP null → no table', async () => {
    const p = clone(READY);
    p.ep!.rows[0].catalyst = null;
    stub(p);
    const r = await mount();
    pick(r, 'ep');
    expect(r.getByTestId('ql-row-ep-EEE').textContent).toContain('nothing on file');
    expect(r.container.textContent).not.toMatch(/no news/i);
    cleanup();
    const q = clone(READY);
    q.ep = null;
    stub(q);
    const r2 = await mount();
    expect(r2.getByTestId('ql-sec-ep').textContent).toBe('EP (—)');
    pick(r2, 'ep');
    expect(r2.queryByTestId('ql-table-ep')).toBeNull();
  });
  it('5-day: the served label, the filtered line, "n without a cached cap", rows; losers empty line', async () => {
    stub(READY);
    const r = await mount();
    pick(r, 'p5_up');
    expect(r.getByTestId('ql-p5-label-p5_up').textContent).toBe(READY.p5!.gainers!.label);
    expect(r.getByTestId('ql-cap-unknown-p5_up').textContent).toBe('1 without a cached cap');
    expect(r.getByTestId('ql-p5-head-p5_up').textContent).toContain('30 under 40,000 shares');
    expect(r.getByTestId('ql-row-p5_up-PPP').textContent).toContain('$900M');
    expect(r.getByTestId('ql-row-p5_up-QQX').textContent).toContain('—');
    pick(r, 'p5_down');
    expect(r.getByTestId('ql-p5-label-p5_down').textContent).toBe(READY.p5!.losers!.label);
    expect(r.getByTestId('ql-empty-p5_down').textContent).toBe(READY.p5!.losers!.empty);
    expect(r.queryByTestId('ql-cap-unknown-p5_down')).toBeNull();
  });
});

describe('🇸🇪 F6 NEGATIVES', () => {
  it('status "error" → the reason, no tables, no switch', async () => {
    stub({ status: 'error', reason: 'db down (served reason)', tab: 'qullamaggie' });
    const r = await mount();
    expect(r.getByTestId('ql-error').textContent).toContain('db down (served reason)');
    expect(r.container.querySelector('table')).toBeNull();
    expect(r.queryByTestId('ql-switch')).toBeNull();
  });
  it('status "empty" → the served line, no tables', async () => {
    stub({ status: 'empty', reason: 'No nightly scan yet — the first runs after 21:05 ET (served).', headline: READY.headline });
    const r = await mount();
    expect(r.getByTestId('ql-empty').textContent).toBe('No nightly scan yet — the first runs after 21:05 ET (served).');
    expect(r.container.querySelector('table')).toBeNull();
  });
  it('a failed fetch / an unknown shape → the load-failed line, never a crash', async () => {
    stub({}, false);
    const r = await mount();
    expect(r.container.textContent).toContain('Could not load the Qullamaggie tab.');
    cleanup();
    stub({ status: 'warming' });
    const r2 = await mount();
    expect(r2.container.textContent).toContain('Could not load the Qullamaggie tab.');
  });
  it('no NaN / undefined / null / Infinity text in any view, even with NaN-ish and null fields', async () => {
    const p = clone(READY) as unknown as Record<string, any>;
    p.lists[0].rows[0].gain_pct = null;
    p.lists[0].rows[0].adr_pct = 'NaN';
    p.watchlist.rows[2].rules_met = null;
    p.watchlist.rows[2].rules = null;
    p.ep.rows[0].pace_x = null;
    p.ep.rows[0].sales_yoy_pct = null;
    p.ep.filtered = null;
    p.p5.gainers.rows[0].cap = null;
    p.p5.gainers.rows[0].streak = null;
    stub(p);
    const r = await mount();
    const text = await allViews(r);
    expect(text).not.toMatch(/NaN|undefined|\bnull\b|Infinity/);
  });
  it('no banned word, no ★ glyph, no Buy / Enter / Trade / Order button, in any view', async () => {
    stub(READY);
    const r = await mount();
    const text = await allViews(r);
    expect(text).not.toMatch(BANNED_RE);
    expect(text).not.toMatch(/[★☆]/);   // his ★ is his own rating; no house watchlist star either
    expect(r.container.querySelector('.wl-btn')).toBeNull();
    for (const b of Array.from(r.container.querySelectorAll('button'))) {
      expect(b.textContent || '').not.toMatch(/\b(buy|enter|trade|order)\b/i);
    }
  });
  it('ONE fetch: ten minutes of fake time later there is still one GET of the tab, and nothing new at all', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const f = stub(READY);
    await mount();
    await act(async () => { await Promise.resolve(); });
    const before = f.mock.calls.length;
    await act(async () => { vi.advanceTimersByTime(10 * 60 * 1000); });
    expect(qlCalls(f)).toHaveLength(1);
    expect(f.mock.calls.length).toBe(before);
  });
  it('NEGATIVE: with no tile served the tab makes exactly ONE request in all', async () => {
    const p = clone(READY);
    p.watchlist!.tiles = [];
    const f = stub(p);
    await mount();
    expect(f).toHaveBeenCalledTimes(1);
  });
  it('rows given out of order render in the GIVEN order (no client sort) — cards, lists, 5-day', async () => {
    const p = clone(READY);
    p.watchlist!.rows = [p.watchlist!.rows[2], p.watchlist!.rows[0], p.watchlist!.rows[1]];
    p.lists![0].rows = [p.lists![0].rows[1], p.lists![0].rows[0]];
    p.p5!.gainers!.rows = [p.p5!.gainers!.rows[1], p.p5!.gainers!.rows[0]];
    stub(p);
    const r = await mount();
    const cards = Array.from(r.container.querySelectorAll('.ql-card')).map((c) => c.getAttribute('data-testid'));
    expect(cards).toEqual(['ql-card-DDD', 'ql-card-AAA', 'ql-card-CCC']);
    pick(r, 'g1');
    const g1 = Array.from(r.container.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid'));
    expect(g1).toEqual(['ql-row-g1-AAA', 'ql-row-g1-ZZZ']);
    pick(r, 'p5_up');
    const up = Array.from(r.container.querySelectorAll('tbody tr')).map((tr) => tr.getAttribute('data-testid'));
    expect(up).toEqual(['ql-row-p5_up-QQX', 'ql-row-p5_up-PPP']);
  });
  it('a card without a tile renders its row (chips, rules met, plan) and no svg', async () => {
    stub(READY);
    const r = await mount();
    const card = r.getByTestId('ql-card-DDD');
    expect(card.getAttribute('data-tile')).toBe('no');
    expect(card.querySelector('svg')).toBeNull();
    expect(r.getByTestId('ql-met-DDD').textContent).toBe('rules met 4/5');
    expect(r.getByTestId('ql-plan-DDD')).not.toBeNull();
  });
  it('the watchlist empty line when no row is served', async () => {
    const p = clone(READY);
    p.watchlist = { count: 0, rules_total: 5, rows: [], tiles: [], tile_cap: 50, empty: 'No names met his two must-haves on 2026-12-11 (served EW).' };
    stub(p);
    const r = await mount();
    expect(r.getByTestId('ql-empty-watch').textContent).toBe('No names met his two must-haves on 2026-12-11 (served EW).');
    expect(r.getByTestId('ql-sec-watch').textContent).toBe('Watchlist (0)');
  });
});

describe('🇸🇪 F9 430 px', () => {
  it('every table sits inside a .ql-scroll box', async () => {
    stub(READY);
    const r = await mount();
    for (const k of ['g1', 'g6', 'ep', 'p5_up']) {
      pick(r, k);
      const tables = Array.from(r.container.querySelectorAll('table'));
      expect(tables.length).toBeGreaterThan(0);
      for (const t of tables) expect(t.parentElement!.classList.contains('ql-scroll')).toBe(true);
    }
  });
  it('the stylesheet gives .ql-scroll its own sideways scroll', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const root = (globalThis as any).process?.cwd?.() || '.';
    const css: string = fs.readFileSync(`${root}/src/styles/qullamaggie.css`, 'utf8');
    expect(css).toMatch(/\.ql-scroll\s*\{[^}]*overflow-x:\s*auto/);
  });
});
