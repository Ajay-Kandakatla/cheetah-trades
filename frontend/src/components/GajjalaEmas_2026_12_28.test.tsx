/* 〰️ EMA 9 / 21 / 50 on the House charts of the Gajjala family (2026-12-28, ema-overlay spec_all_charts rev 2 §3.4, package D).
 *
 * Ajay, relayed: "EMA 9, EMA 21 and EMA 50 visible by DEFAULT on ALL charts in the strategy scans". The REAL Frame / Tile /
 * GgwStretch / GgCardView / GgwFramesMenu / PatternChart and the REAL two boards over a routed fetch stub. Every bar comes
 * from a formula (no vendor data); the EMAs are worked out here by an independent loop, never by lib/ema.
 * NEGATIVES: no `ema` → the same DOM; no served key → no note, no line; `[]` → one note, no line; an OFF survives a reload;
 * the retired 1-min and hidden 🧪 pages merge nothing; the menu rows are gone while the TV-style chart is drawn; the plan
 * lines, the A+ mark and the VWAP never move. */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const bus = new Map<string, Set<(e: any) => void>>();
vi.mock('../lib/eventBus', () => ({
  subscribe: (type: string, fn: (e: any) => void) => {
    const s = bus.get(type) ?? new Set();
    bus.set(type, s.add(fn));
    return () => { s.delete(fn); };
  },
}));
vi.mock('../lib/usageTracker', () => ({ trackFeature: () => undefined }));
vi.mock('./GrowthChip', () => ({ GrowthChip: () => <span /> }));
vi.mock('./ShortInterestChip', () => ({ ShortInterestChip: () => <span /> }));
vi.mock('./ExplosiveChip', () => ({ ExplosiveChip: () => <span /> }));
vi.mock('./EnterableChip', () => ({ EnterableChip: () => <span /> }));
vi.mock('./RulesInfo', () => ({ RulesInfo: () => <span /> }));
vi.mock('../hooks/useBounceRoom', () => ({
  useBounceRoom: () => ({ map: new Map(), payload: null, loading: false, error: null, pending: 0 }),
}));
vi.mock('./TvcChart', () => ({ default: (p: any) => <div data-testid={`tvc-chart-${p.symbol}`} /> }));

import { Frame, GgwStretch, Tile, ggwEma50Start } from './GajjalaWatchTile';
import { GgCardView } from './GgCardView';
import { GgwFramesMenu } from './GgwFramesMenu';
import GajjalaBoard from './GajjalaBoard';
import GajjalaWatchBoard from './GajjalaWatchBoard';
import { EMA_OVERLAY_KEY, emaOverlayStore, withEmaOverlay } from '../lib/emaOverlay';
import { GGC_PATH, GGC_WATCH_LS } from '../lib/gajjalaCardView';
import { GG_LOOK_LS } from '../lib/gajjala';
import { GGW_PHONE_MQ, parseFrame, type GgwFrame, type GgwRow } from '../lib/gajjalaWatch';
import type { EmaOverlayCtl } from '../hooks/useEmaOverlay';
import type { EmaPeriod } from '../lib/emaTrio';
import { TvcScopeContext, resetTvcStoreForTests } from '../lib/tvcStore';
import { VIDEO_LOOK_EMA50_W } from '../lib/videoLook';

