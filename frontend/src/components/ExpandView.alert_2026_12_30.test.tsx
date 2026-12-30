/* ⤢ opened from an alert (2026-12-30, spec alert_links §3.4 / §3.5, WP-B). The REAL host, view, tile, chart, toolbar and stores;
 * only the canvas engine is mocked. Ajay, relayed: the full set "available by default in alert-opened chart (not changing
 * unrelated chart saved preferences)". THE HARD RULE: an alert chart reads past his saved choices and writes none of them. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

const h = vi.hoisted(() => {
  const charts: any[] = [];
  const createChart = vi.fn(() => {
    const ts: any = {
      setVisibleLogicalRange: () => {}, getVisibleLogicalRange: () => ({ from: 0, to: 9 }), coordinateToLogical: () => 0,
      timeToCoordinate: () => null, logicalToCoordinate: () => 0,
      subscribeVisibleLogicalRangeChange: () => {}, unsubscribeVisibleLogicalRangeChange: () => {},
    };
    const c: any = {
      series: [], timeScale: () => ts, removeSeries: (s: any) => { c.series = c.series.filter((x: any) => x !== s); },
      subscribeCrosshairMove: () => {}, unsubscribeCrosshairMove: () => {}, subscribeClick: () => {}, unsubscribeClick: () => {},
      applyOptions: () => {}, remove: () => {},
    };
    const add = (kind: string) => (o: any) => {
      const s: any = {
        kind, scale: o?.priceScaleId, prims: [], lines: [], data: [], update: () => {}, setMarkers: () => {}, applyOptions: () => {},
        setData: (d: any[]) => { s.data = d; },
        attachPrimitive: (p: any) => { s.prims.push(p); p.attached?.({ chart: c, series: s, requestUpdate: () => {} }); },
        detachPrimitive: (p: any) => { s.prims = s.prims.filter((x: any) => x !== p); p.detached?.(); },
        priceScale: () => ({ applyOptions: () => {} }), createPriceLine: (p: any) => { s.lines.push(p); return p; },
        removePriceLine: (p: any) => { s.lines = s.lines.filter((x: any) => x !== p); },
        coordinateToPrice: () => 1, priceToCoordinate: (v: number) => 1000 - v, barsInLogicalRange: () => ({ barsBefore: 0, barsAfter: 0 }),
      };
      c.series.push(s);
      return s;
    };
    c.addCandlestickSeries = add('candle'); c.addLineSeries = add('line'); c.addHistogramSeries = add('hist');
    charts.push(c);
    return c;
  });
  return { charts, createChart };
});
vi.mock('lightweight-charts', () => ({ ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 }, createChart: h.createChart }));
vi.mock('../lib/eventBus', () => ({ subscribe: () => () => {} }));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => {} }));
vi.mock('../hooks/useUser', () => ({ useCurrentUser: () => ({ user: null, loading: false }) }));

import board from './__fixtures__/gajjala_watch_board_2026_11_23.json';
import golden from '../test/fixtures/daily_range.json';
import { publishCachedUser } from '../hooks/userCache';
import type { CurrentUser } from '../hooks/useUser';
import { DAILY_RANGE_KEY, dailyRangeStore } from '../hooks/useDailyRange';
import { ALERT_INDS } from '../hooks/useAlertChart';
import { closeExpandView, openExpandView } from '../lib/expandView';
import { GGC_VPROFILE_KEY } from '../lib/gajjalaCardView';
import { TVC_IND_START } from '../lib/tvcIndicators';
import { resetTvcStoreForTests, TVC_CHART_KEY, TVC_EMA50_KEY, TVC_IND_KEY, TVC_TF_KEY } from '../lib/tvcStore';
import { EXPAND_ZONES_KEY } from '../lib/tvcZones';
import { ExpandButton } from './ExpandButton';
import ExpandViewHost from './ExpandViewHost';

const OWNER = { is_admin: true, is_primary_admin: true } as CurrentUser;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const days = (n: number) => Array.from({ length: n }, (_, i) => {
  const c = 10 + 0.1 * i + [0.3, -0.2, 0.05][i % 3];
  return { t: new Date(Date.UTC(2026, 11, 28) - (n - 1 - i) * 86400000).toISOString().slice(0, 10), o: c, h: c + 0.05, l: c - 0.05, c, v: 100 };
});
const READ = {
  state: 'ok', reason: null, text: null, as_of: '2026-12-29', written_at: '2026-12-30T06:10', settled: true, asof_text: null,
  rvol: 2.35, prior_rvol: 1.1, delta: 1.25,
};
const block = (read: unknown = READ) => ({ status: 'ready', v: 1, as_of: '2026-12-29', reads: { ZONE: read } });
const VP = {
  rows: [[5, 5.5, 900, 300], [5.5, 6, 200, 600]], poc_i: 0, val_i: 0, vah_i: 1, poc: 5.25, val: 5.25, vah: 5.75, lo: 5, hi: 6,
  buy: 1100, sell: 900, delta: 200, bars: 900, from_et: '2026-11-19 09:30', to_et: '2026-11-20 10:59', prev_session: '2026-11-19',
  prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '11:00', stale: false, title: 'SERVED TITLE',
  row_text: 'r', poc_text: 'p', off_text: { above: null, below: null },
};

/** What the api answers; `rvol` is attached only when the request asks for it, as the real route does. */
let rvol: unknown;
let range: unknown;
let zoneRow: boolean;
let profile: unknown;
const answer = (u: string): unknown => {
  if (u.includes('/card-charts')) {
    return {
      bars: 252, missing: [], failed: [], live: false, ...(rvol !== undefined && u.includes('rvol=1') ? { rvol } : {}),
      tiles: { ZONE: {
        symbol: 'ZONE', bars: days(60), bands: [{ kind: 'demand', lo: 12, hi: 13 }, { kind: 'supply', lo: 17, hi: 18 }, { kind: 'order_block', lo: 14, hi: 15 }],
        lines: [{ price: 14, label: 'PWH', tone: 'key' }], curves: [], markers: [], ...(range !== undefined ? { daily_range: range } : {}),
      } },
    };
  }
  if (u.includes('/gajjala-watch')) {
    const b: any = clone(board);
    b.rows = zoneRow ? b.rows.filter((r: any) => r.symbol === 'ZONE') : [];
    for (const r of b.rows) {
      for (const f of r.frames) f.tile.ema_overlay = [{ tone: 'ema50', label: '50 EMA', values: f.tile.bars.map(() => 33.33), last: 33.33 }];
      r.vprofile = profile;
    }
    return b;
  }
  return { state: 'ok', symbol: 'ZONE', session: '2026-12-29', is_today: true, in_window: true, as_of_et: null, stale: false, text: 'No bars', frames: [], stored: true, vprofile: null };
};
const fetchMock = vi.fn(async (u: string, _init?: RequestInit) => ({ ok: true, status: 200, json: async () => clone(answer(String(u))) }) as unknown as Response);
const asked = () => fetchMock.mock.calls.map(([u, i]) => `${i?.method ?? 'GET'} ${String(u).replace(/^https?:\/\/[^/]+/, '')}`);
const streams = vi.fn();

