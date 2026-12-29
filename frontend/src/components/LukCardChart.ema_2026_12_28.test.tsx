/* 🥇 Luk's card and EMA 9 / 21 / 50 (2026-12-28, spec ema-overlay rev 2 §4 D). Ajay: "I like how he is looking for clustering
 * 9ema, 21 ema and 50 ema. going up or going down... Can you add all three of these please in my charts."
 *
 * The REAL Watch tile and PatternChart; only the card buttons' data reads and `fetch` are stubbed. Bars and prices are
 * invented. NEGATIVES: a switch never moves a level, the 150, the VWAP, a plan line, a band or a served row; a line that
 * was not served is never drawn; no control inside another; the served objects are never changed. */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { lukChartTile, LUK_BASE, type LukTile } from '../lib/luk';
import { LUK_FRAMES_KEY, parseLukChart } from '../lib/lukCharts';
import { EMA50_LEVEL_COLOR, type CmCurve, type CmLine } from '../lib/chartMaps';
import { EMA_OVERLAY_KEY, emaOverlayStore } from '../lib/emaOverlay';
import { EMA_TRIO } from '../lib/emaTrio';

vi.mock('../hooks/usePromoOriginTags', async (orig) => ({
  ...(await orig<typeof import('../hooks/usePromoOriginTags')>()), usePromoOriginTags: () => ({ tags: {}, measured: null }),
}));
vi.mock('../lib/ggWatchList', () => ({
  useGgwList: () => ({ phase: 'ok', symbols: [], busy: null, msg: null, labels: { add: 'a', remove: 'r', add_title: 'a', remove_title: 'r' } }),
  ggwHas: () => false, ggwFold: (s: string) => (s || '').toUpperCase(), ggwTitle: (t: string, s: string) => `${t} ${s}`,
  GGW_ROUTINE_STATES: ['added', 'removed'], toggleGgw: vi.fn(),
}));
vi.mock('../hooks/useSignalWatchlist', async (orig) => ({
  ...(await orig<typeof import('../hooks/useSignalWatchlist')>()),
  useSignalWatchlist: () => ({ loaded: true, symbols: [], full: false, isHeld: () => false, has: () => false, add: vi.fn(), remove: vi.fn() }),
}));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
import { LukCardChart } from './LukCardChart';

function memStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => [...m.keys()][i] ?? null,
    get length() { return m.size; },
  };
}

const ORANGE = EMA_TRIO.find((s) => s.tone === 'ema50')!.color;
const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
const mk = (n: number, at: (i: number) => string) => Array.from({ length: n }, (_, i) => {
  const c = 10.2 + (i % 3) * 0.05;
  return { t: at(i), o: c, h: i === 4 ? 10.6 : c + 0.05, l: i === 7 ? 9.9 : c - 0.05, c, v: 1000 };
});
const line = (tone: string, label: string, v: number, n: number) => ({ tone, label, values: Array.from({ length: n }, () => v) }) as CmCurve;
const BARS5 = mk(20, (i) => `2026-12-28 ${hhmm(575 + i * 5)}`);
const LEVEL: CmLine = { price: 10.5, label: 'daily 50 EMA 10.50', tone: 'ema50', text: '10.50', src: 'luk_ma' };
const OPTIONS = [{ tf: '1d', label: 'Daily' }, { tf: '60m', label: '60-min' }, { tf: '5m', label: '5-min' }, { tf: '1m', label: '1-min' }];

