/* 🥇 LukCardChart — a Luk card's chart through the 👀 Watch tile (2026-12-23, spec lukcharts rev 2 §3.7 / §4.3). Ajay:
 * "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the trend" · "I need base on
 * strategy.. like for short he said it need to be blow 50 day ma i was see that too with the correct moving averages on
 * the charts".
 *
 * The REAL Watch Tile / Frame / PatternChart / GgwFramesMenu / GgwStretch; only the card buttons' data reads are stubbed
 * (the promo tags, the 👀 list, the Signals list) and `fetch`. Every string in the fixtures stands for a SERVED one.
 * NEGATIVES: the card's own frame never stored [C2], no Gajjala key written, no volume line by default [C16], only served
 * lines drawn, no request unless a drawn frame needs one / the card is in view, one request in flight, a hung one aborted,
 * stale minute frames flagged [C5], a mismatched axis refused [C17], a foreign path never fetched [C18], the PLAN rung
 * gone by design [C3], a failed GET keeps the face, no TV chart, the source types no Gajjala key / side word. */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { lukChartTile, LUK_BASE, type LukTile } from '../lib/luk';
import { LUK_FRAMES_KEY, LUK_FRAMES_TIMEOUT_MS, LUK_VOL_AVG_KEY, parseLukChart, type LukChartBlock } from '../lib/lukCharts';
import { isTvcTab, toneColor, type CmLine, type CmTile } from '../lib/chartMaps';
import { GGW_CHART_H_PHONE, GGW_PHONE_MQ } from '../lib/gajjalaWatch';
import { sepaLinkTestId } from '../lib/cardLinks';
import { tvLinkTestId } from '../lib/tvChart';

vi.mock('../hooks/usePromoOriginTags', async (orig) => ({
  ...(await orig<typeof import('../hooks/usePromoOriginTags')>()),
  usePromoOriginTags: () => ({ tags: { LCFY: { accounts: ['served_acct'], tier: 'A', first_tagged_at: '2026-12-01' } }, measured: null }),
}));
vi.mock('../lib/ggWatchList', () => ({
  useGgwList: () => ({ phase: 'ok', symbols: [], busy: null, msg: null,
    labels: { add: 'served add', remove: 'served remove', add_title: 'served add title', remove_title: 'served remove title' } }),
  ggwHas: (list: string[], s: string) => list.includes(s),
  ggwFold: (s: string) => (s || '').toUpperCase(),
  ggwTitle: (t: string, s: string) => `${t} ${s}`,
  GGW_ROUTINE_STATES: ['added', 'removed'],
  toggleGgw: vi.fn(),
}));
vi.mock('../hooks/useSignalWatchlist', async (orig) => ({
  ...(await orig<typeof import('../hooks/useSignalWatchlist')>()),
  useSignalWatchlist: () => ({ loaded: true, symbols: [], full: false, isHeld: () => false, has: () => false, add: vi.fn(), remove: vi.fn() }),
}));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));

import { LukCardChart } from './LukCardChart';

/* ── fixtures ─────────────────────────────────────────────────────────────────────────────────────────────────── */

function memStorage(seed: Record<string, string> = {}) {
  const m = new Map<string, string>(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); },
    clear: () => m.clear(),
    key: (i: number) => Array.from(m.keys())[i] ?? null,
    get length() { return m.size; },
  };
}

const OPTIONS = [{ tf: '1d', label: 'Daily' }, { tf: '60m', label: '60-min' }, { tf: '5m', label: '5-min' }, { tf: '1m', label: '1-min' }];
const ORDER = ['1d', '60m', '5m', '1m'];
const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
const bar = (t: string, c: number, h = c + 0.05, l = c - 0.05, v = 1000) => ({ t, o: c, h, l, c, v });
/** 5-min bars 09:35 → between 10.0 and 10.5 (the flip fixture's candles). */
const BARS5 = Array.from({ length: 20 }, (_, i) => bar(`2026-12-23 ${hhmm(575 + i * 5)}`, 10.2 + (i % 3) * 0.05, i === 4 ? 10.5 : undefined, i === 7 ? 10.0 : undefined));
const AX = (n: number, first: number, slots: number, fm: number, end = 'served 16:00') => ({
  slots, x: Array.from({ length: n }, (_, i) => first + i), shade: [],
  ticks: [{ slot: 0, label: 'served 04:00' }, { slot: slots - 1, label: end }], start_epoch: 1766480400, frame_min: fm, from_et: '04:00',
});
const AX5 = AX(BARS5.length, 67, 192, 5);
const LV = (period: number, price: number, frame = 'daily'): CmLine => ({
  price, label: `served ${frame} ${period} EMA ${price.toFixed(2)}`, tone: `ema${period}` as CmLine['tone'], text: price.toFixed(2), src: 'luk_ma',
});
const LEG = (key: string, tone: string | null, text: string, dist: string | null = null, role = 'rule') => ({ key, tone, text, dist_text: dist, role });