const settle = () => act(async () => { for (let i = 0; i < 12; i += 1) await new Promise<void>((r) => { (globalThis as any).setImmediate(r); }); });
const mount = async () => {
  render(<MemoryRouter initialEntries={['/alerts']}>
    <ExpandButton symbol="ZONE" tf="5m" from="normal" className="normal" />
    <ExpandButton symbol="ZONE" tf="5m" from="alert:test" className="alert" alert />
    <ExpandViewHost />
  </MemoryRouter>);
  await settle();
};
const tap = async (which: 'normal' | 'alert') => { fireEvent.click(document.querySelector(`.${which}`)!); await settle(); };
const openAlert = async (tf: string, o: { note?: string | null } = {}) => { act(() => openExpandView({ symbol: 'ZONE', tf, from: 'alert:x', alert: true, ...o })); await settle(); };
const close = async () => { fireEvent.click(screen.getByTestId('ggw-unstretch')); await settle(); };
const candle = () => h.charts.at(-1).series.find((s: any) => s.kind === 'candle');
const onScale = (scale: string) => h.charts.at(-1).series.filter((s: any) => s.scale === scale);
const zones = () => candle().prims.flatMap((p: any) => p.bands ?? []) as { kind: string }[];
const readout = () => screen.getByTestId('tvc-readout').textContent!;
const notes = () => Array.from(screen.queryByTestId('tvc-notes')?.children ?? []).map((l) => [l.getAttribute('data-kind'), l.textContent]);
const rvolNote = () => notes().find(([k]) => k === 'rvol')?.[1] ?? null;
const menu = () => fireEvent.click(screen.getByTestId('tvc-ind'));
const rows = () => Array.from(document.querySelectorAll('[data-testid="tvc-menu-ind"] .tvc-ind-row')).map((r) => [
  r.querySelector('.tvc-ind-label')?.textContent ?? r.textContent, (r.querySelector('input[type=checkbox]') as HTMLInputElement).checked]);
