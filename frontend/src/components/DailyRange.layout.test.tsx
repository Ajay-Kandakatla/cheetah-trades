/* ATR9 / ADR9: the rendered pieces for the real-browser check (2026-12-30, spec atr9-adr9 §4 WP-4).
 *
 * jsdom lays nothing out, so this renders the REAL Watch tile (TV and House), Common Watch chart and SEPA card in each state
 * of the block, checks that every state prints what it should, and, when DAILY_RANGE_LAYOUT_SNAPSHOT=<file> is set, writes
 * the HTML that scripts/daily-range-layout-probe.mjs measures in Chrome. Synthetic bars only. */
import { act, cleanup, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('lightweight-charts', () => {
  const ts = {
    setVisibleLogicalRange: () => {}, getVisibleLogicalRange: () => ({ from: 0, to: 30 }), fitContent: () => {},
    logicalToCoordinate: () => 0, timeToCoordinate: () => null, coordinateToLogical: () => 0,
    subscribeVisibleLogicalRangeChange: () => {}, unsubscribeVisibleLogicalRangeChange: () => {},
  };
  const series = () => ({
    setData: () => {}, update: () => {}, applyOptions: () => {}, attachPrimitive: () => {}, priceScale: () => ({ applyOptions: () => {} }),
    createPriceLine: () => ({}), removePriceLine: () => {}, coordinateToPrice: () => 1, priceToCoordinate: () => 1,
    barsInLogicalRange: () => ({ barsBefore: 5, barsAfter: 0 }), priceFormatter: () => ({ format: (p: number) => p.toFixed(2) }),
  });
  return {
    ColorType: { Solid: 'solid' }, CrosshairMode: { Normal: 0 },
    createChart: () => ({
      timeScale: () => ts, removeSeries: () => {}, applyOptions: () => {}, remove: () => {},
      subscribeCrosshairMove: () => {}, unsubscribeCrosshairMove: () => {}, subscribeClick: () => {}, unsubscribeClick: () => {},
      addCandlestickSeries: series, addLineSeries: series, addHistogramSeries: series,
    }),
  };
});

import golden from '../test/fixtures/daily_range.json';
import { CommonWatchChart } from './CommonWatchChart';
import { DailyRangeSwitch } from './DailyRange';
import { Tile } from './GajjalaWatchTile';
import { SepaCardChartSlot } from './SepaCardChartSlot';
import { __resetCardChartsForTest } from '../hooks/useCardChart';
import { dailyRangeStore } from '../hooks/useDailyRange';
import { resetTvcBarsCacheForTests } from '../hooks/useTvcBars';
import type { SepaCandidate } from '../hooks/useSepa';
import type { CwChartRef } from '../lib/commonWatch';
import { parseDailyRange } from '../lib/dailyRange';
import { parseFrame, type GgwRow } from '../lib/gajjalaWatch';
import { TvcScopeContext } from '../lib/tvcStore';
import { tvcPickForTests } from '../test/tvcPick';

const G = golden as unknown as Record<string, Record<string, unknown>>;
/** `late` = the longest whole line: bars that start late, and a history that starts again in another year. */
const STATES: Record<string, { block: Record<string, unknown> | null; from?: number; off?: boolean; says: RegExp }> = {
  values: { block: G.ok, says: /^ATR9 \$0\.772 · ADR9 \$0\.644 .*last session 12-16/ },
  late: { block: { ...G.ok, since: '2025-12-04' }, from: 9 * 60 + 45, says: /history since 2025-12-04/ },
  unavailable: { block: G.scale_changed, says: /^No ATR9\/ADR9: price scale changed.*unavailable: price scale breaks/ },
  notes: { block: G.behind_unchecked, says: /12-17 is missing.*split not checked/ },
  'store down': { block: G.store_down, says: /daily bars could not be read/ },
  off: { block: G.ok, off: true, says: /^(ATR9 \/ ADR9)?$/ },
  'no block': { block: null, says: /^$/ },
};
const SURFACES = ['tv', 'house', 'common watch', 'sepa card'] as const;
type Surface = (typeof SURFACES)[number];

const two = (n: number) => String(n).padStart(2, '0');
const hm = (m: number) => `${two(Math.floor(m / 60))}:${two(m % 60)}`;
/** 5-minute bars stamped at their END, up to 14:05 ET of the block's session. */
function rawFrame(block: Record<string, unknown> | null, from: number) {
  const ends: number[] = [];
  for (let e = from + 5; e <= 14 * 60 + 5; e += 5) ends.push(e);
  return {
    tf: '5m', label: '5-min',
    tile: { symbol: 'AAA', name: null, href: '', bands: [], lines: [], markers: [], curves: [], stats: [], why: '',
      bars: ends.map((e) => ({ t: `${block?.session ?? '2026-12-17'} ${hm(e)}`, o: 12.8, h: 13.1, l: 12.6, c: 12.9, v: 100 })) },
    axis: { slots: 192, x: ends.map((e) => (e - 240) / 5 - 1), shade: [], ticks: [{ slot: 0, label: '4a' }],
      start_epoch: Date.UTC(2026, 11, 17, 9) / 1000, frame_min: 5, from_et: '04:00' },
  };
}
const X0 = Date.UTC(2026, 11, 17, 14, 30) / 1000;
const x = Array.from({ length: 30 }, (_, k) => X0 + k * 300);
const c = x.map(() => 12.9);
const TV_BARS = {
  state: 'ok', symbol: 'AAA', tf: '5m', bar_sec: 300, frames: [{ key: '1m', label: '1m' }, { key: '5m', label: '5m' }, { key: '15m', label: '15m' }],
  bars: { t: x.map((v) => v - 18000), x, o: c, h: c, l: c, c, v: c.map(() => 1234567), s: c.map(() => null) },
  has_more: false, forming: true, view_bars: 30, right_gap_bars: 12, roll_hour: 20, tick_until: null,
  session_words: { on: 'overnight', pre: 'pre-market', ah: 'after-hours' }, splits: [], basis: '', notes: [], as_of_et: '10:00:00',
  refresh_sec: 0, source: 's', text: null,
};
const DAYS = Array.from({ length: 60 }, (_, i) => ({
  t: new Date(Date.UTC(2026, 9, 1) + i * 86400000).toISOString().slice(0, 10), o: 12, h: 13, l: 11, c: 12.5, v: 1000 }));

let answer: unknown = null;
let kept: Map<string, string>;
const settle = () => act(async () => { for (let i = 0; i < 40; i += 1) await Promise.resolve(); await new Promise((r) => { setTimeout(r, 0); }); });

beforeEach(() => {
  kept = new Map();
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, String(v)); },
    removeItem: (k: string) => { kept.delete(k); }, clear: () => kept.clear(), key: () => null, length: 0,
  });
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(answer) } as Response)));
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal('IntersectionObserver', undefined);
  dailyRangeStore.resetForTests();
  resetTvcBarsCacheForTests();
  __resetCardChartsForTest();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function piece(surface: Surface, block: Record<string, unknown> | null, from: number): JSX.Element {
  const frame = rawFrame(block, from);
  if (surface === 'tv' || surface === 'house') {
    const row = { symbol: 'AAA', state: 'ok', text: null, from_session: null, as_of_et: '14:05', stale: false, rang: [],
      frames: [parseFrame(frame, 'AAA')!], ...(block ? { daily_range: parseDailyRange(block) } : {}) } as unknown as GgwRow;
    return <Tile row={row} phone={false} fit removeLabel="Remove" focused={false} busy={false} foot={null} one frames={['5m']} compact />;
  }
  if (surface === 'common watch') {
    const chart = { url: '/chart-maps/common-watch/chart/gajjala/AAA', kind: 'gg_frames', frame: '5m', frame_label: '5-min', params: {} } as unknown as CwChartRef;
    return <CommonWatchChart chart={chart} symbol="AAA" stamp="1" state="watching" />;
  }
  return <SepaCardChartSlot row={{ symbol: 'AAA' } as unknown as SepaCandidate} />;
}