/* ── synthetic series ── */
const N = 80;
const MIN: Record<string, number> = { '1m': 1, '5m': 5, '15m': 15 };
const LABEL: Record<string, string> = { '1m': '1-min', '5m': '5-min', '15m': '15-min' };
const two = (n: number) => String(n).padStart(2, '0');
const closeAt = (i: number, base = 10) => base + 0.02 * i + 0.3 * Math.sin(i / 6);
/** An independent EMA: first value seeds it, then prev + 2 / (n + 1) × (close − prev). */
function ema(closes: number[], n: number): number[] {
  const out: number[] = [];
  closes.forEach((c, i) => out.push(i ? out[i - 1] + (2 / (n + 1)) * (c - out[i - 1]) : c));
  return out;
}
const closes = (base = 10) => Array.from({ length: N }, (_, i) => closeAt(i, base));
const barsOf = (tf: string, base = 10) => closes(base).map((c, i) => {
  const m = 240 + (i + 1) * Math.min(MIN[tf], 10);
  return { t: `2026-12-28 ${two(Math.floor(m / 60))}:${two(m % 60)}`, o: c - 0.01, h: c + 0.05, l: c - 0.05, c, v: 1000 + i };
});
type Over = 'none' | 'empty' | 'full' | 'late';
const LATE_AT = 30;
/** What the server hands over for the 50: no key, `[]`, a full line, or a line that starts at bar 30. */
const overlay = (kind: Over, base = 10): any[] | undefined => {
  if (kind === 'none') return undefined;
  if (kind === 'empty') return [];
  const v = ema(closes(base), 50);
  return [{ tone: 'ema50', label: '50 EMA', last: v[N - 1], values: v.map((x, i) => (kind === 'late' && i < LATE_AT ? null : x)) }];
};
const LINES = [{ price: 11.2, label: 'BUY > 11.20', tone: 'buy' }, { price: 10.4, label: 'STOP 10.40', tone: 'stop' }];
function tileOf(sym: string, tf: string, kind: Over, base = 10): any {
  const c = closes(base);
  const ov = overlay(kind, base);
  return {
    symbol: sym, name: null, href: '', bars: barsOf(tf, base), bands: [], lines: LINES, stats: [], why: '',
    markers: [{ date: barsOf(tf)[60].t, kind: 'buy', label: 'A+' }],
    curves: [
      { tone: 'ema9', label: '9 EMA', values: ema(c, 9) }, { tone: 'ema21', label: '21 EMA', values: ema(c, 21) },
      { tone: 'vwap', label: 'VWAP', values: c.map((x) => x - 0.1) },
    ],
    ...(ov ? { ema_overlay: ov } : {}),
  };
}
const START = Date.UTC(2026, 11, 28, 9) / 1000;
const rawFrame = (sym: string, tf: string, kind: Over): any => ({
  tf, label: LABEL[tf], tile: tileOf(sym, tf, kind),
  axis: { slots: 200, x: Array.from({ length: N }, (_, i) => i), shade: [], ticks: [{ slot: 0, label: '4a' }], start_epoch: START, frame_min: MIN[tf], from_et: '04:00' },
  ema_tail: { ema9: ema(closes(), 9)[N - 1], ema21: ema(closes(), 21)[N - 1] },
});
const frameOf = (tf = '5m', kind: Over = 'full'): GgwFrame => parseFrame(rawFrame('AAA', tf, kind), 'AAA')!;
const rowOf = (frames: GgwFrame[]): GgwRow =>
  ({ symbol: 'AAA', state: 'ok', text: null, from_session: null, as_of_et: null, stale: false, frames, rang: [] } as unknown as GgwRow);
const ctl = (...on: EmaPeriod[]): EmaOverlayCtl => ({ on: new Set(on), toggle: vi.fn() });
const all = () => ctl(9, 21, 50);

const line = (el: ParentNode, tone: string) => [...el.querySelectorAll(`polyline[data-tone="${tone}"]`)];
const points = (el: Element) => (el.getAttribute('points') || '').trim().split(/\s+/).length;
const notes = (el: ParentNode) => [...el.querySelectorAll('.ema-note')].map((n) => n.textContent);
const draw = (ui: JSX.Element) => render(<MemoryRouter>{ui}</MemoryRouter>).container;
const oneFrame = (f: GgwFrame, x: any = {}) => draw(<Frame f={f} phone={false} fit={false} {...x} />);

function mem(seed: Record<string, string> = {}) {
  const m = new Map(Object.entries(seed));
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null), setItem: (k: string, v: string) => { m.set(k, String(v)); },
    removeItem: (k: string) => { m.delete(k); }, clear: () => m.clear(), key: (i: number) => [...m.keys()][i] ?? null,
    get length() { return m.size; },
  };
}
let store = mem();
const useStore = (seed: Record<string, string> = {}) => { store = mem(seed); vi.stubGlobal('localStorage', store); };
beforeEach(() => { bus.clear(); useStore(); emaOverlayStore.resetForTests(); resetTvcStoreForTests(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); document.body.style.overflow = ''; });