const pickTf = async (key: string) => { fireEvent.click(screen.getByTestId('tvc-tf')); fireEvent.click(screen.getByTestId(`tvc-tf-${key}`)); await settle(); };

let mem: Map<string, string>;
const set = vi.fn((k: string, v: string) => { mem.set(k, String(v)); });
const remove = vi.fn((k: string) => { mem.delete(k); });
const clear = vi.fn(() => mem.clear());
const dump = () => JSON.stringify([...mem]);
/** His own choices, each the opposite of the alert set: no MACD, an RSI, everything else off, a House chart on 15 minutes. */
const HIS_INDS = [
  { id: 'ema-1', kind: 'ema', on: true, color: '#123456', len: 13 }, { id: 'vol-1', kind: 'vol', on: false, color: '#22c55e' },
  { id: 'rsi-1', kind: 'rsi', on: true, color: '#8b5cf6', len: 14 },
];
const seed = () => {
  mem.set(TVC_IND_KEY, JSON.stringify(HIS_INDS)); mem.set(TVC_EMA50_KEY, '1'); mem.set(GGC_VPROFILE_KEY, '0'); mem.set(EXPAND_ZONES_KEY, '0');
  mem.set(DAILY_RANGE_KEY, '0'); mem.set(TVC_TF_KEY, '"15m"'); mem.set(TVC_CHART_KEY, '"house"'); mem.set('ggc.stretchFrames', '["15m"]');
  resetTvcStoreForTests();
};
const HIS_ROWS = [
  ['📊 Volume profile', false], ['Supply / demand, key levels', false], ['EMA 13', true], ['Volume', false], ['RSI 14', true],
];
const ALERT_ROWS = [
  ['📊 Volume profile', true], ['Supply / demand, key levels', true], ['EMA 9', true], ['EMA 21', true], ['EMA 50', true], ['VWAP', true],
  ['Volume', true], ['MACD 12 26 9', true], ['ATR9 / ADR9 (daily, 9 sessions)', true],
];

const size = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'clientHeight');
beforeAll(async () => { await import('./ExpandView'); await import('./TvcChart'); });
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'], now: new Date('2026-12-30T14:40:00Z') });
  mem = new Map();
  vi.stubGlobal('localStorage', { getItem: (k: string) => mem.get(k) ?? null, setItem: set, removeItem: remove, clear, key: (i: number) => [...mem.keys()][i] ?? null, get length() { return mem.size; } });
  vi.stubGlobal('IntersectionObserver', undefined);
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('EventSource', class { constructor(u: string) { streams(u); } addEventListener() {} removeEventListener() {} close() {} });
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => 400 });
  for (const f of [set, remove, clear, fetchMock, streams]) f.mockClear();
  h.charts.length = 0;
  rvol = block(); range = clone((golden as any).ok); zoneRow = true; profile = VP;
  resetTvcStoreForTests(); dailyRangeStore.resetForTests();
  act(() => publishCachedUser(OWNER));
});
afterEach(() => {
  act(() => closeExpandView());
  cleanup(); act(() => publishCachedUser(null));
  if (size) Object.defineProperty(HTMLElement.prototype, 'clientHeight', size); else delete (HTMLElement.prototype as any).clientHeight;
  vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); resetTvcStoreForTests(); dailyRangeStore.resetForTests();
});