async function html(surface: Surface, name: string, beside: JSX.Element | null = null): Promise<{ html: string; text: string; rows: (string | null)[] }> {
  const s = STATES[name];
  const from = s.from ?? 9 * 60 + 30;
  const own = s.block ? { daily_range: s.block } : {};
  answer = surface === 'common watch'
    ? { state: 'ok', source: 'gajjala', symbol: 'AAA', kind: 'gg_frames', frame: '5m', frame_label: '5-min', as_of: null, reason: null,
      payload: { state: 'ok', symbol: 'AAA', text: null, frames: [rawFrame(s.block, from)], ...own } }
    : surface === 'sepa card'
      ? { bars: 60, missing: [], failed: [], tiles: { AAA: { symbol: 'AAA', bars: DAYS, bands: [], lines: [], curves: [], markers: [], ...own } } }
      : TV_BARS;
  tvcPickForTests(surface === 'tv' ? 'tv' : 'house');
  if (s.off) dailyRangeStore.toggle();
  const r = render(<MemoryRouter><TvcScopeContext.Provider value={{ on: true, watch: true, owner: true }}>{beside}{piece(surface, s.block, from)}</TvcScopeContext.Provider></MemoryRouter>);
  await settle();
  const drawn = { tv: '.tvc-readout', house: 'svg', 'common watch': 'svg', 'sepa card': '.sepa-card-chart svg' }[surface];
  await waitFor(() => { if (!r.container.querySelector(drawn)) throw new Error(`no ${drawn} yet`); }, { timeout: 5000 });
  await settle();
  const el = r.container.querySelector('.dr-readout, .dr-line');
  return { html: r.container.innerHTML, text: el?.textContent ?? '', rows: [...(el?.querySelectorAll('.dr-row') ?? [])].map((e) => e.textContent) };
}

