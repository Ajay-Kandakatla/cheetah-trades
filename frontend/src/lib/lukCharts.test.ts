/* 🥇 lib/lukCharts — the pure half of the Luk strategy charts (2026-12-23, spec lukcharts rev 2 §3.5 / §4.3). Ajay:
 * "In LUK can you give me a page like Gajjalas charts. These charts are hard to follow the trend" · "I need base on
 * strategy.. like for short he said it need to be blow 50 day ma i was see that too with the correct moving averages on
 * the charts". Every word in these fixtures stands for a SERVED string. NEGATIVES: junk block → null; a foreign
 * frames_path refused; the card's own frame never stored [C2]; no Gajjala key written; stale only on minute frames;
 * the queue keeps ONE request in flight and aborts a hung one. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  LUK_FRAMES_KEY, LUK_FRAMES_TIMEOUT_MS, LUK_STRETCH_FRAMES_KEY, LUK_VOL_AVG_KEY, lukAsk, lukDraw, lukEmbeddedFrame,
  lukFrames, lukFramesStore, lukLegend, lukLoadKey, lukLoadQueue, lukOn, lukRow, lukStretchOn, lukWanted,
  parseLukChart, parseLukFrameList, parseLukFramesPayload, type LukChartBlock, type LukFramesLoad,
} from './lukCharts';
import { CARD_LIVE_MS } from './cardLive';
import { GGW_FRAMES_EVERY } from './ggwFrames';
import { LUK_BASE, lukChartTile, type LukTile } from './luk';
import type { CmLine } from './chartMaps';

const OPTIONS = [{ tf: '1d', label: 'Daily' }, { tf: '60m', label: '60-min' }, { tf: '5m', label: '5-min' }, { tf: '1m', label: '1-min' }];
const ORDER = ['1d', '60m', '5m', '1m'];
const bar = (t: string, c = 10.2) => ({ t, o: c, h: c + 0.1, l: c - 0.1, c, v: 1000 });
const bars5 = Array.from({ length: 6 }, (_, i) => bar(`2026-12-23 09:${String(35 + i * 5).padStart(2, '0')}`));
const axis = (n: number, first = 67) => ({ slots: 192, x: Array.from({ length: n }, (_, i) => first + i),
  ticks: [{ slot: 0, label: '04:00' }], start_epoch: 1766480400, frame_min: 5, from_et: '04:00' });
const LEVEL = { price: 10.8, label: 'served daily 9 EMA 10.80', tone: 'ema9', text: '10.80', src: 'luk_ma' };

function rawBlock(over: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    tf: '5m', label: '5-min', default_tf: '5m', own_title: 'served own title', options: OPTIONS, order: ORDER,
    live_tfs: ['1m', '5m', '60m'], axis: axis(bars5.length), curve_labels: { ema9: 'served 5-min 9 EMA', ema21: 'served 5-min 21 EMA' },
    level_src: 'luk_ma', lines: [LEVEL], bands: [], markers: [],
    legend: [{ key: '1d_ema9', tone: 'ema9', text: 'served daily 9', dist_text: 'served dist', role: 'rule' },
      { key: '60m_ema9', tone: 'ema9', text: 'served hourly on frame', dist_text: null, role: 'rule' }],
    as_of_text: 'served as of', frames_path: `${LUK_BASE}/frames/LCFY?setup=pullback_reversal`, ...over,
  };
}
const block = (over: Record<string, unknown> = {}): LukChartBlock => parseLukChart(rawBlock(over))!;
const tile = (over: Partial<LukTile> = {}): LukTile => ({
  symbol: 'LCFY', href: '/sepa/LCFY', setup: 'pullback_reversal', state: 'aplus', state_label: 'served A+',
  bars5, curves5: [{ tone: 'ema9', label: 'served raw label', values: bars5.map(() => 10.1) }],
  lines: [{ price: 10.25, label: 'served TRIGGER', tone: 'buy' }, { price: 9.9, label: 'served STOP', tone: 'stop' }],
  markers: [{ date: bars5[1].t, kind: 'buy', label: 'A+' }], ...over,
} as LukTile);
const rawFrame = (tf: string, n: number, extra: Record<string, unknown> = {}) => ({
  tf, label: `served ${tf}`, tile: { symbol: 'LCFY', href: '', bars: Array.from({ length: n }, (_, i) => bar(`2026-12-${String(i + 1).padStart(2, '0')}`)),
    curves: [], markers: [], lines: [], bands: [], stats: [], why: '', vol_avg: null },
  axis: null, ema_cross: null, uptrend: null, held: null, ema_blink: null, ema_tail: null, as_of_et: 'served asof',
  stale: false, source: null, empty_text: null, ...extra,
});
const okLoad = (over: Record<string, unknown> = {}): LukFramesLoad => parseLukFramesPayload({
  state: 'ok', symbol: 'LCFY', frames: [rawFrame('1d', 5), rawFrame('1m', 4)], tfs: ['1d', '1m'], bar_t5: '2026-12-23 10:00',
  embedded_lines: null, embedded_axis: null, legend: [], as_of_et: '10:05 ET', ...over,
}, 'LCFY')!;

describe('parseLukChart', () => {
  it('keeps every served key', () => {
    const b = block();
    expect(b.tf).toBe('5m');
    expect(b.options.map((o) => o.label)).toEqual(['Daily', '60-min', '5-min', '1-min']);
    expect(b.order).toEqual(ORDER);
    expect(b.lines).toEqual([LEVEL]);
    expect(b.legend[0]).toEqual({ key: '1d_ema9', tone: 'ema9', text: 'served daily 9', dist_text: 'served dist', role: 'rule' });
    expect(b.frames_path).toBe(`${LUK_BASE}/frames/LCFY?setup=pullback_reversal`);
  });
  for (const junk of [null, undefined, [], 'x', 7, {}, { tf: '' }, { tf: '5m' }, { tf: '5m', options: [] }, { tf: '5m', options: [{ label: 'x' }] }]) {
    it(`NEGATIVE: junk ${JSON.stringify(junk)} → null`, () => { expect(parseLukChart(junk)).toBeNull(); });
  }
  for (const bad of ['https://x.example/frames/A', '/chart-maps/gajjala/frames/A', '//x.example/chart-maps/luk/frames/A', 7, null]) {
    it(`NEGATIVE [C18]: frames_path ${JSON.stringify(bad)} → null (no load ever)`, () => {
      const b = parseLukChart(rawBlock({ frames_path: bad }))!;
      expect(b).not.toBeNull();
      expect(b.frames_path).toBeNull();
    });
  }
  it('NEGATIVE: a junk line / legend item is dropped, never invented', () => {
    const b = block({ lines: [LEVEL, { price: 'x', label: 'a', tone: 'ema9' }, null, { price: -1, label: 'b', tone: 'ema9' }],
      legend: [{ key: 'k', text: 'ok' }, { text: 'no key' }, { key: 'k2' }] });
    expect(b.lines).toEqual([LEVEL]);
    expect(b.legend.map((i) => i.key)).toEqual(['k']);
  });
});

describe('parseLukFramesPayload', () => {
  it('ok → frames through parseFrame, the served legend and stamps', () => {
    const l = okLoad();
    expect(l.state).toBe('ok');
    if (l.state !== 'ok') return;
    expect(l.frames.map((f) => f.tf)).toEqual(['1d', '1m']);
    expect(l.bar_t5).toBe('2026-12-23 10:00');
    expect(l.embedded_lines).toBeNull();
  });
  it('served no_read / error keep the served reason', () => {
    expect(parseLukFramesPayload({ state: 'no_read', reason: 'served no card' }, 'A')).toEqual({ state: 'no_read', reason: 'served no card' });
    expect(parseLukFramesPayload({ state: 'error', reason: null }, 'A')).toEqual({ state: 'error', reason: null });
  });
  it('NEGATIVE: junk → null', () => {
    for (const j of [null, [], 'x', { state: 'bad_symbol' }, {}]) expect(parseLukFramesPayload(j, 'A')).toBeNull();
  });
});

describe('lukEmbeddedFrame', () => {
  it('curves relabelled by tone (values untouched), the board axis rides, card lines FIRST', () => {
    const t = tile();
    const f = lukEmbeddedFrame(t, lukChartTile(t), block())!;
    expect(f.tf).toBe('5m');
    expect(f.tile.curves![0].label).toBe('served 5-min 9 EMA');
    expect(f.tile.curves![0].values).toEqual(t.curves5![0].values);
    expect(f.axis!.x).toHaveLength(bars5.length);
    expect(f.tile.lines.map((l) => l.tone)).toEqual(['buy', 'stop', 'ema9']);
    expect(f.tile.markers).toHaveLength(1);
  });
  it('NEGATIVE: an unnamed tone keeps its served label; no bars → null', () => {
    const t = tile({ curves5: [{ tone: 'vwap', label: 'served vwap', values: bars5.map(() => 10) }] });
    expect(lukEmbeddedFrame(t, lukChartTile(t), block())!.tile.curves![0].label).toBe('served vwap');
    const e = tile({ bars5: [] });
    expect(lukEmbeddedFrame(e, lukChartTile(e), block())).toBeNull();
  });
});

describe('lukFrames', () => {
  const t = tile();
  const b = block();
  const emb = lukEmbeddedFrame(t, lukChartTile(t), b)!;
  const NOW: CmLine = { price: 10.33, label: 'now', tone: 'now' };

  it('no load → the embedded frame alone; it stays for b.tf', () => {
    expect(lukFrames(emb, null, b, null, null).map((f) => f.tf)).toEqual(['5m']);
    expect(lukFrames(emb, null, b, null, null)[0]).toBe(emb);
  });
  it('loaded frames join in b.order; served embedded_lines replace ONLY the level_src lines', () => {
    const served = [{ price: 10.6, label: 'served hourly 9 EMA at the flush 10.60', tone: 'ema9', src: 'luk_ma' }];
    const fr = lukFrames(emb, okLoad({ embedded_lines: served }), b, NOW, null);
    expect(fr.map((f) => f.tf)).toEqual(['1d', '5m', '1m']);
    const five = fr.find((f) => f.tf === '5m')!;
    expect(five.tile.lines.map((l) => l.label)).toEqual(['served TRIGGER', 'served STOP', served[0].label]);
  });
  it('[C17] a served embedded_axis of the same bar count replaces the axis', () => {
    const ax = { ...axis(bars5.length), ticks: [{ slot: 0, label: 'served 20:00 end' }] };
    const five = lukFrames(emb, okLoad({ embedded_axis: ax }), b, null, null).find((f) => f.tf === '5m')!;
    expect(five.axis!.ticks![0].label).toBe('served 20:00 end');
  });
  it('NEGATIVE [C17]: an embedded_axis whose x.length differs → the board axis stays', () => {
    const ax = { ...axis(bars5.length + 3), ticks: [{ slot: 0, label: 'served other' }] };
    const five = lukFrames(emb, okLoad({ embedded_axis: ax }), b, null, null).find((f) => f.tf === '5m')!;
    expect(five).toBe(emb);
  });
  it('[C9] the now LINE rides every loaded frame; the loaded bars are never touched', () => {
    const l = okLoad();
    const a = lukFrames(emb, l, b, NOW, null);
    const bb = lukFrames(emb, l, b, { ...NOW, price: 10.5 }, null);
    for (const tf of ['1d', '1m']) {
      const fa = a.find((f) => f.tf === tf)!;
      const fb = bb.find((f) => f.tf === tf)!;
      const src = (l as Extract<LukFramesLoad, { state: 'ok' }>).frames.find((f) => f.tf === tf)!;
      expect(fa.tile.bars).toBe(src.tile.bars);
      expect(fb.tile.bars).toBe(src.tile.bars);
      expect(JSON.stringify(fa.tile.bars)).toBe(JSON.stringify(fb.tile.bars));
      expect(fa.tile.lines.filter((x) => x.tone === 'now').map((x) => x.price)).toEqual([10.33]);
      expect(fb.tile.lines.filter((x) => x.tone === 'now').map((x) => x.price)).toEqual([10.5]);
    }
  });
  it('[C5] stale: a minute frame older than the board stamp is flagged; Daily never', () => {
    const fr = lukFrames(emb, okLoad(), b, null, '2026-12-23 10:30');
    expect(fr.find((f) => f.tf === '1m')!.stale).toBe(true);
    expect(fr.find((f) => f.tf === '1d')!.stale).toBe(false);
  });
  it('NEGATIVE [C5]: same / older / missing stamp → not stale', () => {
    for (const s of ['2026-12-23 10:00', '2026-12-23 09:55', null]) {
      expect(lukFrames(emb, okLoad(), b, null, s).find((f) => f.tf === '1m')!.stale).toBe(false);
    }
    expect(lukFrames(emb, okLoad({ bar_t5: null }), b, null, '2026-12-23 11:00').find((f) => f.tf === '1m')!.stale).toBe(false);
  });
  it('NEGATIVE: a served no_read / error load draws the embedded frame only', () => {
    expect(lukFrames(emb, { state: 'no_read', reason: 'x' }, b, NOW, null).map((f) => f.tf)).toEqual(['5m']);
  });
});

describe('lukLegend [C5]', () => {
  it('base with matching keys replaced; nothing added or dropped', () => {
    const base = block().legend;
    const extra = [{ key: '60m_ema9', tone: 'ema9', text: 'served hourly at the flush', dist_text: null, role: 'rule' },
      { key: 'zz_new', tone: null, text: 'NOT ADDED', dist_text: null, role: null }];
    const out = lukLegend(base, extra);
    expect(out.map((i) => i.key)).toEqual(['1d_ema9', '60m_ema9']);
    expect(out[0]).toBe(base[0]);
    expect(out[1].text).toBe('served hourly at the flush');
  });
});

describe('the frames pick [C2]', () => {
  const rev = block();
  const para = block({ default_tf: '1m', own_title: 'served 1-min own title' });
  const t = tile();
  const emb = lukEmbeddedFrame(t, lukChartTile(t), rev)!;
  const withOne = lukFrames(emb, okLoad(), rev, null, null);

  it('lukOn: nothing stored → the embedded tf; stored kept as is', () => {
    expect(lukOn([], '5m')).toEqual(['5m']);
    expect(lukOn(['1d', '5m'], '5m')).toEqual(['1d', '5m']);
    expect(lukStretchOn([])).toEqual([GGW_FRAMES_EVERY]);
    expect(lukStretchOn(['1d'])).toEqual(['1d']);
  });
  it('lukDraw: a ↩️ card draws the ticked frames; a 🎢 card draws its own 1m IN ADDITION once it has bars', () => {
    expect(lukDraw(withOne, [], rev)).toEqual({ tfs: ['5m'], extra: [], why: null });
    expect(lukDraw(withOne, [], para)).toEqual({ tfs: ['5m', '1m'], extra: ['1m'], why: 'own' });
    expect(lukDraw(withOne, ['1d', '5m'], para).tfs).toEqual(['1d', '5m', '1m']);
    expect(lukDraw(withOne, ['1d', '5m'], rev).tfs).toEqual(['1d', '5m']);
  });
  it('NEGATIVE: a 🎢 card before its 1m loaded draws the 5m alone', () => {
    expect(lukDraw([emb], [], para).tfs).toEqual(['5m']);
  });
  it('lukWanted / lukAsk: ↩️ nothing stored asks nothing; 🎢 asks its own 1m; Daily ticked asks 1d', () => {
    expect(lukAsk(lukWanted([], rev), rev)).toEqual([]);
    expect(lukAsk(lukWanted([], para), para)).toEqual(['1m']);
    expect(lukAsk(lukWanted(['1d', '5m'], rev), rev)).toEqual(['1d']);
    expect(lukAsk(lukWanted(['1d', '5m'], para), para)).toEqual(['1d', '1m']);
    expect(lukAsk(OPTIONS.map((o) => o.tf), rev)).toEqual(['1d', '60m', '1m']);
  });
  it('NEGATIVE: lukAsk never asks the embedded frame', () => {
    expect(lukAsk(['5m'], rev)).toEqual([]);
  });
  it('[C5] lukLoadKey: a Daily ask ignores the stamp; a minute ask carries it; ⤢ opens move it', () => {
    expect(lukLoadKey('A', 's', ['1d'], rev, 'x', 0)).toBe(lukLoadKey('A', 's', ['1d'], rev, 'y', 0));
    expect(lukLoadKey('A', 's', ['1m'], rev, 'x', 0)).not.toBe(lukLoadKey('A', 's', ['1m'], rev, 'y', 0));
    expect(lukLoadKey('A', 's', ['1d'], rev, 'x', 1)).not.toBe(lukLoadKey('A', 's', ['1d'], rev, 'x', 2));
    expect(lukLoadKey('A', 's', ['1d'], rev, null, 0)).not.toBe(lukLoadKey('A', 's', ['1d', '60m'], rev, null, 0));
  });
  it('lukRow: the Watch row shape, no served words', () => {
    expect(lukRow('A', 'ok', [emb])).toEqual({ symbol: 'A', state: 'ok', text: null, from_session: null, as_of_et: null,
      stale: false, frames: [emb], rang: [] });
  });
  it('parseLukFrameList: tokens, de-duplicated; junk → []', () => {
    expect(parseLukFrameList('1d, 5m,5m,*')).toEqual(['1d', '5m', '*']);
    expect(parseLukFrameList('BAD,toolongtoken,1d')).toEqual(['1d']);
    expect(parseLukFrameList(null)).toEqual([]);
    expect(parseLukFrameList(7)).toEqual([]);
  });
});

/** jsdom here has no localStorage — the ggwFrames.test memStorage precedent. */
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

