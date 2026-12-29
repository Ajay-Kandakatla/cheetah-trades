/* EMA 9 / 21 / 50 on the /sepa list cards (2026-12-28, spec all-charts rev 2 §3.8): lines on, no printed 21 / 50, one switch
 * for the page. Bars are made up. NEGATIVES: a stored OFF stays off; a dropped bar shifts no value; `[]` says why in the
 * note's own box and never grows the card; no key says nothing; the card's PIVOT / STOP and the shared cache are untouched. */
import { act, cleanup, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import SepaCardChart from '../components/SepaCardChart';
import type { SepaCandidate } from '../hooks/useSepa';
import { toneColor } from './chartMaps';
import { emaSeries } from './ema';
import { emaOverlayStore } from './emaOverlay';
import type { EmaPeriod } from './emaTrio';
import { cardChartTile, validServedTile } from './sepaCardChart';

type Any = any; // eslint-disable-line @typescript-eslint/no-explicit-any
const N = 90;
const close = (i: number) => 20 + (i % 5) * 0.1 + i * 0.03;
const values = (p: number) => emaSeries(Array.from({ length: N }, (_, i) => close(i)), p);
const cv = (p: number) => ({ tone: `ema${p}`, label: `${p} EMA`, values: values(p) });
const raw = (over: Any = {}): Any => ({
  symbol: 'SYNC', bands: [], lines: [], markers: [], vol_avg: null, curves: [cv(9), { tone: 'sma20', label: '20 SMA', values: values(9) }],
  bars: Array.from({ length: N }, (_, i) => ({ t: new Date(Date.UTC(2026, 8, 1 + i)).toISOString().slice(0, 10), o: close(i), h: close(i) + 0.2, l: close(i) - 0.2, c: close(i), v: 1000 })),
  ema_overlay: [cv(21), cv(50)], ...over,
});
const ROW = { symbol: 'SYNC', last_close: 22, stage: { stage: 2 }, entry_setup: { type: 'VCP', pivot: 23, stop: 21 }, setup_ready: true } as unknown as SepaCandidate;
const on = (...p: EmaPeriod[]) => new Set<EmaPeriod>(p);
const tones = (t: Any) => t.curves.map((c: Any) => c.tone);
const HIST = 'not enough history stored for this chart';

beforeEach(() => {
  const m = new Map<string, string>();
  vi.stubGlobal('localStorage', { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, String(v)); }, removeItem: (k: string) => { m.delete(k); } });
  emaOverlayStore.resetForTests();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); emaOverlayStore.resetForTests(); });

const draw = (tile: Any, fullBars: number | null = N) => render(<MemoryRouter><SepaCardChart row={ROW} tile={validServedTile(tile)!} fullBars={fullBars} /></MemoryRouter>).container;
const lines = (c: Element) => [9, 21, 50].map((p) => c.querySelectorAll(`polyline[stroke="${toneColor(`ema${p}` as Any)}"]`).length);
const words = (c: Element) => [...c.querySelectorAll('svg text')].map((t) => t.textContent ?? '');
const note = (c: Element) => [...c.querySelectorAll('.sepa-card-chart__note')].map((n) => n.textContent);