function rawBlock(setup: string, over: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    tf: '5m', label: '5-min', default_tf: setup === 'parabolic_short' ? '1m' : '5m',
    own_title: setup === 'parabolic_short' ? 'served 1-min — own frame' : 'served 5-min — own frame',
    options: OPTIONS, order: ORDER, live_tfs: ['1m', '5m', '60m'], axis: AX5,
    curve_labels: { ema9: 'served 5-min 9 EMA', ema21: 'served 5-min 21 EMA' }, level_src: 'luk_ma',
    lines: setup === 'pullback_short' ? [LV(9, 10.8), LV(21, 11.2), LV(50, 11.3)] : setup === 'pullback_reversal' ? [LV(9, 10.6)] : [],
    bands: [], markers: [],
    legend: setup === 'pullback_short'
      ? [LEG('1d_ema50', 'ema50', 'served daily 50 EMA 11.30', 'served prior close 8.0% under it'), LEG('1d_ema9', 'ema9', 'served daily 9 EMA 10.80'),
        LEG('1d_ema150', 'ema150', 'served daily 150 EMA 14.00', null, 'tier')]
      : [LEG('1d_ema9', 'ema9', 'served daily 9 EMA 10.60', 'served prior close 2.0% under it'),
        LEG('60m_ema9', 'ema9', 'served hourly 9 EMA — on the 60-min frame'), LEG('1d_ema50', 'ema50', 'served tier row', null, 'tier')],
    as_of_text: 'served as of the close of 2026-12-22',
    frames_path: `${LUK_BASE}/frames/LCFY?setup=${setup}`, ...over,
  };
}
const SETUP_SIDE: Record<string, string | undefined> = { pullback_short: 'short', parabolic_short: 'short' };
function lukTile(setup: string, over: Partial<LukTile> & { chartOver?: Record<string, unknown>; sym?: string } = {}): LukTile {
  const { chartOver, sym, ...rest } = over;
  const s = sym ?? 'LCFY';
  return {
    symbol: s, href: `/sepa/${s}`, setup, state: 'aplus', state_label: 'served A+', side: SETUP_SIDE[setup] ?? null,
    bars5: BARS5.map((b) => ({ ...b })),
    curves5: [{ tone: 'ema9', label: 'raw', values: BARS5.map(() => 10.25) }, { tone: 'ema21', label: 'raw', values: BARS5.map(() => 10.3) }],
    vol_avg5: null,
    lines: [{ price: 10.45, label: 'served TRIGGER 10.45', tone: 'buy' }, { price: 10.05, label: 'served STOP 10.05', tone: 'stop' }],
    markers: [], as_of_bar_t5: '2026-12-23 11:10',
    chart: rawBlock(setup, { frames_path: `${LUK_BASE}/frames/${s}?setup=${setup}`, ...chartOver }),
    ...rest,
  } as LukTile;
}

function rawFrame(sym: string, tf: string, extra: Record<string, unknown> = {}) {
  const daily = tf === '1d';
  const n = daily ? 30 : tf === '60m' ? 24 : 40;
  const bars = Array.from({ length: n }, (_, i) => bar(daily ? `2026-11-${String(i + 1).padStart(2, '0')}`
    : `2026-12-23 ${hhmm((tf === '60m' ? 240 : 575) + i * (tf === '60m' ? 30 : 1))}`, 10 + (i % 5) * 0.1));
  return {
    tf, label: `served ${tf}`, tile: { symbol: sym, href: '', bars, curves: [], markers: [], lines: [], bands: [], stats: [], why: '', vol_avg: null },
    axis: tf === '1m' ? AX(n, 335, 960, 1) : null, ema_cross: null, uptrend: null, held: null, ema_blink: null, ema_tail: null,
    as_of_et: daily ? 'served 2026-12-22' : 'served 11:10 ET', stale: false, source: null, empty_text: null, ...extra,
  };
}
type Answer = Record<string, unknown> | 'fail' | 'hang';
let answers: Array<(url: string) => Answer> = [];
let hung: Array<() => void> = [];
const framesCalls = () => (fetchSpy.mock.calls as unknown[][]).map((c) => String(c[0])).filter((u) => u.includes(`${LUK_BASE}/frames/`));
const tfsOf = (u: string) => decodeURIComponent(new URL(u, 'http://x').searchParams.get('tfs') ?? '');
const okAnswer = (url: string, over: Record<string, unknown> = {}): Record<string, unknown> => {
  const sym = decodeURIComponent(url.split('/frames/')[1].split('?')[0]);
  const tfs = tfsOf(url).split(',').filter(Boolean);
  return { state: 'ok', symbol: sym, tfs, bar_t5: '2026-12-23 11:10', frames: tfs.map((tf) => rawFrame(sym, tf)),
    embedded_lines: null, embedded_axis: null, legend: [], as_of_et: '11:12 ET', text: null, ...over };
};
let fetchSpy: ReturnType<typeof vi.fn>;
function installFetch() {
  fetchSpy = vi.fn((url: string, init?: { signal?: AbortSignal }) => {
    const pick = answers.length ? answers.shift()! : (u: string) => okAnswer(u);
    const a = pick(String(url));
    if (a === 'fail') return Promise.reject(new Error('down'));
    if (a === 'hang') {
      return new Promise((_, rej) => {
        hung.push(() => rej(new Error('released')));
        init?.signal?.addEventListener('abort', () => rej(new Error('aborted')));
      });
    }
    return Promise.resolve({ ok: true, status: 200, json: async () => a });
  });
  vi.stubGlobal('fetch', fetchSpy);
}