describe('the alert set', () => {
  it('is the start list plus MACD 12 / 26 / 9, all on; the start list of every other chart still has no MACD', () => {
    expect(ALERT_INDS.map((i) => [i.kind, i.len ?? null, i.on])).toEqual([
      ['ema', 9, true], ['ema', 21, true], ['ema', 50, true], ['vwap', null, true], ['vol', null, true], ['macd', null, true]]);
    expect(ALERT_INDS.at(-1)).toMatchObject({ fast: 12, slow: 26, signal: 9 });
    expect(ALERT_INDS.slice(0, 5)).toEqual(TVC_IND_START);
    expect(TVC_IND_START.some((i) => i.kind === 'macd')).toBe(false);
  });

  it('5 minutes: EMA 9 / 21 / 50, VWAP, volume, the MACD pane, profile + its estimate words, zones, key line, ATR9 / ADR9, RVOL', async () => {
    seed();
    await mount(); await openAlert('5m');
    expect(readout()).toMatch(/EMA 9 \d.*EMA 21 \d.*EMA 50 33\.33.*VWAP \d.*MACD 12 26 9 -?\d/);
    expect(onScale('tvc-vol')).toHaveLength(1);
    expect(onScale('tvc-macd').map((s: any) => s.kind)).toEqual(['hist', 'line', 'line']);
    expect(onScale('tvc-macd').every((s: any) => s.data.some((p: any) => 'value' in p))).toBe(true);
    expect(onScale('tvc-rsi')).toHaveLength(0);
    expect(screen.getByTestId('expand-vp-legend').textContent).toContain('ESTIMATED from 1-minute bar direction: not aggressor-side trades');
    expect(zones().length).toBeGreaterThan(0);
    expect(candle().lines.map((l: any) => l.title)).toEqual(['PWH']);
    expect(screen.getByTestId('daily-range-readout').textContent).toContain('ATR9 $0.772');
    expect(screen.getByTestId('daily-range-readout').textContent).toContain('ADR9 $0.644');
    expect(rvolNote()).toBe('Relative volume 1.10× → 2.35× (+1.25), 12-29 close.');
    menu();
    expect(rows()).toEqual(ALERT_ROWS);
    expect(screen.getByTestId('tvc-ind').textContent).not.toContain('•');
  });

  it('Daily: the same set off the daily tile; demand and supply only, an order block is not drawn', async () => {
    zoneRow = false;
    await mount(); await openAlert('daily', { note: 'Opened on Daily: this alert is not read off one chart frame.' });
    expect(readout()).toMatch(/EMA 9 15\.53.*EMA 21 14\.94.*EMA 50 13\.50.*MACD 12 26 9 -0\.0048 \/ 0\.6930/);
    expect(zones().map((z) => z.kind)).toEqual(['demand', 'supply']);
    expect(notes().map(([k]) => k)).toEqual(['daily_through', 'opened_on', 'rvol']);
    expect(notes()[1][1]).toBe('Opened on Daily: this alert is not read off one chart frame.');
    expect(screen.getByTestId('daily-range-readout')).toBeTruthy();
  });

  it('a frame he picks keeps the set; the "opened on" sentence goes, the relative volume stays', async () => {
    await mount(); await openAlert('daily', { note: 'n' });
    await pickTf('5m');
    expect(notes().some(([k]) => k === 'opened_on')).toBe(false);
    expect(rvolNote()).toContain('2.35×');
    menu();
    expect(rows()).toEqual(ALERT_ROWS);
  });
});