const luk = (over: Record<string, unknown> = {}, chartOver: Record<string, unknown> = {}): LukTile => {
  const s = String(over.symbol ?? 'LCFY');
  return {
    symbol: s, href: `/sepa/${s}`, setup: 'pullback_short', state: 'aplus', state_label: 'A+', bars5: BARS5,
    curves5: [line('ema9', '9 EMA', 10.25, 20), line('ema21', '21 EMA', 10.3, 20)],
    ema_overlay: [line('ema50', '5-min 50 EMA', 10.12, 20)],
    lines: [{ price: 10.45, label: 'TRIGGER 10.45', tone: 'buy' }, { price: 10.02, label: 'STOP 10.02', tone: 'stop' }],
    markers: [], as_of_bar_t5: '2026-12-28 11:10',
    chart: {
      tf: '5m', label: '5-min', default_tf: '5m', own_title: null, options: OPTIONS, order: OPTIONS.map((o) => o.tf), live_tfs: ['1m', '5m', '60m'],
      axis: null, curve_labels: { ema9: '5-min 9 EMA', ema21: '5-min 21 EMA' }, level_src: 'luk_ma', lines: [LEVEL],
      bands: [{ kind: 'neutral', lo: 10.05, hi: 10.15, label: 'yesterday 10.05–10.15' }], markers: [],
      legend: [{ key: '1d_ema50', tone: 'ema50', text: 'daily 50 EMA 10.50', dist_text: null, role: 'rule' },
        { key: '1d_ema9', tone: 'ema9', text: 'daily 9 EMA 10.60', dist_text: null, role: 'tier' }],
      as_of_text: 'as of the last close', frames_path: `${LUK_BASE}/frames/${s}?setup=pullback_short`, ...chartOver,
    },
    ...over,
  } as unknown as LukTile;
};
/** The frames GET, as the backend serves it: the minute and hourly 50 beside the curves, the Daily 50 inside them. */
const served = (tf: string) => {
  const n = 60;
  const bars = mk(n, (i) => (tf === '1d' ? `2026-${i < 30 ? '10' : '11'}-${String((i % 30) + 1).padStart(2, '0')}` : `2026-12-28 ${hhmm(575 + i)}`));
  const base = { '1d': 10.1, '60m': 10.2, '1m': 10.3 }[tf]!;
  const word = { '1d': 'daily', '60m': 'hourly', '1m': '1-min' }[tf]!;
  const curves = [line('ema9', `${word} 9 EMA`, base, n), line('ema21', `${word} 21 EMA`, base + 0.01, n)];
  const l50 = line('ema50', `${word} 50 EMA`, base + 0.02, n);
  const extra = tf === '1d' ? { curves: [...curves, l50, line('ema150', 'daily 150 EMA', base + 0.03, n)] }
    : { curves: tf === '1m' ? [...curves, line('vwap', 'anchored VWAP', 10.15, n)] : curves, ema_overlay: [l50] };
  return { tf, label: OPTIONS.find((o) => o.tf === tf)!.label, tile: { symbol: 'LCFY', href: '', bars, markers: [], lines: [], bands: [], stats: [], why: '', ...extra }, axis: null };
};

let store = memStorage();
beforeEach(() => {
  store = memStorage();
  vi.stubGlobal('localStorage', store);
  emaOverlayStore.resetForTests();
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const tfs = decodeURIComponent(new URL(String(url), 'http://x').searchParams.get('tfs') ?? '').split(',').filter(Boolean);
    return { ok: true, status: 200, json: async () => ({ state: 'ok', tfs, bar_t5: '2026-12-28 11:10', frames: tfs.map(served), embedded_lines: null, embedded_axis: null, legend: [] }) };
  }));
});
afterEach(() => { vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const el = (t: LukTile, lines?: CmLine[]) => {
  const c = lukChartTile(t);
  return <LukCardChart key={t.symbol} tile={t} chart={lines ? { ...c, lines: [...(c.lines ?? []), ...lines] } : c} block={parseLukChart(t.chart)!} />;
};
const mount = (...ts: LukTile[]) => render(<MemoryRouter>{ts.map((t) => el(t))}</MemoryRouter>);
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 5)); });
const frame = (tf: string, root: HTMLElement = screen.getByTestId('luk-chart-LCFY')) => within(root).getByTestId(`ggw-frame-LCFY-${tf}`);
/** The EMA lines drawn on one frame, bottom to top. */
const emas = (root: Element) => [...root.querySelectorAll('g.pc-ema-bold polyline')].map((p) => p.getAttribute('data-tone'));
const legend = (sym = 'LCFY') => screen.getByTestId(`ema-legend-${sym}`);
const chips = (sym = 'LCFY') => within(legend(sym)).getAllByRole('button').map((b) => b.textContent);
const tap = (name: RegExp, sym = 'LCFY') => fireEvent.click(within(legend(sym)).getAllByRole('button', { name })[0]);
const texts = (root: Element) => [...root.querySelectorAll('svg text')].map((t) => t.textContent || '');

