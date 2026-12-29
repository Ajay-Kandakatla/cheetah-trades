/* The 🧭 strip with EMA 9 / 21 / 50 and its panel (2026-12-28, spec ema-overlay addendum §4 V), over the captured
 * 2026-10-15 strip doc. NEGATIVES: a live print or another bar set never reaches a line; no EMA label in the price gutter;
 * the panel is not inside the chart; the footer is word for word as before. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import IndexZones, { _resetIndexZonesFallback, IZ_CHART_VIEW, izDrawable, izEmaCurves, izTile, izView } from './IndexZones';
import { EMA_OVERLAY_KEY, emaCurvesFromBars, emaOverlayStore } from '../lib/emaOverlay';
import { EMA_DRAW_ORDER, EMA_TRIO } from '../lib/emaTrio';
import { TICK_HALF_CHAR_W, timeTicks, type CmIndexZoneRead, type CmIndexZones } from '../lib/chartMaps';
import type { IzEmaRead } from '../lib/indexEmaRead';
import FIXTURE from './__fixtures__/index_zones_2026_10_15.json';

vi.mock('../lib/usageTracker', () => ({ trackFeature: vi.fn() }));
vi.mock('../hooks/useMyFeatures', () => ({
  useMyFeatures: () => ({ loaded: true, features: new Set(['chart-maps']), catalog: [], email: null }),
}));

type Read = CmIndexZoneRead & IzEmaRead;
const DOC = (FIXTURE as unknown as { after_first_run: CmIndexZones }).after_first_run;
const readOf = (sym: string) => (DOC.indexes as Record<string, Read>)[sym];
const with_ = (over: Record<string, Partial<Read>>): CmIndexZones => ({
  ...DOC, indexes: Object.fromEntries(Object.entries(DOC.indexes as Record<string, Read>).map(([s, r]) => [s, { ...r, ...(over[s] || {}) }])),
} as CmIndexZones);
/** A served overlay: the browser's own values moved by `shift`, so a test can tell the two apart. */
const overlay = (r: Read, shift = 0) => emaCurvesFromBars(r.bars!).map((c) => ({ ...c, values: c.values.map((v) => (v === null ? null : v + shift)) })) as NonNullable<Read['ema_overlay']>;
const servedRead = () => ({ basis: 'stored_history', history_bars: 500, reason: null, weekly: null, weekly_reason: 'x', quote: { state: 'no_quote' } });

const memStore = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } };
};
const draw = (data: CmIndexZones = DOC, at = '/') => render(<MemoryRouter initialEntries={[at]}><IndexZones data={data} /></MemoryRouter>);
const chart = (sym: string) => screen.getByTestId(`index-zone-chart-${sym}`);
const svg = (sym: string) => chart(sym).querySelector('svg.cm-svg')!;
const panel = (sym: string) => screen.getByTestId(`index-ema-${sym}`);
const lines = (sym: string) => [...svg(sym).querySelectorAll('g.pc-ema-bold polyline')].map((p) => p.getAttribute('data-tone'));
const points = (sym: string) => [...svg(sym).querySelectorAll('g.pc-ema-bold polyline')].map((p) => p.getAttribute('points'));
const chip = (sym: string, p: number) => within(screen.getByTestId(`ema-legend-${sym}`)).getByRole('button', { name: new RegExp(`EMA ${p}\\b`) });
const phone = (matches: boolean) => vi.stubGlobal('matchMedia', () => ({ matches, addEventListener: () => {}, removeEventListener: () => {} }));