describe('HARD RULE: his saved chart choices', () => {
  it('open by alert, change every tick, add, remove, change frame, close → storage byte-identical and never written; the normal ⤢ is HIS', async () => {
    seed();
    const before = dump();
    const session = vi.spyOn(Storage.prototype, 'setItem');
    await mount();
    await tap('alert');
    menu();
    expect(rows()).toEqual(ALERT_ROWS);
    for (const id of ['tvc-ov-on-vp', 'tvc-ov-on-zones', ...ALERT_INDS.map((i) => `tvc-ind-on-${i.id}`), 'tvc-daily-range']) {
      fireEvent.click(screen.getByTestId(id));
      expect((screen.getByTestId(id) as HTMLInputElement).checked, id).toBe(false);
    }
    await settle();
    expect(rows().every(([, on]) => on === false)).toBe(true);
    expect(screen.queryByTestId('daily-range-readout')).toBeNull();
    expect(screen.queryByTestId('expand-vp-legend')).toBeNull();
    expect(zones()).toEqual([]);
    expect(candle().lines).toEqual([]);
    expect(h.charts.at(-1).series).toHaveLength(1);                                                 // the candles alone
    fireEvent.click(screen.getByTestId('tvc-add-rsi'));
    fireEvent.change(screen.getByTestId('tvc-ind-len-ema-1'), { target: { value: '34' } });
    fireEvent.click(screen.getByTestId('tvc-ind-x-macd-1'));
    await settle();
    expect(rows().map(([l]) => l)).toEqual(expect.arrayContaining(['EMA 34', 'RSI 14']));
    expect(rows().some(([l]) => String(l).startsWith('MACD'))).toBe(false);
    fireEvent.keyDown(document.body, { key: 'Escape' });
    for (const tf of ['1m', '15m', '1D', '5m']) await pickTf(tf);
    await close();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(dump()).toBe(before);
    expect(set).not.toHaveBeenCalled(); expect(remove).not.toHaveBeenCalled(); expect(clear).not.toHaveBeenCalled();
    expect(session).not.toHaveBeenCalled();

    await tap('normal');
    menu();
    expect(rows()).toEqual(HIS_ROWS);                                                               // no ATR9 / ADR9 row: the normal view is served none
    expect(readout()).toContain('EMA 13'); expect(readout()).not.toContain('MACD');
    expect(rvolNote()).toBeNull();
    expect(screen.queryByTestId('daily-range-readout')).toBeNull();
    expect(dump()).toBe(before);
  });

  it('ticks of one alert chart are forgotten: the next one starts on the full set again', async () => {
    await mount(); await tap('alert');
    menu(); fireEvent.click(screen.getByTestId('tvc-ind-on-macd-1')); fireEvent.click(screen.getByTestId('tvc-ov-on-zones'));
    await close(); await tap('alert');
    menu();
    expect(rows()).toEqual(ALERT_ROWS);
  });

  it('the same stock, a normal ⤢ then an alert one with no close between: neither takes the other\'s ticks', async () => {
    seed();
    await mount(); await tap('normal');
    await openAlert('5m');
    menu(); expect(rows()).toEqual(ALERT_ROWS); fireEvent.click(screen.getByTestId('tvc-ind-on-macd-1')); fireEvent.keyDown(document.body, { key: 'Escape' });
    await tap('normal');
    menu(); expect(rows()).toEqual(HIS_ROWS); fireEvent.keyDown(document.body, { key: 'Escape' });
    await tap('alert');
    menu(); expect(rows()).toEqual(ALERT_ROWS);                                                     // not the MACD-off list of the alert before
  });

  it('CONTROL: the same ticks on a normal ⤢ do write, so the test above can fail', async () => {
    seed();
    await mount(); await tap('normal');
    menu(); fireEvent.click(screen.getByTestId('tvc-add-macd')); fireEvent.click(screen.getByTestId('tvc-ov-on-vp'));
    expect(set).toHaveBeenCalled();
    expect(mem.get(TVC_IND_KEY)).toContain('macd');
  });

  it('a browser with nothing saved: an alert chart leaves it with nothing saved, and other charts with no MACD', async () => {
    await mount(); await tap('alert'); await close();
    expect(mem.size).toBe(0);
    await tap('normal');
    menu();
    expect(rows().map(([l]) => l)).toEqual(['📊 Volume profile', 'Supply / demand, key levels', 'EMA 9', 'EMA 21', 'EMA 50', 'VWAP', 'Volume']);
  });
});