describe('〰️ Frame / Tile / ⤢', () => {
  it('ema on → one 9, one 21 and one 50, each 2 px; the caption gains no word', () => {
    const el = oneFrame(frameOf(), { ema: all() });
    for (const t of ['ema9', 'ema21', 'ema50']) {
      expect(line(el, t), t).toHaveLength(1);
      expect(line(el, t)[0].getAttribute('stroke-width')).toBe('2');
    }
    expect(notes(el)).toEqual([]);
    expect(el.querySelector('.ggw-cap')!.textContent).toBe('5-min');
    expect(el.querySelector('.ggw-cap-label')!.hasAttribute('title')).toBe(false);
  });

  it('NEGATIVE: no `ema` → the same HTML as the tile without the served key, on the board tile and in ⤢', () => {
    const plain = oneFrame(frameOf('5m', 'none')).innerHTML;
    expect(oneFrame(frameOf('5m', 'full')).innerHTML).toBe(plain);
    expect(oneFrame(frameOf('5m', 'empty')).innerHTML).toBe(plain);
    const t = (k: Over) => draw(<Tile row={rowOf([frameOf('5m', k)])} phone={false} fit={false} removeLabel={null} focused={false} busy={false} />).innerHTML;
    expect(t('full')).toBe(t('none'));
    const s = (k: Over) => {
      cleanup();
      draw(<GgwStretch row={rowOf([frameOf('5m', k)])} phone={false} removeLabel={null} onClose={() => {}} onStep={null} />);
      return document.querySelector('.ggw-stretch')!.innerHTML;
    };
    expect(s('full')).toBe(s('none'));
  });

  it('all three on over a tile with no served key → the chart as before: no 50, no note', () => {
    const before = oneFrame(frameOf('5m', 'none')).innerHTML;
    expect(oneFrame(frameOf('5m', 'none'), { ema: all() }).innerHTML).toBe(before);
  });

  it('`[]` → exactly one caption note with the frame, no 50; NEGATIVE: the 50 off → no note', () => {
    const el = oneFrame(frameOf('15m', 'empty'), { ema: all() });
    expect(line(el, 'ema50')).toHaveLength(0);
    expect(notes(el)).toEqual(['15-min EMA 50: not enough history stored for this chart']);
    expect(el.querySelector('.ggw-cap .ema-note')).not.toBeNull();
    expect(notes(oneFrame(frameOf('15m', 'empty'), { ema: ctl(9, 21) }))).toEqual([]);
  });

  it('a late 50 → named only in the caption label\'s hover title, never in visible text', () => {
    const f = frameOf('5m', 'late');
    const el = oneFrame(f, { ema: all() });
    const want = `5-min EMA 50 starts ${f.tile.bars[LATE_AT].t.slice(11)}`;
    expect(el.querySelector('.ggw-cap-label')!.getAttribute('title')).toBe(want);
    expect(el.textContent).not.toContain('starts');
    expect(points(line(el, 'ema50')[0])).toBe(N - LATE_AT);
    expect(ggwEma50Start(f, new Set<EmaPeriod>([9, 21]))).toBeNull();
    expect(ggwEma50Start(frameOf('5m', 'full'), new Set<EmaPeriod>([9, 21, 50]))).toBeNull();
    expect(ggwEma50Start(frameOf('5m', 'empty'), new Set<EmaPeriod>([9, 21, 50]))).toBeNull();
  });

  it('each switch takes out its own line only; the plan lines, the A+ mark, the candles and the VWAP stay the same', () => {
    const rest = (el: HTMLElement) => {
      const c = el.cloneNode(true) as HTMLElement;
      return { vwap: line(c, 'vwap').map((x) => x.outerHTML), text: [...c.querySelectorAll('svg text')].map((t) => t.textContent).filter((t) => /BUY|STOP|A\+/.test(t || '')) };
    };
    const base = rest(oneFrame(frameOf('5m', 'none')));
    expect(base.vwap).toHaveLength(1);
    expect(base.text.length).toBeGreaterThanOrEqual(3);
    for (const on of [[9, 21, 50], [21, 50], [9], []] as EmaPeriod[][]) {
      const el = oneFrame(frameOf(), { ema: ctl(...on) });
      expect([9, 21, 50].filter((p) => line(el, `ema${p}`).length === 1)).toEqual(on);
      const now = rest(el);
      expect(now.text).toEqual(base.text);
      expect(now.vwap).toHaveLength(1);
    }
  });

  it('a live bar: the 50 grows by one point, from the closed value, like the 9 and 21; the served tile is untouched', () => {
    const f = frameOf();
    const kept = JSON.stringify(f);
    const bar = { bucket: N, o: 11, h: 11.1, l: 10.9, c: 11, v: 5, as_of: START + N * 300 + 10 };
    const el = oneFrame(f, { ema: all(), live: [bar] });
    for (const t of ['ema9', 'ema21', 'ema50']) expect(points(line(el, t)[0]), t).toBe(N + 1);
    expect(JSON.stringify(f)).toBe(kept);
  });

  it('a frame change drops the old frame\'s line: 5-min with a 50 → 15-min tried and short', () => {
    const r = render(<MemoryRouter><Frame f={frameOf('5m', 'full')} phone={false} fit={false} ema={all()} /></MemoryRouter>);
    expect(line(r.container, 'ema50')).toHaveLength(1);
    r.rerender(<MemoryRouter><Frame f={frameOf('15m', 'empty')} phone={false} fit={false} ema={all()} /></MemoryRouter>);
    expect(line(r.container, 'ema50')).toHaveLength(0);
    expect(notes(r.container)).toEqual(['15-min EMA 50: not enough history stored for this chart']);
  });

  it('NEGATIVE: Luk and the 👀 Watch List hand over merged tiles and never pass `ema`; a merged tile is not merged twice', async () => {
    const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    for (const f of ['LukCardChart', 'CommonWatchChart', 'IndexZones']) {
      const src: string = (fs.default || fs).readFileSync(`${(globalThis as any).process.cwd()}/src/components/${f}.tsx`, 'utf8');
      for (const tag of src.match(/<(?:Frame|Tile|GgwStretch)\b[^>]*>/g) ?? []) expect(tag, f).not.toMatch(/\bema=/);
    }
    const f = frameOf();
    const merged = { ...f, tile: withEmaOverlay(f.tile, all().on) };
    const el = oneFrame(merged);
    expect(line(el, 'ema50')).toHaveLength(1);
    expect(line(oneFrame(merged, { ema: all() }), 'ema50')).toHaveLength(1);
  });

  it('NEGATIVE: an empty frame with served words prints those words only', () => {
    const f = { ...frameOf('5m', 'empty'), empty_text: 'no 5-minute bars stored' };
    const el = oneFrame({ ...f, tile: { ...f.tile, bars: [], curves: [] } } as GgwFrame, { ema: all() });
    expect(notes(el)).toEqual([]);
    expect(el.querySelector('.ggw-frame-empty')!.textContent).toBe('no 5-minute bars stored');
  });
});