describe('all three lines on every frame, on by default', () => {
  it('Daily, 60-min, 5-min and 1-min: one line per tone each, and each frame\'s own values', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,60m,5m,1m');
    mount(luk());
    await waitFor(() => expect(frame('1m')).toBeTruthy());
    for (const tf of ['1d', '60m', '5m', '1m']) expect(emas(frame(tf)), tf).toEqual(['ema50', 'ema21', 'ema9']);
    expect(chips()).toEqual([
      'Daily EMA 9 10.10', 'Daily EMA 21 10.11', 'Daily EMA 50 10.12', '60-min EMA 9 10.20', '60-min EMA 21 10.21', '60-min EMA 50 10.22',
      '5-min EMA 9 10.25', '5-min EMA 21 10.30', '5-min EMA 50 10.12', '1-min EMA 9 10.30', '1-min EMA 21 10.31', '1-min EMA 50 10.32',
    ]);
    expect(legend().querySelector('.ema-note')).toBeNull();
  });
  it('the chips name only the frames drawn: the 5-min face alone, then Daily beside it, then without it', async () => {
    mount(luk());
    expect(chips()).toEqual(['5-min EMA 9 10.25', '5-min EMA 21 10.30', '5-min EMA 50 10.12']);
    fireEvent.click(screen.getByTestId('luk-frames-LCFY-btn'));
    fireEvent.click(screen.getByTestId('luk-frames-LCFY-1d'));
    await waitFor(() => expect(chips()).toHaveLength(6));
    expect(chips()[2]).toBe('Daily EMA 50 10.12');
    fireEvent.click(screen.getByTestId('luk-frames-LCFY-1d'));
    expect(chips()).toEqual(['5-min EMA 9 10.25', '5-min EMA 21 10.30', '5-min EMA 50 10.12']);
  });
  it('the legend sits between the tile and the served averages', () => {
    mount(luk());
    const kids = [...screen.getByTestId('luk-chart-LCFY').children];
    expect(kids.indexOf(legend())).toBe(kids.indexOf(screen.getByTestId('luk-ma-legend-LCFY')) - 1);
    expect(kids.indexOf(legend())).toBeGreaterThan(0);
  });
});

describe('the 5-min 50 beside the flat daily 50', () => {
  it('one solid orange curve, one dashed blue level; the legend swatch wears the level\'s look', () => {
    mount(luk());
    const f5 = frame('5m');
    const curve = [...f5.querySelectorAll('polyline[data-tone="ema50"]')];
    const level = [...f5.querySelectorAll('line[data-tone="ema50"]')];
    expect(curve.map((p) => [p.getAttribute('stroke'), p.getAttribute('stroke-dasharray')])).toEqual([[ORANGE, null]]);
    expect(level.map((l) => l.getAttribute('stroke'))).toEqual([EMA50_LEVEL_COLOR]);
    expect(level[0].getAttribute('stroke-dasharray')).toBeTruthy();
    const sw = (key: string) => screen.getByTestId('luk-ma-legend-LCFY').querySelector(`li[data-key="${key}"] .luk-ma-swatch`) as HTMLElement;
    expect(sw('1d_ema50').className).toBe('luk-ma-swatch luk-ma-swatch--level');
    expect(sw('1d_ema50').style.background).toBe(EMA50_LEVEL_COLOR);
    expect(sw('1d_ema9').className).toBe('luk-ma-swatch');       // NEGATIVE: the other rows keep their swatch
  });
  it('NEGATIVE: no label and no chip is a bare "50"; each says which frame', () => {
    mount(luk());
    const fifty = [...texts(frame('5m')), ...chips()].filter((t) => /\b50\b(?!\.)/.test(t) && /EMA/.test(t));
    expect(fifty.length).toBeGreaterThan(1);
    for (const t of fifty) expect(t).toMatch(/^(5-min|daily) /);
  });
  it('a crowded gutter: the chip still reads the value', () => {
    const near = luk({
      lines: [{ price: 10.24, label: 'TRIGGER 10.24', tone: 'buy' }, { price: 10.18, label: 'STOP 10.18', tone: 'stop' }],
      curves5: [line('ema9', '9 EMA', 10.21, 20), line('ema21', '21 EMA', 10.2, 20)], ema_overlay: [line('ema50', '5-min 50 EMA', 10.22, 20)],
    }, { lines: [{ ...LEVEL, price: 10.23, label: 'daily 50 EMA 10.23' }] });
    render(<MemoryRouter>{el(near, [{ price: 10.2, label: 'now', tone: 'now' }])}</MemoryRouter>);
    expect(chips()).toContain('5-min EMA 50 10.22');
    expect(emas(frame('5m'))).toContain('ema50');
  });
});