describe('requests', () => {
  it.each([['on the 👀 board', true, 2], ['no stored minutes', false, 3]])('%s: the same requests as a normal ⤢, plus `&rvol=1` on the daily one', async (_n, onBoard, n) => {
    zoneRow = onBoard as boolean;
    await mount(); await tap('normal'); await close();
    const normal = asked();
    expect(normal).toHaveLength(n as number);
    expect(normal.some((u) => u.includes('rvol'))).toBe(false);
    fetchMock.mockClear();
    await tap('alert');
    const alert = asked();
    expect(alert.filter((u) => u.includes('rvol'))).toEqual([expect.stringMatching(/\/card-charts\?symbols=ZONE&rvol=1&live=0$/)]);
    expect(alert.map((u) => u.replace('&rvol=1', ''))).toEqual(normal);
    /* ten minutes open, every frame seen: nothing more is asked, nothing is timed, no stream */
    const timers = vi.getTimerCount();
    for (const tf of ['1m', '15m', '1D', '5m']) await pickTf(tf);
    await act(async () => { await vi.advanceTimersByTimeAsync(10 * 60 * 1000); });
    expect(asked()).toHaveLength(n as number);
    expect(vi.getTimerCount()).toBeLessThanOrEqual(timers);
    expect(streams).not.toHaveBeenCalled();
  });
});

describe('NEGATIVE: what is missing', () => {
  it('an older api (no `rvol`, no `daily_range`): no sentence, no ATR9 line or tick, no crash', async () => {
    rvol = undefined; range = undefined;
    await mount(); await openAlert('5m');
    expect(rvolNote()).toBeNull();
    expect(screen.queryByTestId('daily-range-readout')).toBeNull();
    menu();
    expect(screen.queryByTestId('tvc-daily-range')).toBeNull();
    expect(rows()).toHaveLength(ALERT_ROWS.length - 1);
  });

  it('unavailable is a word, never a zero: relative volume, ATR9 / ADR9, volume profile', async () => {
    rvol = block({ ...READ, state: 'unavailable', reason: 'stale_bars', text: 'unavailable · last bar 12-28', rvol: null, prior_rvol: null, delta: null });
    range = clone((golden as any).store_down); profile = null;
    await mount(); await openAlert('5m');
    expect(rvolNote()).toBe('Relative volume unavailable · last bar 12-28.');
    const dr = screen.getByTestId('daily-range-readout').textContent!;
    expect(dr).toContain('ATR9/ADR9 unavailable'); expect(dr).not.toMatch(/\$0|0\.00/);
    expect(screen.queryByTestId('expand-vp-legend')).toBeNull();
    menu();
    expect(rows()[0]).toEqual(['📊 Volume profile (none stored)', true]);
  });

  it.each([['junk', 7], ['an error block', { status: 'error', v: 1, text: 'Relative volume could not be read.' }], ['no read of this name', { status: 'ready', reads: {} }]])(
    'relative volume is %s → words, the chart stands', async (_n, body) => {
      rvol = body;
      await mount(); await openAlert('5m');
      expect(rvolNote()).toMatch(/^Relative volume (unavailable|could not be read)\.$/);
      expect(candle().data).toHaveLength(84);
    });

  it('a chart too small for the MACD pane says so on the button, as every chart does', async () => {
    Object.defineProperty(HTMLElement.prototype, 'clientHeight', { configurable: true, get: () => 100 });
    await mount(); await openAlert('5m');
    expect(onScale('tvc-macd')).toHaveLength(0);
    expect(screen.getByTestId('tvc-ind').textContent).toContain('•');
  });

  it('not the owner: no button, no chart, no request', async () => {
    act(() => publishCachedUser({ is_primary_admin: false } as CurrentUser));
    await mount(); await openAlert('5m');
    expect(document.querySelector('.alert')).toBeNull();
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