describe('〰️ the ▾ menu', () => {
  const menu = (x: any = {}) => draw(
    <GgwFramesMenu options={[{ tf: '5m', label: '5-min' }]} on={['5m']} onToggle={() => {}} volAvg={false} onVolAvg={() => {}}
                   title="Frames" testid="m" vprofile={{ on: true, onToggle: () => {} }} {...x} />);
  const open = (el: HTMLElement) => { fireEvent.click(within(el).getByTestId('m-btn')); return within(el).getByTestId('m-menu'); };

  it('three rows right under the average line; a tick calls the one toggle; the menu stays open', () => {
    const c = ctl(9, 50);
    const m = open(menu({ emas: { ctl: c } }));
    expect([...m.querySelectorAll('label')].map((l) => l.textContent)).toEqual(
      ['5-min', 'Average volume line', 'EMA 9', 'EMA 21', 'EMA 50', '📊 Volume profile']);
    const box = (t: string) => within(m).getByTestId(`m-${t}`) as HTMLInputElement;
    expect(['ema9', 'ema21', 'ema50'].map((t) => box(t).checked)).toEqual([true, false, true]);
    fireEvent.click(box('ema21'));
    expect(c.toggle).toHaveBeenCalledTimes(1);
    expect(c.toggle).toHaveBeenCalledWith(21);
    expect(m.isConnected).toBe(true);
    expect(m.querySelectorAll('label label, button button, label button, label a')).toHaveLength(0);
  });

  it('notes print under the EMA rows, one line each; NEGATIVE: no `emas` → the menu as before', () => {
    const m = open(menu({ emas: { ctl: all(), notes: ['5-min EMA 50 starts 11:05'] } }));
    expect(notes(m)).toEqual(['5-min EMA 50 starts 11:05']);
    expect(within(m).getByTestId('m-ema50').closest('label')!.nextElementSibling!.textContent).toBe('5-min EMA 50 starts 11:05');
    cleanup();
    const off = open(menu());
    expect(off.querySelector('[data-testid^="m-ema"]')).toBeNull();
    expect([...off.querySelectorAll('label')]).toHaveLength(3);
  });
});