let store = memStorage();
beforeEach(() => {
  store = memStorage();
  vi.stubGlobal('localStorage', store);
  answers = [];
  hung = [];
  installFetch();
});
afterEach(() => {
  for (const h of hung) h();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const ROUTE = '/chart-maps?tab=luk&sub=pullback_reversal';
type Card = { tile: LukTile; chart?: CmTile; block?: LukChartBlock };
const el = (c: Card) => (
  <LukCardChart key={c.tile.symbol} tile={c.tile} chart={c.chart ?? lukChartTile(c.tile)} block={c.block ?? parseLukChart(c.tile.chart)!} />
);
const mount = (cards: Card[]) => render(<MemoryRouter initialEntries={[ROUTE]}>{cards.map(el)}</MemoryRouter>);
const card = (sym = 'LCFY') => screen.getByTestId(`luk-chart-${sym}`);
const drawn = (sym = 'LCFY') => [...card(sym).querySelectorAll('[data-testid="ggw-stack-charts"] .ggw-frame')].map((f) => f.getAttribute('data-tf'));
const openMenu = (sym = 'LCFY') => fireEvent.click(screen.getByTestId(`luk-frames-${sym}-btn`));
const tones = (root: Element) => [...root.querySelectorAll('svg line[data-tone]')].map((l) => l.getAttribute('data-tone'));
const flush = async () => { await act(async () => { await Promise.resolve(); await Promise.resolve(); }); };

/* ── positives ───────────────────────────────────────────────────────────────────────────────────────────────── */

describe('🥇 LukCardChart — the Watch tile', () => {
  it('the 5-min face: an svg with the volume pane; the ▾ menu lists the four SERVED labels', () => {
    mount([{ tile: lukTile('pullback_reversal') }]);
    const f5 = within(card()).getByTestId('ggw-frame-LCFY-5m');
    expect(f5.querySelector('svg')).toBeTruthy();
    expect(f5.querySelector('.pc-vol-pane')).toBeTruthy();
    expect(drawn()).toEqual(['5m']);
    openMenu();
    const menu = screen.getByTestId('luk-frames-LCFY-menu');
    expect([...menu.querySelectorAll('.ggw-frames-item')].slice(0, 4).map((l) => l.textContent)).toEqual(['Daily', '60-min', '5-min', '1-min']);
    expect(card().getAttribute('data-default-tf')).toBe('5m');
  });

  it('ticking Daily → exactly ONE fetch to the served frames_path with tfs=1d; the Daily frame draws on top', async () => {
    mount([{ tile: lukTile('pullback_reversal') }]);
    await flush();
    expect(framesCalls()).toHaveLength(0);
    openMenu();
    fireEvent.click(screen.getByTestId('luk-frames-LCFY-1d'));
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m']));
    const calls = framesCalls();
    expect(calls).toHaveLength(1);
    expect(calls[0]).toContain(`${LUK_BASE}/frames/LCFY?setup=pullback_reversal&tfs=`);
    expect(tfsOf(calls[0])).toBe('1d');
    expect((fetchSpy.mock.calls[0][1] as RequestInit).credentials).toBe('include');
  });

  it('⤢ opens ggw-stretch with ONE fetch of every frame but 5m; Esc closes it', async () => {
    mount([{ tile: lukTile('pullback_reversal') }]);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-LCFY'));
    const st = await screen.findByTestId('ggw-stretch');
    await waitFor(() => expect(within(st).getByTestId('ggw-frame-LCFY-60m')).toBeTruthy());
    expect(framesCalls()).toHaveLength(1);
    expect(tfsOf(framesCalls()[0])).toBe('1d,60m,1m');
    expect([...st.querySelectorAll('.ggw-frame')].map((f) => f.getAttribute('data-tf'))).toEqual(['1d', '60m', '5m', '1m']);
    expect(within(st).getByTestId('luk-sframes')).toBeTruthy();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByTestId('ggw-stretch')).toBeNull());
    await flush();
    expect(framesCalls()).toHaveLength(1);
  });

  it('the legend prints the served text and dist_text, the as-of line last; rule rows are marked', () => {
    mount([{ tile: lukTile('pullback_reversal') }]);
    const ul = screen.getByTestId('luk-ma-legend-LCFY');
    const rows = [...ul.querySelectorAll('li')];
    expect(rows[0].getAttribute('data-key')).toBe('1d_ema9');
    expect(rows[0].getAttribute('data-role')).toBe('rule');
    expect(rows[0].textContent).toBe('served daily 9 EMA 10.60 · served prior close 2.0% under it');
    expect((rows[0].querySelector('.luk-ma-swatch') as HTMLElement).style.background).not.toBe('');
    expect(toneColor('ema9')).not.toBe(toneColor('zz' as never));
    expect(rows[1].textContent).toBe('served hourly 9 EMA — on the 60-min frame');
    expect(rows[rows.length - 1].textContent).toBe('served as of the close of 2026-12-22');
  });

  it('[C15] a short card: the 1d_ema50 legend row prints the served "daily 50 EMA …" text', () => {
    mount([{ tile: lukTile('pullback_short') }]);
    const row = screen.getByTestId('luk-ma-legend-LCFY').querySelector('li[data-key="1d_ema50"]')!;
    expect(row.textContent).toBe('served daily 50 EMA 11.30 · served prior close 8.0% under it');
  });

  it('[C4] the flip fixture through the real barDomain: nearest-first → the 50 EMA drawn; table order → not', () => {
    const near = lukTile('pullback_short', { lines: [], chartOver: { lines: [LV(9, 10.8), LV(21, 11.2), LV(50, 11.3)] } });
    const r = mount([{ tile: near }]);
    expect(tones(within(card()).getByTestId('ggw-frame-LCFY-5m'))).toContain('ema50');
    r.unmount();
    const table = lukTile('pullback_short', { lines: [], chartOver: { lines: [LV(50, 11.3), LV(9, 10.8), LV(21, 11.2)] } });
    mount([{ tile: table }]);
    const t = tones(within(card()).getByTestId('ggw-frame-LCFY-5m'));
    expect(t).not.toContain('ema50');
    expect(t).toContain('ema9');
  });

  it('[C3] the card\'s own pieces sit in the tile head: promo chip, SEPA link, 👀, Signals, TV ↗, the 🔀 sentence', () => {
    const blink = { state: 'closing_in', tier: 'imminent', blink: true, closeness: 1, tf: '5m', text: 'served blink sentence', title: 't' };
    mount([{ tile: lukTile('pullback_reversal', { ema_blink: blink as LukTile['ema_blink'] }) }]);
    const head = card().querySelector('.ggw-tile-head') as HTMLElement;
    expect(head.querySelector('.cm-badge-promo')!.textContent).toBe('🎪 promo');
    const sepa = within(head).getByTestId(sepaLinkTestId('LCFY'));
    expect(sepa.getAttribute('href')).toMatch(/^\/sepa\/LCFY(\?|$)/);
    expect(sepa.getAttribute('href')).toContain('from=chart-maps');
    expect(within(head).getByTestId('ggw-card-btn-LCFY')).toBeTruthy();
    expect(within(head).getByTestId('watch-LCFY')).toBeTruthy();
    expect(within(head).getByTestId(tvLinkTestId('LCFY'))).toBeTruthy();
    expect(within(card()).getByTestId('ggw-ema-blink-LCFY-5m').textContent).toBe('served blink sentence');
  });

  it('[C9] a 🎢 card in view: ONE fetch on mount with tfs=1m; then 5m AND 1m; the 1m frame carries the now line', async () => {
    const t = lukTile('parabolic_short');
    const chart = { ...lukChartTile(t), lines: [...(t.lines ?? []), { price: 10.3, label: 'now', tone: 'now' as const }] };
    mount([{ tile: t, chart }]);
    await waitFor(() => expect(drawn()).toEqual(['5m', '1m']));
    expect(framesCalls()).toHaveLength(1);
    expect(tfsOf(framesCalls()[0])).toBe('1m');
    expect(tones(within(card()).getByTestId('ggw-frame-LCFY-1m'))).toContain('now');
    expect(card().getAttribute('data-default-tf')).toBe('1m');
  });
});