describe('lukFramesStore — Luk keys only', () => {
  const SERVED = OPTIONS.map((o) => o.tf);
  let store = memStorage();
  beforeEach(() => { store = memStorage(); vi.stubGlobal('localStorage', store); });
  afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

  it('[C2] nothing stored, tick Daily on a 🎢 card → "1d,5m" (the 1m never stored)', () => {
    lukFramesStore.toggleBoard(SERVED, '1d', '5m');
    expect(window.localStorage.getItem(LUK_FRAMES_KEY)).toBe('1d,5m');
    expect(lukFramesStore.get().board).toEqual(['1d', '5m']);
  });
  it('[C2] stored 5m, click the 🎢 own 1m box → "5m,1m"', () => {
    window.localStorage.setItem(LUK_FRAMES_KEY, '5m');
    lukFramesStore.toggleBoard(SERVED, '1m', '5m');
    expect(window.localStorage.getItem(LUK_FRAMES_KEY)).toBe('5m,1m');
  });
  it('NEGATIVE: the last frame never unticks', () => {
    lukFramesStore.toggleBoard(SERVED, '5m', '5m');
    expect(window.localStorage.getItem(LUK_FRAMES_KEY)).toBeNull();
  });
  it('⤢ starts from every frame; the volume line is OFF unless "1"', () => {
    lukFramesStore.toggleStretch(SERVED, '1d');
    expect(window.localStorage.getItem(LUK_STRETCH_FRAMES_KEY)).toBe('60m,5m,1m');
    expect(lukFramesStore.get().volAvg).toBe(false);
    lukFramesStore.toggleVolAvg();
    expect(window.localStorage.getItem(LUK_VOL_AVG_KEY)).toBe('1');
    expect(lukFramesStore.get().volAvg).toBe(true);
    lukFramesStore.toggleVolAvg();
    expect(window.localStorage.getItem(LUK_VOL_AVG_KEY)).toBeNull();
  });
  it('NEGATIVE: a stored volAvg other than "1" is OFF; a pre-seeded ggc.volAvg changes nothing', () => {
    window.localStorage.setItem(LUK_VOL_AVG_KEY, 'true');
    window.localStorage.setItem('ggc.volAvg', '1');
    expect(lukFramesStore.get().volAvg).toBe(false);
  });
  it('NEGATIVE: every write starts luk.; the six Gajjala keys hold their values', () => {
    const seed: Record<string, string> = { 'ggw.frames': '1m', 'ggw.stretchFrames': '15m', 'ggw.volAvg': '1',
      'ggc.frames': '15m', 'ggc.stretchFrames': '1m', 'ggc.volAvg': '1' };
    for (const [k, v] of Object.entries(seed)) window.localStorage.setItem(k, v);
    const set = vi.spyOn(store, 'setItem');
    const rm = vi.spyOn(store, 'removeItem');
    lukFramesStore.toggleBoard(SERVED, '1d', '5m');
    lukFramesStore.toggleStretch(SERVED, '1m');
    lukFramesStore.toggleVolAvg();
    lukFramesStore.toggleVolAvg();
    for (const c of [...set.mock.calls, ...rm.mock.calls]) expect(String(c[0]).startsWith('luk.')).toBe(true);
    expect(set.mock.calls.length).toBeGreaterThan(0);
    for (const [k, v] of Object.entries(seed)) expect(window.localStorage.getItem(k)).toBe(v);
  });
  it('NEGATIVE: a store that throws never throws out; the choice lasts the visit', () => {
    vi.spyOn(store, 'setItem').mockImplementation(() => { throw new Error('quota'); });
    expect(() => lukFramesStore.toggleBoard(SERVED, '1d', '5m')).not.toThrow();
    expect(lukFramesStore.get().board).toEqual(['1d', '5m']);
  });
  it('the snapshot keeps its identity until a value changes', () => {
    const a = lukFramesStore.get();
    expect(lukFramesStore.get()).toBe(a);
    lukFramesStore.toggleBoard(SERVED, '1d', '5m');
    expect(lukFramesStore.get()).not.toBe(a);
  });
});