/* ── the ⤢ view and the boards ── */
let kind: Over = 'full';
let frameKind: Record<string, Over> = {};
const framesPayload = (sym: string) => ({
  state: 'ok', symbol: sym, session: '2026-12-28', is_today: true, in_window: true, as_of_et: '10:30', stale: false, text: null,
  frames: ['15m', '5m', '1m'].map((tf) => rawFrame(sym, tf, frameKind[tf] ?? kind)),
});
const boardPayload = (sub: string, tab: string): any => ({
  tab, sub, sub_resolved_from: 'param', tf: '5m', subs: [{ key: sub, emoji: '🚩', label: 'Sub', count: 1 }],
  session: { date: '2026-12-28', label: 'today', tape: 'rth', badge: 'RTH', refresh_sec: 0 },
  pass: { as_of_et: '10:30 ET', stale: false, stale_after_sec: 900, warming: false }, counts: {}, awaiting: [], note: '', empty_note: '',
  tiles: [{ ...tileOf('AAA', '5m', kind), ...(sub === 'premarket' ? {} : { tf: '5m' }), href: '/sepa/AAA?tab=supply', gajjala: null }],
});
const watchPayload = () => ({
  state: 'ok', title: 'Watch', session: '2026-12-28', is_today: true, in_window: true, refresh_sec: 0, symbols: ['AAA'], full: false,
  add_label: 'Add', remove_label: 'Remove', legend: [], pass: null, info: null,
  rows: [{ symbol: 'AAA', state: 'ok', text: null, from_session: null, as_of_et: '10:30', stale: false, rang: [],
    frames: ['1m', '5m', '15m'].map((tf) => rawFrame('AAA', tf, frameKind[tf] ?? kind)) }],
});
const fetchMock = vi.fn(async (url: string, _i?: RequestInit) => {
  const u = new URL(String(url), 'http://x');
  const ok = (b: any) => ({ ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(b)) });
  if (u.pathname.startsWith(GGC_PATH + '/')) return ok(framesPayload('AAA'));
  const m = /\/chart-maps\/(gajjala(?:-1m|-audited)?)$/.exec(u.pathname);
  if (m) return ok(boardPayload(u.searchParams.get('sub') || 'bull_flag', m[1].replace('-', '_')));
  if (u.pathname.endsWith('/gajjala-watch')) return ok(watchPayload());
  return ok({});
});
beforeEach(() => { kind = 'full'; frameKind = {}; fetchMock.mockClear(); vi.stubGlobal('fetch', fetchMock); vi.stubGlobal('EventSource', class {}); });

async function board(x: { variant?: any; sub?: string; seed?: Record<string, string>; tv?: boolean } = {}) {
  useStore(x.seed ?? {});
  const v = x.variant ?? 'gajjala';
  const b = <GajjalaBoard variant={v} />;
  const r = render(
    <MemoryRouter initialEntries={[`/chart-maps?tab=${v}&sub=${x.sub ?? 'bull_flag'}`]}>
      {x.tv ? <TvcScopeContext.Provider value={{ on: true, watch: false, owner: true }}>{b}</TvcScopeContext.Provider> : b}
    </MemoryRouter>);
  await waitFor(() => expect(r.container.querySelector('.gg-board[data-state="loaded"]')).not.toBeNull());
  await waitFor(() => expect(r.container.querySelector(x.tv ? '[data-testid="tvc-chart-AAA"]' : '.gg-card svg.cm-svg')).not.toBeNull());
  return r;
}
const SMALL = { [GGC_WATCH_LS]: '0' };
const gets = () => fetchMock.mock.calls.length;