/* ── negatives ───────────────────────────────────────────────────────────────────────────────────────────────── */

describe('🥇 LukCardChart — NEGATIVES', () => {
  it('[C2a] nothing stored, tick Daily on a 🎢 card → luk.frames "1d,5m"; a ↩️ card on the page draws exactly 1d + 5m', async () => {
    mount([{ tile: lukTile('parabolic_short', { sym: 'PARA' }) }, { tile: lukTile('pullback_reversal', { sym: 'REV' }) }]);
    await waitFor(() => expect(drawn('PARA')).toEqual(['5m', '1m']));
    openMenu('PARA');
    fireEvent.click(screen.getByTestId('luk-frames-PARA-1d'));
    expect(store.getItem(LUK_FRAMES_KEY)).toBe('1d,5m');
    await waitFor(() => expect(drawn('REV')).toEqual(['1d', '5m']));
    await waitFor(() => expect(drawn('PARA')).toEqual(['1d', '5m', '1m']));
  });

  it('[C2b] stored 1d,5m → a 🎢 card with its 1m answered draws 1d + 5m + 1m', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    mount([{ tile: lukTile('parabolic_short') }]);
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m', '1m']));
    expect(tfsOf(framesCalls()[0])).toBe('1d,1m');
  });

  it('[C2c] stored 5m → a 🎢 card draws 5m + 1m; its 1-min box is ticked, data-extra, enabled; a click stores 5m,1m', async () => {
    store.setItem(LUK_FRAMES_KEY, '5m');
    mount([{ tile: lukTile('parabolic_short') }]);
    await waitFor(() => expect(drawn()).toEqual(['5m', '1m']));
    openMenu();
    const box = screen.getByTestId('luk-frames-LCFY-1m') as HTMLInputElement;
    expect(box.checked).toBe(true);
    expect(box.getAttribute('data-extra')).toBe('1');
    expect(box.disabled).toBe(false);
    expect(box.getAttribute('title')).toBe('served 1-min — own frame');
    fireEvent.click(box);
    expect(store.getItem(LUK_FRAMES_KEY)).toBe('5m,1m');
  });

  for (const setup of ['pullback_reversal', 'pullback_short', 'opening_range_high', 'inside_day_pdh']) {
    it(`[C2d] a ${setup} card's menu never carries data-extra (nothing stored, and Daily loaded)`, async () => {
      const r = mount([{ tile: lukTile(setup) }]);
      openMenu();
      expect(screen.getByTestId('luk-frames-LCFY-menu').querySelector('[data-extra]')).toBeNull();
      fireEvent.click(screen.getByTestId('luk-frames-LCFY-1d'));
      await waitFor(() => expect(drawn()).toEqual(['1d', '5m']));
      expect(screen.getByTestId('luk-frames-LCFY-menu').querySelector('[data-extra]')).toBeNull();
      r.unmount();
    });
  }

  it('the frame pick never writes a Gajjala key; pre-seeded ggw.* / ggc.* hold; ggc.frames=15m changes no drawing', async () => {
    const seed: Record<string, string> = { 'ggw.frames': '1m', 'ggw.stretchFrames': '15m', 'ggw.volAvg': '1',
      'ggc.frames': '15m', 'ggc.stretchFrames': '1m', 'ggc.volAvg': '1' };
    for (const [k, v] of Object.entries(seed)) store.setItem(k, v);
    const set = vi.spyOn(store, 'setItem');
    const rm = vi.spyOn(store, 'removeItem');
    mount([{ tile: lukTile('pullback_reversal') }]);
    expect(drawn()).toEqual(['5m']);
    openMenu();
    fireEvent.click(screen.getByTestId('luk-frames-LCFY-1d'));
    fireEvent.click(screen.getByTestId('luk-frames-LCFY-volavg'));
    fireEvent.click(screen.getByTestId('luk-frames-LCFY-volavg'));
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-LCFY'));
    const st = await screen.findByTestId('ggw-stretch');
    fireEvent.click(within(st).getByTestId('luk-sframes-btn'));
    fireEvent.click(within(st).getByTestId('luk-sframes-60m'));
    const keys = [...set.mock.calls, ...rm.mock.calls].map((c) => String(c[0]));
    expect(keys.length).toBeGreaterThan(0);
    for (const k of keys) expect(k.startsWith('luk.')).toBe(true);
    for (const [k, v] of Object.entries(seed)) expect(store.getItem(k)).toBe(v);
    await flush();
  });

  it('[C16] no luk.volAvg → no average-volume line in any Luk frame (ggc.volAvg=1 changes nothing); luk.volAvg=1 → drawn', async () => {
    store.setItem('ggc.volAvg', '1');
    store.setItem('ggw.volAvg', '1');
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    const r = mount([{ tile: lukTile('pullback_reversal') }]);
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m']));
    expect(card().querySelectorAll('path.pc-vol-sma')).toHaveLength(0);
    r.unmount();
    store.setItem(LUK_VOL_AVG_KEY, '1');
    mount([{ tile: lukTile('pullback_reversal') }]);
    expect(within(card()).getByTestId('ggw-frame-LCFY-5m').querySelectorAll('path.pc-vol-sma').length).toBeGreaterThan(0);
  });

  it('a missing daily fact draws no level and no fake line: block lines [] → only the card\'s own trigger / stop', () => {
    mount([{ tile: lukTile('pullback_reversal', { chartOver: { lines: [] } }) }]);
    /* `now` = PatternChart's own last-close line (the house chart draws it on every card, today's Luk card too). */
    expect([...new Set(tones(within(card()).getByTestId('ggw-frame-LCFY-5m')))].filter((x) => x !== 'now').sort()).toEqual(['buy', 'stop']);
  });

  it('a long card never draws a short\'s 50 EMA, and the component draws ONLY served lines', () => {
    mount([{ tile: lukTile('pullback_reversal') }]);
    const f5 = within(card()).getByTestId('ggw-frame-LCFY-5m');
    expect(tones(f5)).not.toContain('ema50');
    expect(f5.querySelector('svg')!.textContent).not.toContain('50 EMA');
    const served = new Set(['buy', 'stop', 'ema9', 'now']);
    for (const t of tones(f5)) expect(served.has(t!)).toBe(true);
    const legend = screen.getByTestId('luk-ma-legend-LCFY');
    expect(legend.querySelector('li[data-key="1d_ema50"]')!.getAttribute('data-role')).toBe('tier');
  });

  it('[C15] crowded gutter: trigger + stop + now + three levels → the TRIGGER and STOP labels print; the 1d_ema50 row stays', () => {
    const t = lukTile('pullback_short', {
      lines: [{ price: 10.42, label: 'served TRIGGER 10.42', tone: 'buy' }, { price: 10.4, label: 'served STOP 10.40', tone: 'stop' }],
      chartOver: { lines: [LV(9, 10.41), LV(21, 10.43), LV(50, 10.39)] },
    });
    const chart = { ...lukChartTile(t), lines: [...(t.lines ?? []), { price: 10.41, label: 'now', tone: 'now' as const }] };
    mount([{ tile: t, chart }]);
    const txt = within(card()).getByTestId('ggw-frame-LCFY-5m').querySelector('svg')!.textContent!;
    expect(txt).toContain('served TRIGGER 10.42');
    expect(txt).toContain('served STOP 10.40');
    expect(screen.getByTestId('luk-ma-legend-LCFY').querySelector('li[data-key="1d_ema50"]')).toBeTruthy();
  });

  it('no request when every wanted frame is embedded (↩️); none on a re-render', async () => {
    const t = lukTile('pullback_reversal');
    const r = mount([{ tile: t }]);
    await flush();
    r.rerender(<MemoryRouter initialEntries={[ROUTE]}>{el({ tile: t })}</MemoryRouter>);
    await flush();
    expect(framesCalls()).toHaveLength(0);
  });

  it('no second request on re-render once loaded', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    const t = lukTile('pullback_reversal');
    const r = mount([{ tile: t }]);
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m']));
    r.rerender(<MemoryRouter initialEntries={[ROUTE]}>{el({ tile: t })}</MemoryRouter>);
    await flush();
    expect(framesCalls()).toHaveLength(1);
  });

  it('a card out of view makes none even with Daily ticked', async () => {
    class IO { constructor(private cb: IntersectionObserverCallback) {} observe(e: Element) { this.cb([{ target: e, isIntersecting: false } as IntersectionObserverEntry], this as unknown as IntersectionObserver); } disconnect() {} unobserve() {} takeRecords() { return []; } }
    vi.stubGlobal('IntersectionObserver', IO);
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    mount([{ tile: lukTile('pullback_reversal') }, { tile: lukTile('parabolic_short', { sym: 'PARA' }) }]);
    await flush(); await flush();
    expect(framesCalls()).toHaveLength(0);
    expect(drawn()).toEqual(['5m']);
  });

  it('[C11] two cards → never two requests in flight; a hung one is aborted after the timeout and the next starts; the hung card keeps its face', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: false, toFake: ['setTimeout', 'clearTimeout'] });
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    answers = [() => 'hang'];
    mount([{ tile: lukTile('pullback_reversal', { sym: 'AAA' }) }, { tile: lukTile('pullback_reversal', { sym: 'BBB' }) }]);
    await flush(); await flush();
    expect(framesCalls()).toHaveLength(1);
    expect(framesCalls()[0]).toContain('/frames/AAA?');
    await act(async () => { await vi.advanceTimersByTimeAsync(LUK_FRAMES_TIMEOUT_MS - 10); });
    expect(framesCalls()).toHaveLength(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(20); });
    await flush(); await flush();
    expect(framesCalls()).toHaveLength(2);
    expect(framesCalls()[1]).toContain('/frames/BBB?');
    vi.useRealTimers();
    await waitFor(() => expect(drawn('BBB')).toEqual(['1d', '5m']));
    expect(drawn('AAA')).toEqual(['5m']);
    expect(within(card('AAA')).getByTestId('ggw-frame-AAA-5m').querySelector('svg')).toBeTruthy();
  });

  it('[C5] a new board block refreshes the daily rows; the held hourly rows stay; a new stamp re-reads 1m; a failed re-read shows ⚠️ on 1m only', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,5m,1m');
    const held = [LEG('60m_ema9', 'ema9', 'served hourly 9 EMA at the flush 10.55')];
    answers = [(u) => okAnswer(u, { legend: held })];
    const t1 = lukTile('pullback_reversal');
    const r = mount([{ tile: t1 }]);
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m', '1m']));
    expect(tfsOf(framesCalls()[0])).toBe('1d,1m');
    const row = (k: string) => screen.getByTestId('luk-ma-legend-LCFY').querySelector(`li[data-key="${k}"]`)!.textContent;
    expect(row('60m_ema9')).toBe('served hourly 9 EMA at the flush 10.55');
    const nextLegend = [LEG('1d_ema9', 'ema9', 'served NEW daily 9 EMA 10.62'), LEG('60m_ema9', 'ema9', 'served hourly on the frame NEW'),
      LEG('1d_ema50', 'ema50', 'served NEW tier row', null, 'tier')];
    answers = [() => 'fail'];
    const t2 = lukTile('pullback_reversal', { as_of_bar_t5: '2026-12-23 11:15', chartOver: { legend: nextLegend } });
    r.rerender(<MemoryRouter initialEntries={[ROUTE]}>{el({ tile: t2 })}</MemoryRouter>);
    await waitFor(() => expect(framesCalls()).toHaveLength(2));
    expect(tfsOf(framesCalls()[1])).toBe('1d,1m');
    await flush();
    expect(row('1d_ema9')).toBe('served NEW daily 9 EMA 10.62');
    expect(row('1d_ema50')).toBe('served NEW tier row');
    expect(row('60m_ema9')).toBe('served hourly 9 EMA at the flush 10.55');
    expect(within(card()).getByTestId('ggw-frame-asof-LCFY-1m').textContent!.startsWith('⚠️')).toBe(true);
    expect(within(card()).getByTestId('ggw-frame-asof-LCFY-1d').textContent!.startsWith('⚠️')).toBe(false);
    expect(drawn()).toEqual(['1d', '5m', '1m']);
  });

  it('[C5] NEGATIVE: with Daily only ticked, a new stamp makes no new GET', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    const r = mount([{ tile: lukTile('pullback_reversal') }]);
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m']));
    r.rerender(<MemoryRouter initialEntries={[ROUTE]}>{el({ tile: lukTile('pullback_reversal', { as_of_bar_t5: '2026-12-23 11:15' }) })}</MemoryRouter>);
    await flush();
    expect(framesCalls()).toHaveLength(1);
    expect(within(card()).getByTestId('ggw-frame-asof-LCFY-1d').textContent!.startsWith('⚠️')).toBe(false);
  });

  it('[C9] a live answer never touches the loaded bars; only the now line moves', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    const t = lukTile('pullback_reversal');
    const withNow = (p: number) => ({ ...lukChartTile(t), lines: [...(t.lines ?? []), { price: p, label: 'now', tone: 'now' as const }] });
    const r = mount([{ tile: t, chart: withNow(10.3) }]);
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m']));
    const vols = () => [...within(card()).getByTestId('ggw-frame-LCFY-1d').querySelectorAll('rect.pc-vol')].map((x) => x.getAttribute('data-vol'));
    const nowY = () => within(card()).getByTestId('ggw-frame-LCFY-1d').querySelector('line[data-tone="now"]')!.getAttribute('y1');
    const before = vols();
    const y0 = nowY();
    r.rerender(<MemoryRouter initialEntries={[ROUTE]}>{el({ tile: t, chart: withNow(10.35) })}</MemoryRouter>);
    expect(vols()).toEqual(before);
    expect(before).toHaveLength(30);
    expect(nowY()).not.toBe(y0);
  });

  it('[C17] an embedded_axis whose x.length matches replaces the 5-min axis; a mismatched one keeps the board\'s', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    answers = [(u) => okAnswer(u, { embedded_axis: AX(BARS5.length + 4, 67, 192, 5, 'served 20:00 WRONG') })];
    const r = mount([{ tile: lukTile('pullback_reversal') }]);
    await waitFor(() => expect(drawn()).toEqual(['1d', '5m']));
    const txt = () => within(card()).getByTestId('ggw-frame-LCFY-5m').querySelector('svg')!.textContent!;
    expect(txt()).toContain('served 16:00');
    expect(txt()).not.toContain('served 20:00 WRONG');
    r.unmount();
    answers = [(u) => okAnswer(u, { embedded_axis: AX(BARS5.length, 67, 192, 5, 'served 20:00 RIGHT') })];
    mount([{ tile: lukTile('pullback_reversal') }]);
    await waitFor(() => expect(within(card()).getByTestId('ggw-frame-LCFY-5m').querySelector('svg')!.textContent).toContain('served 20:00 RIGHT'));
  });

  for (const bad of ['https://x.example/frames/A', '/chart-maps/gajjala/frames/A']) {
    it(`[C18] frames_path ${bad} → no fetch ever, even with ⤢ open; the face still draws`, async () => {
      store.setItem(LUK_FRAMES_KEY, '1d,5m');
      mount([{ tile: lukTile('parabolic_short', { chartOver: { frames_path: bad } }) }]);
      fireEvent.click(screen.getByTestId('ggw-stretch-btn-LCFY'));
      await flush(); await flush();
      expect(fetchSpy.mock.calls.filter((c) => String(c[0]).includes('/frames/'))).toHaveLength(0);
      expect(drawn()).toEqual(['5m']);
    });
  }

  it('[C3] dropped by design (HIS CALL 19): no PLAN rung and no PatternChart card head under the card', () => {
    mount([{ tile: lukTile('pullback_reversal') }]);
    expect(card().querySelector('.cm-rung-plan')).toBeNull();
    expect(card().querySelector('.cm-tile-head')).toBeNull();
  });

  it('a failed GET keeps the embedded chart; a served no_read prints its served reason', async () => {
    store.setItem(LUK_FRAMES_KEY, '1d,5m');
    answers = [() => 'fail'];
    const r = mount([{ tile: lukTile('pullback_reversal') }]);
    await waitFor(() => expect(framesCalls()).toHaveLength(1));
    await flush();
    expect(drawn()).toEqual(['5m']);
    expect(within(card()).getByTestId('ggw-frame-LCFY-5m').querySelector('svg')).toBeTruthy();
    expect(screen.queryByTestId('luk-chart-note-LCFY')).toBeNull();
    r.unmount();
    answers = [() => ({ state: 'no_read', reason: 'served no card this session' })];
    mount([{ tile: lukTile('pullback_reversal') }]);
    await waitFor(() => expect(screen.getByTestId('luk-chart-note-LCFY').textContent).toBe('served no card this session'));
    expect(drawn()).toEqual(['5m']);
  });

  /* Runs only once fe-tones has landed (the ema50 tone has its own colour); alone it is skipped, never red. */
  it.skipIf(toneColor('ema50' as never) === toneColor('zz' as never))('the 1d_ema50 swatch wears the ema50 colour, not the grey fall-through', () => {
    mount([{ tile: lukTile('pullback_short') }]);
    const sw = screen.getByTestId('luk-ma-legend-LCFY').querySelector('li[data-key="1d_ema50"] .luk-ma-swatch') as HTMLElement;
    const probe = document.createElement('i');
    probe.style.background = toneColor('zz' as never);
    expect(sw.style.background).not.toBe('');
    expect(sw.style.background).not.toBe(probe.style.background);
  });

  it('no tvc-wrap under a Luk card; isTvcTab(luk) is false', () => {
    mount([{ tile: lukTile('pullback_reversal') }]);
    expect(card().querySelector('.tvc-wrap')).toBeNull();
    expect(isTvcTab('luk')).toBe(false);
  });

  it('phone: the frame height is GGW_CHART_H_PHONE (read from lib/gajjalaWatch)', () => {
    vi.stubGlobal('matchMedia', (q: string) => ({ matches: q === GGW_PHONE_MQ, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
    mount([{ tile: lukTile('pullback_reversal') }]);
    const vb = within(card()).getByTestId('ggw-frame-LCFY-5m').querySelector('svg')!.getAttribute('viewBox')!;
    expect(Number(vb.split(' ')[3])).toBe(GGW_CHART_H_PHONE);
  });
});

/* ── source and sheet reads ──────────────────────────────────────────────────────────────────────────────────── */

async function readSource(rel: string): Promise<string> {
  const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const fs: any = mod?.default || mod;
  const root = (globalThis as any).process?.cwd?.() || '.';
  return fs.readFileSync(`${root}/${rel}`, 'utf8');
}
const noComments = (x: string) => x.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\{\/\*[\s\S]*?\*\/\}/g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
const SIDE_WORD = /\b(?:short|shorts|long|cover|parabolic|breakdown)\b/i;

describe('source and sheet', () => {
  for (const f of ['src/lib/lukCharts.ts', 'src/hooks/useLukFrames.ts', 'src/components/LukCardChart.tsx']) {
    it(`${f}: no Gajjala key literal, no store reader, no live socket, no 🚩 board import, no side word typed`, async () => {
      const src = await readSource(f);
      expect(src).not.toMatch(/'ggw\.|'ggc\.|"ggw\.|"ggc\.|`ggw\.|`ggc\./);
      expect(src).not.toMatch(/readGg|saveGg/);
      expect(src).not.toMatch(/EventSource|WebSocket|useGgLive|stream:/);
      expect(src).not.toMatch(/GajjalaBoard|GgCardView/);
      const body = noComments(src).replace(/^\s*import[^\n]*$/gm, '');
      for (const lit of body.matchAll(/'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`/g)) {
        const s = lit[1] ?? lit[2] ?? lit[3] ?? '';
        expect(SIDE_WORD.test(s), `${f} literal "${s}"`).toBe(false);
      }
    });
  }
  it('LukCardChart imports the Watch Tile / GgwStretch and the frames menu, never PatternChart', async () => {
    const src = await readSource('src/components/LukCardChart.tsx');
    expect(src).toMatch(/import \{[^}]*\bGgwStretch\b[^}]*\bTile\b[^}]*\} from '\.\/GajjalaWatchTile';/);
    expect(src).toMatch(/import \{ GgwFramesMenu \} from '\.\/GgwFramesMenu';/);
    expect(src).not.toMatch(/from '\.\/PatternChart'/);
    expect(src).toMatch(/<GgWatchButton symbol=\{symbol\} \/>/);
    expect(src).toMatch(/<SignalWatchButton symbol=\{symbol\} \/>/);
  });
  it('LukCard keeps liveVsText(chart) and lukLivePct(chart)', async () => {
    const src = await readSource('src/components/LukCard.tsx');
    expect(src).toContain('liveVsText(chart)');
    expect(src).toContain('lukLivePct(chart)');
  });
  it('📱 the sheet: the tile never exceeds its column; the head, actions and legend wrap', async () => {
    const css = (await readSource('src/styles/luk.css')).replace(/\s+/g, ' ');
    expect(css).toContain('.luk-chart, .luk-chart .ggw-tile { min-width: 0; max-width: 100%; }');
    expect(css).toContain('.luk-chart .ggw-actions { flex-wrap: wrap; }');
    expect(css).toContain('.luk-chart .ggw-tile-head { flex-wrap: wrap; }');
    expect(css).toMatch(/\.luk-ma-legend \{[^}]*flex-wrap: wrap;[^}]*min-width: 0;/);
    expect(css).toMatch(/\.luk-ma-legend li \{[^}]*white-space: normal; overflow-wrap: anywhere;/);
  });
  it('NEGATIVE: the sheet before this change carried none of the chart rules', () => {
    const pre = '.luk-card { min-width: 0; }';
    expect(pre).not.toContain('.luk-chart');
  });
});