const env = (k: string) => (globalThis as unknown as { process?: { env?: Record<string, string | undefined> } }).process?.env?.[k];
const snap: Record<string, Record<string, string>> = {};

describe('ATR9 / ADR9 in each state, on each surface', () => {
  for (const surface of SURFACES) {
    it.each(Object.keys(STATES))(`${surface}: %s`, async (name) => {
      const got = await html(surface, name);
      expect(got.text).toMatch(STATES[name].says);
      if (surface === 'tv') expect(got.html).toContain('tvc-readout');
      if (surface === 'sepa card' && /ATR9 \$/.test(got.text)) expect(got.text).toContain('is not read on this chart');
      (snap[surface] ??= {})[name] = got.html;
      expect(got.rows.length).toBeLessThanOrEqual(/unavailable|store down/.test(name) ? 1 : 2);
      if (name === 'values') {
        expect(got.rows[0]).toMatch(/^ATR9 \$0\.772 · ADR9 \$0\.644 \(5\.70% of prior close\)/);
        if (surface !== 'sepa card') expect(got.rows[1]).toMatch(/^today DTR\/ATR9 0\.91× · range\/ADR9 0\.78×/);
      }
      if (name === 'no block') expect(got.html).not.toMatch(/class="dr-|daily-range/);
      if (name !== 'off' && name !== 'no block') {
        expect(got.html).toMatch(/<details class="dr-more">/);                 // closed: the session, the times and the notes are inside
        expect(got.rows.join(' ')).not.toMatch(/last session|from 09:45|history since|split not checked/);
      }
      if (surface === 'sepa card') expect(got.html.indexOf('class="dr-line"') === -1 || got.html.indexOf('class="dr-line"') > got.html.indexOf('</svg>')).toBe(true);
    });
  }

  it('the /sepa pill is there only while a card on the page was served a block', async () => {
    for (const [name, there] of [['values', true], ['no block', false]] as const) {
      cleanup();
      __resetCardChartsForTest();
      await html('sepa card', name, <DailyRangeSwitch />);
      expect(!!document.querySelector('[data-testid="daily-range-switch"]'), name).toBe(there);
    }
  });

  it.runIf(!!env('DAILY_RANGE_LAYOUT_SNAPSHOT'))('writes them for the real-browser probe', async () => {
    expect(Object.values(snap).map((v) => Object.keys(v).length)).toEqual(SURFACES.map(() => Object.keys(STATES).length));
    const fs = await import(/* @vite-ignore */ ['node', 'fs'].join(':'));
    fs.writeFileSync(env('DAILY_RANGE_LAYOUT_SNAPSHOT')!, JSON.stringify(snap));
  });
});