describe('〰️ the 🚩 board, small cards', () => {
  it('fresh user under 📺: 9 and 21 bold and labelled, one thin 50 with no label', async () => {
    const { container } = await board({ seed: SMALL });
    const svg = container.querySelector('.gg-card svg.cm-svg')!;
    expect(svg.getAttribute('data-look')).toBe('video');
    expect(['ema9', 'ema21', 'ema50'].map((t) => line(svg, t).map((l) => l.getAttribute('stroke-width')))).toEqual(
      [['2'], ['2'], [String(VIDEO_LOOK_EMA50_W)]]);
    expect(svg.textContent).toContain('9 EMA');
    expect(svg.textContent).toContain('21 EMA');
    expect(svg.textContent).not.toContain('50 EMA');
    for (const w of ['BUY', 'STOP']) expect(svg.textContent).toContain(w);
    expect(notes(container)).toEqual([]);
  });

  it('📺 off → the 50 is drawn too; ☀️ (a tile with no `tf`) as well, and its note names the board\'s frame', async () => {
    const a = await board({ seed: { ...SMALL, [GG_LOOK_LS]: '0' } });
    expect(a.container.querySelector('.gg-card svg.cm-svg')!.textContent).toContain('50 EMA');
    a.unmount();
    const b = await board({ seed: SMALL, sub: 'premarket' });
    expect(line(b.container, 'ema50')).toHaveLength(1);
    b.unmount();
    kind = 'empty';
    const c = await board({ seed: SMALL, sub: 'premarket' });
    expect(line(c.container, 'ema50')).toHaveLength(0);
    expect(notes(c.container)).toEqual(['5-min EMA 50: not enough history stored for this chart']);
  });

  it('NEGATIVE: no served key → no line, no note; a stored OFF stays off on a fresh mount', async () => {
    kind = 'none';
    const a = await board({ seed: SMALL });
    expect(line(a.container, 'ema50')).toHaveLength(0);
    expect(notes(a.container)).toEqual([]);
    a.unmount();
    kind = 'full';
    const b = await board({ seed: { ...SMALL, [EMA_OVERLAY_KEY]: JSON.stringify({ gg: [9, 21] }) } });
    expect(line(b.container, 'ema50')).toHaveLength(0);
    expect(line(b.container, 'ema21')).toHaveLength(1);
    expect(notes(b.container)).toEqual([]);
  });

  it('small cards have no switch of their own; the choice made elsewhere (⤢, another card layout) redraws them at once', async () => {
    const { container } = await board({ seed: SMALL });
    expect(line(container, 'ema50')).toHaveLength(1);
    expect(container.querySelector('.gg-card .ema-chip, .gg-card input')).toBeNull();
    act(() => emaOverlayStore.toggle('gg', 50));
    expect(line(container, 'ema50')).toHaveLength(0);
    act(() => emaOverlayStore.toggle('gg', 50));
    expect(line(container, 'ema50')).toHaveLength(1);
  });

  it('NEGATIVE: the retired 1-min and hidden 🧪 boards pass nothing on: no 50, no note, and his choice is not applied', async () => {
    for (const variant of ['gajjala_1m', 'gajjala_audited']) {
      for (const k of ['full', 'empty'] as Over[]) {
        kind = k;
        const r = await board({ variant, seed: { ...SMALL, [EMA_OVERLAY_KEY]: JSON.stringify({ gg: [50] }) } });
        const svg = r.container.querySelector('.gg-card svg.cm-svg')!;
        expect(line(svg, 'ema50'), `${variant} ${k}`).toHaveLength(0);
        expect(notes(r.container)).toEqual([]);
        r.unmount();
      }
    }
  });
});