describe('lukLoadQueue [C11]', () => {
  afterEach(() => { vi.useRealTimers(); });
  it('LUK_FRAMES_TIMEOUT_MS is the card poll cadence', () => { expect(LUK_FRAMES_TIMEOUT_MS).toBe(CARD_LIVE_MS); });
  it('ONE job in flight; the next starts after the first settles', async () => {
    const order: string[] = [];
    let release!: () => void;
    const a = lukLoadQueue(() => new Promise<string>((res) => { order.push('a+'); release = () => { order.push('a-'); res('a'); }; }));
    const b = lukLoadQueue(async () => { order.push('b+'); return 'b'; });
    await Promise.resolve(); await Promise.resolve();
    expect(order).toEqual(['a+']);
    release();
    expect(await a).toBe('a');
    expect(await b).toBe('b');
    expect(order).toEqual(['a+', 'a-', 'b+']);
  });
  it('NEGATIVE: a hung job is aborted after the timeout and the next one starts', async () => {
    vi.useFakeTimers();
    let sig: AbortSignal | null = null;
    const hung = lukLoadQueue((s) => { sig = s; return new Promise<string>(() => {}); });
    const next = vi.fn(async () => 'next');
    const after = lukLoadQueue(next);
    const caught = hung.catch(() => 'rejected');
    await vi.advanceTimersByTimeAsync(LUK_FRAMES_TIMEOUT_MS - 1);
    expect(next).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(2);
    expect(await caught).toBe('rejected');
    expect(sig!.aborted).toBe(true);
    expect(await after).toBe('next');
  });
  it('NEGATIVE: a failed job rejects and the queue goes on', async () => {
    await expect(lukLoadQueue(async () => { throw new Error('x'); })).rejects.toThrow('x');
    expect(await lukLoadQueue(async () => 1)).toBe(1);
  });
});