describe('switching the 50 off', () => {
  it('takes the curve off every frame and nothing else', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,60m,5m,1m');
    mount(luk());
    await waitFor(() => expect(frame('1m')).toBeTruthy());
    const rest = () => {
      const c = screen.getByTestId('luk-chart-LCFY');
      return {
        flat: [...c.querySelectorAll('svg line[data-tone]')].map((l) => [l.getAttribute('data-tone'), l.getAttribute('y1'), l.getAttribute('stroke')]),
        vwap: [...c.querySelectorAll('polyline.pc-vwap')].map((p) => p.getAttribute('points')),
        thin: [...c.querySelectorAll('polyline:not([data-tone])')].length,
        rects: [...c.querySelectorAll('svg rect')].map((r) => [r.getAttribute('fill'), r.getAttribute('y'), r.getAttribute('height')]),   // bands and candles
        served: screen.getByTestId('luk-ma-legend-LCFY').innerHTML,
      };
    };
    const before = rest();
    expect(before.flat.map((x) => x[0])).toEqual(expect.arrayContaining(['ema50', 'buy', 'stop']));
    expect(before.vwap).toHaveLength(1);
    expect(before.thin).toBeGreaterThan(0);                       // the 150
    tap(/^5-min EMA 50/);
    for (const tf of ['1d', '60m', '5m', '1m']) expect(emas(frame(tf)), tf).toEqual(['ema21', 'ema9']);
    expect(rest()).toEqual(before);
    expect(chips().filter((c) => /EMA 50/.test(c!))).toEqual(['Daily EMA 50 10.12', '60-min EMA 50 10.22', '5-min EMA 50 10.12', '1-min EMA 50 10.32']);   // addendum 2: the number stays
    tap(/^Daily EMA 50/);
    expect(emas(frame('5m'))).toEqual(['ema50', 'ema21', 'ema9']);
  });
  it('one choice for every 🥇 card, kept for the next visit, and no other chart\'s choice is written', () => {
    const r = mount(luk(), luk({ symbol: 'ZZZZ' }));
    tap(/EMA 21/);
    expect(chips('ZZZZ')).toEqual(['5-min EMA 9 10.25', '5-min EMA 21 10.30', '5-min EMA 50 10.12']);
    expect(JSON.parse(store.getItem(EMA_OVERLAY_KEY)!)).toEqual({ luk: [9, 50] });
    r.unmount();
    mount(luk());
    expect(emas(frame('5m'))).toEqual(['ema50', 'ema9']);
  });
  it('⤢ draws the same choice', async () => {
    mount(luk());
    tap(/EMA 50/);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-LCFY'));
    const st = await screen.findByTestId('ggw-stretch');
    await waitFor(() => expect(within(st).getByTestId('ggw-frame-LCFY-60m')).toBeTruthy());
    for (const tf of ['1d', '60m', '5m', '1m']) expect(emas(frame(tf, st)), tf).toEqual(['ema21', 'ema9']);
  });
});

describe('NEGATIVES', () => {
  it('no 50 served: no line, one plain note, the 9 and 21 still drawn', () => {
    mount(luk({ ema_overlay: null }));
    expect(emas(frame('5m'))).toEqual(['ema21', 'ema9']);
    expect(chips()[2]).toBe('5-min EMA 50');
    expect([...legend().querySelectorAll('.ema-note')].map((n) => n.textContent)).toEqual(['5-min EMA 50: not enough history stored for this chart']);
  });
  it('a 50 served twice (in curves and beside them) is one line', () => {
    mount(luk({ curves5: [line('ema9', 'a', 10.25, 20), line('ema21', 'b', 10.3, 20), line('ema50', 'c', 10.1, 20)] }));
    expect(emas(frame('5m'))).toEqual(['ema50', 'ema21', 'ema9']);
    expect(chips()[2]).toBe('5-min EMA 50 10.10');
  });
  it('a newer served 50 on the same bars is drawn (the frame is built again)', () => {
    const t = luk();
    const c = lukChartTile(t);
    const block = parseLukChart(t.chart)!;
    const at = (v: number) => <MemoryRouter><LukCardChart tile={t} chart={{ ...c, ema_overlay: [line('ema50', '5-min 50 EMA', v, 20)] }} block={block} /></MemoryRouter>;
    const r = render(at(10.12));
    r.rerender(at(10.15));
    expect(chips()[2]).toBe('5-min EMA 50 10.15');
  });
  it('lukChartTile hands the served lines over as they are; a card without them gets no new key; nothing served is changed', async () => {
    const t = luk();
    const was = JSON.stringify(t);
    expect(lukChartTile(t).ema_overlay).toBe(t.ema_overlay);
    expect('ema_overlay' in lukChartTile(luk({ ema_overlay: null }))).toBe(false);
    mount(t);
    tap(/EMA 9/);
    await flush();
    expect(JSON.stringify(t)).toBe(was);
  });
  it('no control sits inside another, and the chips say nothing about direction', () => {
    mount(luk());
    expect(screen.getByTestId('luk-chart-LCFY').querySelector(':is(a, button) :is(a, button)')).toBeNull();
    expect(legend().textContent).not.toMatch(/ris|fall|cluster|bull|bear|slope|above|below|up|down/i);
  });
});