describe('〰️ the 🚩 board, 👀 Watch layout, and the card ⤢', () => {
  it('fresh user → the 50 on the tile; unticked in the ▾ menu → gone at once, no request, still gone after a reload', async () => {
    const a = await board();
    await waitFor(() => expect(line(a.container, 'ema50')).toHaveLength(1));
    expect(notes(a.container)).toEqual([]);
    fireEvent.click(screen.getByTestId('ggc-frames-btn'));
    const box = screen.getByTestId('ggc-frames-ema50') as HTMLInputElement;
    expect(box.checked).toBe(true);
    const n = gets();
    fireEvent.click(box);
    expect(line(a.container, 'ema50')).toHaveLength(0);
    expect(line(a.container, 'ema9')).toHaveLength(1);
    expect(gets()).toBe(n);
    const raw = store.getItem(EMA_OVERLAY_KEY)!;
    expect(JSON.parse(raw)).toEqual({ gg: [9, 21] });
    a.unmount();
    emaOverlayStore.resetForTests();
    const b = await board({ seed: { [EMA_OVERLAY_KEY]: raw } });
    await waitFor(() => expect(line(b.container, 'ema9')).toHaveLength(1));
    expect(line(b.container, 'ema50')).toHaveLength(0);
  });

  it('⤢: the three lines, the switches, and a late start named in the menu only', async () => {
    frameKind = { '5m': 'late', '15m': 'late' };
    const r = await board();
    await waitFor(() => expect(line(r.container, 'ema50')).toHaveLength(1));
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    const view = await screen.findByTestId('ggw-stretch');
    await waitFor(() => expect(line(view, 'ema50')).toHaveLength(1));
    expect(notes(view)).toEqual([]);
    fireEvent.click(within(view).getByTestId('ggc-sframes-btn'));
    /* the frames drawn only: 15-min is late too, but not on screen */
    const at = barsOf('5m')[LATE_AT].t.slice(11);
    expect(notes(view)).toEqual([`5-min EMA 50 starts ${at}`]);
    fireEvent.click(within(view).getByTestId('ggc-sframes-ema50'));
    expect(line(view, 'ema50')).toHaveLength(0);
    expect(notes(view)).toEqual([]);
    expect(within(view).getByTestId('ggw-unstretch')).toBeTruthy();
  });

  it('NEGATIVE: the TV-style chart is drawn → no EMA row on the board or in ⤢, the other rows stay', async () => {
    const r = await board({ tv: true });
    fireEvent.click(await screen.findByTestId('ggc-frames-btn'));
    expect(screen.getByTestId('ggc-frames-volavg')).toBeTruthy();
    expect(screen.queryByTestId('ggc-frames-ema50')).toBeNull();
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    fireEvent.click(await screen.findByTestId('ggc-sframes-btn'));
    expect(screen.getByTestId('ggc-sframes-volavg')).toBeTruthy();
    expect(document.querySelector('[data-testid^="ggc-sframes-ema"]')).toBeNull();
    /* the House pick brings them back on the board */
    act(() => { fireEvent.click(screen.getByTestId('tvc-top-house')); });
    await waitFor(() => expect(screen.queryByTestId('ggc-sframes-ema50')).not.toBeNull());
    r.unmount();
  });

  it('NEGATIVE: GgCardView with no `ema` → the served 9 and 21, no 50, no switch', async () => {
    const card = { symbol: 'AAA', href: '', bars: [], lines: [], bands: [], markers: [], stats: [], why: '', tf: '5m' } as any;
    const fx = { stretch: ['5m'], volAvg: false, toggleStretch: vi.fn(), toggleVolAvg: vi.fn() };
    draw(<GgCardView card={card} at="AAA" variant="gajjala" boardSeq={1} onClose={() => {}} onStep={null} fx={fx} />);
    const view = await screen.findByTestId('ggw-stretch');
    await waitFor(() => expect(line(view, 'ema9')).toHaveLength(1));
    expect(line(view, 'ema50')).toHaveLength(0);
    fireEvent.click(await screen.findByTestId('ggc-sframes-btn'));
    expect(document.querySelector('[data-testid^="ggc-sframes-ema"]')).toBeNull();
  });
});