describe('the drawn card', () => {
  it('a fresh browser: three lines; the 9 keeps its label, the 21 and 50 print no number; PIVOT and STOP stay; no note', () => {
    const c = draw(raw());
    expect(lines(c)).toEqual([1, 1, 1]);
    expect(words(c).some((w) => w.startsWith('9 EMA '))).toBe(true);
    expect(words(c).some((w) => /^(21|50) EMA/.test(w))).toBe(false);
    for (const w of ['PIVOT 23.00', 'STOP 21.00']) expect(words(c)).toContain(w);
    expect(note(c)).toEqual([]);
    expect(c.querySelector('button, .ema-chip')).toBeNull();             // the card itself is the link; the switch is on the page
  });
  it('the page\'s switch moves every card; NEGATIVE: off stays off after a reload, and moves no other kind of chart', () => {
    const a = draw(raw()), b = draw(raw());
    act(() => emaOverlayStore.toggle('sepa_card', 50));
    expect([lines(a), lines(b)]).toEqual([[1, 1, 0], [1, 1, 0]]);
    cleanup();
    emaOverlayStore.resetForTests();
    expect(lines(draw(raw()))).toEqual([1, 1, 0]);
    expect([...emaOverlayStore.get('ant')]).toEqual([9, 21, 50]);
  });
  it('NEGATIVE: a line the server could not compute is named, in the one note box, beside the short-history words', () => {
    expect(note(draw(raw({ ema_overlay: [cv(21)] })))).toEqual([`Daily EMA 50: ${HIST}`]);
    cleanup();
    const c = draw(raw({ ema_overlay: [] }), 252);
    expect(note(c)).toEqual([`${N} sessions of history — under 1 year. Daily EMA 21 and 50: ${HIST}`]);
    expect(lines(c)).toEqual([1, 0, 0]);
    act(() => { emaOverlayStore.toggle('sepa_card', 21); emaOverlayStore.toggle('sepa_card', 50); });
    expect(note(c)).toEqual([`${N} sessions of history — under 1 year.`]);
  });
  it('NEGATIVE: no key (an older server) → the card as before, no EMA words in a note', () => {
    const c = draw(raw({ ema_overlay: undefined }));
    expect(lines(c)).toEqual([1, 0, 0]);
    expect(note(c)).toEqual([]);
  });
});

describe('cardChartTile / validServedTile', () => {
  it('draws what is on, adds nothing else, and changes no other line', () => {
    const s = validServedTile(raw())!, before = JSON.stringify(s);
    expect(tones(cardChartTile(s, ROW, on(9, 21, 50)))).toEqual(['ema9', 'sma20', 'ema21', 'ema50']);
    expect(tones(cardChartTile(s, ROW, on(50)))).toEqual(['sma20', 'ema50']);
    expect(tones(cardChartTile(s, ROW, on()))).toEqual(['sma20']);
    const t = cardChartTile(s, ROW, on(9, 21, 50));
    expect(t.curves!.map((c) => c.noLabel ?? false)).toEqual([false, false, true, true]);
    expect('ema_overlay' in t).toBe(false);
    expect(t.lines.map((l) => l.label)).toEqual(['PIVOT 23.00', 'STOP 21.00']);
    expect(JSON.stringify(s)).toBe(before);
  });
  it('a tone in both lists is drawn once, the card\'s own', () => {
    const t = cardChartTile(validServedTile(raw({ ema_overlay: [{ ...cv(9), values: values(9).map(() => 1) }, cv(21)] }))!, ROW, on(9, 21, 50));
    expect(tones(t).filter((x: string) => x === 'ema9')).toHaveLength(1);
    expect(t.curves!.find((c) => c.tone === 'ema9')!.values).toEqual(values(9));
  });
  it('NEGATIVE: a bad bar takes its own value; a curve of another length is left out; no list stays no list', () => {
    const r = raw();
    r.bars[60].c = null;
    const v = validServedTile(r)!;
    expect(v.ema_overlay![1].values).toHaveLength(N - 1);
    expect(v.ema_overlay![1].values[60]).toBe(values(50)[61]);
    expect(validServedTile(raw({ ema_overlay: [{ ...cv(50), values: values(50).slice(1) }] }))!.ema_overlay).toEqual([]);
    expect(validServedTile(raw({ ema_overlay: [] }))!.ema_overlay).toEqual([]);
    for (const none of [undefined, null, 'x']) expect('ema_overlay' in validServedTile(raw({ ema_overlay: none }))!).toBe(false);
  });
});

it('the page: one switch beside 📈 Charts, only while the charts show', async () => {
  const mod: Any = await import(/* @vite-ignore */ ('node:' + 'fs'));
  const src: string = (mod?.default || mod).readFileSync(`${(globalThis as Any).process?.cwd?.() || '.'}/src/pages/Sepa.tsx`, 'utf8');
  expect(src.split('<EmaSwitch').length - 1).toBe(1);
  expect(src).toContain("const cardEma = useEmaOverlay('sepa_card');");
  const button = src.indexOf('📈 Charts\n'), sw = src.indexOf('<EmaSwitch'), next = src.indexOf('sepa-big-winners-link');
  expect(button).toBeGreaterThan(0);
  expect(sw).toBeGreaterThan(button);
  expect(sw).toBeLessThan(next);
  expect(src.slice(button, sw)).toContain('{chartsOn && !historicalDate ? (');
});