beforeEach(() => {
  _resetIndexZonesFallback();
  vi.stubGlobal('localStorage', memStore());
  emaOverlayStore.resetForTests();
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({}) } as Response)));
});
afterEach(() => { vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

describe('the lines on both index charts', () => {
  it.each(['SPY', 'QQQ'])('%s: one line per tone over the candles, every band and the close line still there', (sym) => {
    draw();
    expect(lines(sym)).toEqual([...EMA_DRAW_ORDER]);
    const all = [...svg(sym).querySelectorAll('*')];
    const candles = [...svg(sym).children].filter((g) => g.children.length === 2 && g.children[0].tagName === 'line' && g.children[1].tagName === 'rect');
    expect(candles.length).toBe(readOf(sym).bars!.length);
    expect(all.indexOf(candles.at(-1)!)).toBeLessThan(all.indexOf(svg(sym).querySelector('g.pc-ema-bold')!));
    expect(svg(sym).querySelectorAll('g[data-band-kind]')).toHaveLength(izDrawable(readOf(sym).resolutions!.fine!.bands).length);
    expect([...svg(sym).querySelectorAll('text')].filter((t) => /^close/.test(t.textContent!))).toHaveLength(1);
  });
  it('NEGATIVE: the bold look adds no "now" line or label to a closed-bar chart, live print or not', () => {
    draw(with_({ SPY: { live_px: 768.78 } }));
    for (const sym of ['SPY', 'QQQ']) {
      expect(svg(sym).querySelectorAll('line[data-tone="now"]')).toHaveLength(0);
      expect(chart(sym).textContent).not.toMatch(/\bnow\b|NaN/);
    }
  });
  it('no EMA label in the price gutter, and every printed label keeps its gap (desktop and phone)', () => {
    for (const m of [false, true]) {
      phone(m);
      const { unmount } = draw();
      for (const sym of ['SPY', 'QQQ']) {
        const labels = [...svg(sym).querySelectorAll('text[font-size="9.5"]')];
        expect([...svg(sym).querySelectorAll('text')].some((t) => /EMA/.test(t.textContent!))).toBe(false);
        const ys = labels.map((t) => Number(t.getAttribute('y'))).sort((a, b) => a - b);
        ys.slice(1).forEach((y, i) => expect(y - ys[i]).toBeGreaterThanOrEqual(11.5 - 1e-6));
      }
      unmount();
    }
  });
  it('Fine ↔ Board changes the bands and the nearest levels, never a line or an EMA row', () => {
    draw();
    const before = [points('QQQ'), panel('QQQ').querySelector('table')!.textContent];
    fireEvent.click(screen.getByTestId('index-zone-res-board-QQQ'));
    expect(svg('QQQ').querySelectorAll('g[data-band-kind]')).toHaveLength(izDrawable(readOf('QQQ').resolutions!.board!.bands).length);
    expect(points('QQQ').map((p) => p!.split(' ').length)).toEqual((before[0] as string[]).map((p) => p.split(' ').length));
    expect(panel('QQQ').querySelector('table')!.textContent).toBe(before[1]);
  });
  it('NEGATIVE: a live print moves no line, no EMA and no date', () => {
    const { unmount } = draw();
    const was = [points('SPY'), panel('SPY').querySelector('table')!.textContent];
    unmount();
    draw(with_({ SPY: { live_px: 1 } }));
    expect([points('SPY'), panel('SPY').querySelector('table')!.textContent]).toEqual(was);
    expect(panel('SPY').textContent).toContain(`· ${readOf('SPY').as_of}`);
  });
});

describe('served curves, or this chart\'s own', () => {
  it('served and matching → drawn as served, no "own bars" line', () => {
    const r = readOf('QQQ');
    const ov = overlay(r, 1);
    expect(izEmaCurves({ ...r, ema_overlay: ov }, izTile(r, izView(r, 'fine'))!.bars)).toBe(ov);
    draw(with_({ QQQ: { ema_overlay: ov, ema_read: servedRead() } }));
    const last = ov[0].values.at(-1)!.toFixed(2);
    expect(chip('QQQ', 9).textContent).toBe(`Daily EMA 9 ${last}`);
    expect(panel('QQQ').textContent).toContain(last);
    expect(panel('QQQ').querySelector('[data-line="basis"]')).toBeNull();
  });
  it('NEGATIVE: one value short, an empty overlay, or a bar that could not be drawn → the drawn bars\' own curves, and it says so', () => {
    const r = readOf('QQQ');
    const own = emaCurvesFromBars(r.bars!);
    const cut = overlay(r, 1).map((c) => ({ ...c, values: c.values.slice(1) }));
    expect(izEmaCurves({ ...r, ema_overlay: cut }, r.bars!)).toEqual(own);
    expect(izEmaCurves({ ...r, ema_overlay: [] }, r.bars!)).toEqual(own);
    const holed = r.bars!.map((b, i) => (i === 100 ? { ...b, o: null as unknown as number } : b));
    const drawn = izTile({ ...r, bars: holed }, izView(r, 'fine'))!.bars;
    expect(izEmaCurves({ ...r, bars: holed, ema_overlay: overlay(r, 1) }, drawn)).toEqual(emaCurvesFromBars(drawn));
    draw(with_({ QQQ: { ema_overlay: cut, ema_read: { ...servedRead(), basis: 'served_bars', reason: 'stored history stops at 2026-09-01' } } }));
    expect(panel('QQQ').querySelector('[data-line="basis"]')!.textContent)
      .toBe("These EMAs start from this chart's own bars (stored history stops at 2026-09-01)");
  });
  it('NEGATIVE: bars ending before the doc\'s date → every EMA is dated by the last bar drawn', () => {
    const r = readOf('SPY');
    const bars = r.bars!.slice(0, -3);
    draw(with_({ SPY: { bars } }));
    const day = bars.at(-1)!.t;
    expect(panel('SPY').querySelector('.ixe-close')!.textContent).toBe(`Daily close ${bars.at(-1)!.c.toFixed(2)} · ${day}`);
    expect(screen.getByTestId('ema-legend-SPY').textContent).toContain(`closed bars through ${day}`);
    expect(panel('SPY').textContent).not.toContain(String(r.as_of));
  });
  it('NEGATIVE: 40 bars → 9 and 21 drawn, the 50 absent and named on the legend and in the panel', () => {
    draw(with_({ SPY: { bars: readOf('SPY').bars!.slice(-40) } }));
    expect(lines('SPY')).toEqual(['ema21', 'ema9']);
    expect(screen.getByTestId('ema-legend-SPY').textContent).toContain('Daily EMA 50: needs 50 bars, this chart has 40');
    expect(panel('SPY').textContent).toContain('EMA 50 · unknown, needs 50 daily bars (40 here)');
  });
  it('NEGATIVE: no bars → the existing sentence, no legend, no panel', () => {
    draw(with_({ SPY: { bars: [], ema_overlay: overlay(readOf('SPY')) } }));
    expect(screen.getByTestId('index-zone-nochart-SPY')).toBeTruthy();
    expect(screen.queryByTestId('ema-legend-SPY')).toBeNull();
    expect(screen.queryByTestId('index-ema-SPY')).toBeNull();
  });
});

describe('the switches', () => {
  it('50 off on QQQ → off on SPY too, both rows stay greyed, the order is unchanged, and a remount keeps it', () => {
    const { unmount } = draw();
    const order = () => ['SPY', 'QQQ'].map((s) => panel(s).querySelector('[data-line="spread"]')!.textContent);
    const was = order();
    expect(chip('SPY', 50).getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(chip('QQQ', 50));
    const check = () => {
      for (const s of ['SPY', 'QQQ']) {
        expect(lines(s)).toEqual(['ema21', 'ema9']);
        expect(panel(s).querySelector('tr[data-off]')!.getAttribute('data-tone')).toBe('ema50');
        expect(chip(s, 50).getAttribute('aria-pressed')).toBe('false');
      }
      expect(order()).toEqual(was);
    };
    check();
    expect(JSON.parse(window.localStorage.getItem(EMA_OVERLAY_KEY)!)).toEqual({ index: [9, 21] });
    unmount();
    emaOverlayStore.resetForTests();
    draw();
    check();
  });
});

describe('the card', () => {
  it('head, chart, legend, panel, then the footer; the panel is beside the chart column, never inside the chart', () => {
    draw();
    for (const sym of ['SPY', 'QQQ']) {
      const body = panel(sym).parentElement!;
      expect(body.className).toBe('iz-body');
      expect([...body.children].map((c) => c.className)).toEqual(['iz-chartcol', 'ixe']);
      expect(chart(sym).contains(panel(sym))).toBe(false);
      expect(chart(sym).nextElementSibling).toBe(screen.getByTestId(`ema-legend-${sym}`));
      const footer = screen.getByTestId(`index-zone-note-${sym}`);
      expect(body.compareDocumentPosition(footer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });
  it('the footer is word for word as before', () => {
    draw();
    const r = readOf('QQQ').resolutions!.fine!;
    const note = screen.getByTestId('index-zone-note-QQQ');
    expect(note.textContent).toContain(r.sentence);
    expect(screen.getByTestId('index-zone-edges-QQQ').textContent).toMatch(new RegExp(
      '^Ceiling (demand|supply) band [\\d.]+ – [\\d.]+, [\\d.]+% up · Floor (demand|supply) band [\\d.]+ – [\\d.]+, [\\d.]+% down'
      + ' — measured from the 2026-10-14 close above, not from a live print\\. Either side can be either kind: a demand band broken through'
      + ' is overhead from then on, and a supply band broken through is support, so the nearest band on each side is taken whatever it started as\\.$'));
    expect(note.querySelector('p.iz-dim')!.textContent).toBe("Every level above is last night's closed-bar structure, printed in the order"
      + ' it was served. Context only — it gates nothing, orders nothing, alerts nothing and enters nothing. Not advice.');
    expect(screen.getByTestId('index-zone-ladder-QQQ').children).toHaveLength(r.bands!.length);
  });
  it('desktop keeps 620 × 168; a phone gets the existing 430 × 280 view', () => {
    phone(false);
    const { unmount } = draw();
    expect(svg('SPY').getAttribute('viewBox')).toBe('0 0 620 168');
    unmount();
    phone(true);
    draw();
    expect(svg('SPY').getAttribute('viewBox')).toBe('0 0 430 280');
    expect(IZ_CHART_VIEW.phone).toEqual({ w: 430, h: 280 });
    expect(panel('SPY')).toBeTruthy();
  });
  it('phone: a window that opens late in a month drops that first label and the next one opens the axis; no two overlap', () => {
    const late = readOf('QQQ').bars!.filter((b) => b.t >= '2025-10-30');
    const tickTexts = (sym: string) => [...svg(sym).querySelectorAll('text[font-size="8.5"][text-anchor="middle"]')];
    const clear = (els: Element[]) => els.slice(1).every((el, i) => Number(el.getAttribute('x')) - Number(els[i].getAttribute('x'))
      >= (el.textContent!.length + els[i].textContent!.length) * TICK_HALF_CHAR_W);
    const all = timeTicks(late).map((t) => t.label);
    expect(all.slice(0, 2)).toEqual(["Oct '25", 'Dec']);
    phone(true);
    const { unmount } = draw(with_({ QQQ: { bars: late } }));
    expect(tickTexts('QQQ').map((t) => t.textContent)).toEqual(["Dec '25", ...all.slice(2)]);
    expect(clear(tickTexts('QQQ'))).toBe(true);
    unmount();
    // NEGATIVE: the desktop view of the same bars keeps every label
    phone(false);
    draw(with_({ QQQ: { bars: late } }));
    expect(tickTexts('QQQ').map((t) => t.textContent)).toEqual(all);
  });
  it('NEGATIVE: phone, first label clear of the next → every label kept', () => {
    phone(true);
    draw();
    const all = timeTicks(readOf('SPY').bars!).map((t) => t.label);
    expect([...svg('SPY').querySelectorAll('text[font-size="8.5"][text-anchor="middle"]')].map((t) => t.textContent)).toEqual(all);
  });
  it('an opened UUP row is the same card, and says why its weekly read is missing', async () => {
    const why = 'stored history stops at 2026-09-01';
    draw(with_({ UUP: { ema_read: { basis: 'served_bars', history_bars: 251, reason: why, weekly: null, weekly_reason: why, quote: null } } }), '/?iz_open=UUP');
    await waitFor(() => expect(panel('UUP')).toBeTruthy());
    expect(lines('UUP')).toEqual([...EMA_DRAW_ORDER]);
    expect(panel('UUP').querySelector('[data-line="weekly"]')!.textContent).toBe(`Weekly unavailable: ${why}`);
    expect(EMA_TRIO.map((s) => chip('UUP', s.period).getAttribute('data-state'))).toEqual(['drawn', 'drawn', 'drawn']);
  });
});