describe('〰️ the old 👀 board', () => {
  const watch = async (tv = false) => {
    const b = <GajjalaWatchBoard />;
    const r = render(<MemoryRouter initialEntries={['/chart-maps?tab=gajjala_watch']}>
      {tv ? <TvcScopeContext.Provider value={{ on: true, watch: true, owner: false }}>{b}</TvcScopeContext.Provider> : b}
    </MemoryRouter>);
    await waitFor(() => expect(r.container.querySelector(tv ? '[data-testid="tvc-chart-AAA"]' : '.ggw-tile svg.cm-svg')).not.toBeNull());
    return r;
  };
  it('the 50 on the tile and in ⤢, one shared choice; NEGATIVE: TV-style chart → no EMA rows', async () => {
    const r = await watch();
    expect(line(r.container, 'ema50')).toHaveLength(1);
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    const view = screen.getByTestId('ggw-stretch');
    expect(line(view, 'ema50')).toHaveLength(1);
    expect(within(view).getByTestId('ggw-sframes-btn').textContent).toBe('5-min ▾');
    fireEvent.click(within(view).getByTestId('ggw-sframes-btn'));
    expect(within(view).getByTestId('ggw-sframes-5m')).toBeTruthy();
    fireEvent.click(within(view).getByTestId('ggw-sframes-ema50'));
    expect(line(document, 'ema50')).toHaveLength(0);
    expect(JSON.parse(store.getItem(EMA_OVERLAY_KEY)!)).toEqual({ gg: [9, 21] });
    r.unmount();
    await watch(true);
    fireEvent.click(screen.getByTestId('ggw-frames-btn'));
    expect(screen.getByTestId('ggw-frames-volavg')).toBeTruthy();
    expect(document.querySelector('[data-testid^="ggw-frames-ema"]')).toBeNull();
    /* 2026-12-30: the ⤢ header over the TV-style chart names no House frame and offers no frame tick */
    fireEvent.click(screen.getByTestId('ggw-stretch-btn-AAA'));
    const tvView = screen.getByTestId('ggw-stretch');
    const tvBtn = within(tvView).getByTestId('ggw-sframes-btn');
    expect(tvBtn.textContent).toBe('Chart options ▾');
    fireEvent.click(tvBtn);
    expect(within(tvView).getByTestId('ggw-sframes-volavg')).toBeTruthy();
    for (const tf of ['1m', '5m', '15m']) expect(within(tvView).queryByTestId(`ggw-sframes-${tf}`)).toBeNull();
  });
});

describe('〰️ phone (375 and 430 px): nothing here can widen the page', () => {
  async function css(rel: string): Promise<string> {
    const fs: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    return (fs.default || fs).readFileSync(`${(globalThis as any).process.cwd()}/src/styles/${rel}`, 'utf8');
  }
  it('the phone menu carries the switches; every new box wraps and the menu is capped to the window', async () => {
    vi.stubGlobal('matchMedia', (q: string) => ({ matches: q === GGW_PHONE_MQ, media: q, addEventListener: () => {}, removeEventListener: () => {} }));
    frameKind = { '5m': 'empty' };
    const r = await board();
    await waitFor(() => expect(notes(r.container)).toEqual(['5-min EMA 50: not enough history stored for this chart']));
    fireEvent.click(screen.getByTestId('ggc-frames-btn'));
    for (const t of ['ema9', 'ema21', 'ema50']) {
      const l = screen.getByTestId(`ggc-frames-${t}`).closest('label')!;
      expect(l.className).toBe('ggw-frames-item');
      expect(l.hasAttribute('style')).toBe(false);
    }
    const frames = await css('ggwFrames.css');
    expect(/\.ggw-frames-menu \{[^}]*\}/.exec(frames)![0]).toContain('max-width: calc(100vw - 24px)');
    expect(/\.ggw-frames-item \{[^}]*\}/.exec(frames)![0]).toMatch(/min-width: 0;[^}]*white-space: normal; overflow-wrap: anywhere/);
    expect(/\.ema-note \{[^}]*\}/.exec(await css('emaLegend.css'))![0]).toMatch(/min-width: 0;[^}]*overflow-wrap: anywhere/);
  });
});
