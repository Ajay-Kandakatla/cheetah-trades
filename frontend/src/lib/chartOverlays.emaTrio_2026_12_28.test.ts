/* The ledger's 21 EMA, 50 EMA and index / sector boxes (2026-12-28, spec ema-overlay rev 2 §4 A). NEGATIVES: a stock opens
 * without the 21 and 50; a rollback to the older build and back never moves his choice; SMA 50 is not EMA 50. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { curveLabels, toneColor, type CmCurve, type CmTile } from './chartMaps';
import { defaultHidden, filterTile, LATE_DEFAULT_SHOWN, loadHidden, OVERLAY_GROUPS, presentGroups, saveHidden } from './chartOverlays';

const V2 = 'cm-hidden-overlays-v2';
const curve = (tone: string, label: string, v = 10): CmCurve => ({ tone, label, values: [v, v, v] } as CmCurve);
const served = () => [curve('ema21', '21 EMA'), curve('ema50', '50 EMA')];
const tile = (over: Partial<CmTile> = {}): CmTile => ({
  symbol: 'X', href: '/x', markers: [], stats: [], why: '', bands: [], lines: [],
  bars: ['a', 'b', 'c'].map((t) => ({ t, o: 10, h: 11, l: 9, c: 10, v: 1 })),
  curves: [curve('ema9', '9 EMA'), curve('sma20', '20 SMA'), curve('sma200', '200 SMA')], ema_overlay: served(), ...over,
});
const etf = (over: Partial<CmTile> = {}) => tile({ symbol: 'QQQ', ema_context: 'index', ...over });
const tones = (t: CmTile, hidden: Set<string>) => (filterTile(t, hidden).curves || []).map((c) => c.tone);
const minus = (s: Set<string>, ...k: string[]) => new Set([...s].filter((x) => !k.includes(x)));
const keys = (ts: CmTile[]) => presentGroups(ts).map((g) => g.key);
const SMAS = ['sma20', 'sma200'];

/** An in-memory browser store (this runner has none of its own). */
const memStore = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => { m.set(k, v); }, removeItem: (k: string) => { m.delete(k); } };
};
beforeEach(() => { vi.stubGlobal('localStorage', memStore()); });
afterEach(() => vi.unstubAllGlobals());

describe('the boxes', () => {
  it('sit right after the 9 and wear their lines\' colours; the hints say it is a drawing', () => {
    const at = OVERLAY_GROUPS.findIndex((g) => g.key === 'ema9');
    const got = OVERLAY_GROUPS.slice(at, at + 4);
    expect(got.map((g) => [g.key, g.label])).toEqual([
      ['ema9', '9 EMA'], ['ema21', '21 EMA'], ['ema50', '50 EMA'], ['ema_index', 'EMAs on index / sector ETFs']]);
    for (const g of got.slice(0, 3)) expect(g.swatch).toBe(toneColor(g.key as 'ema9'));
    for (const g of got.slice(1)) { expect(g.hint).toContain('own bars'); expect(g.hint).toContain('a drawing, not a signal'); }
  });
  it('appear only where a tile carries the lines; the index box only with an index / sector tile', () => {
    expect(keys([tile()])).toEqual(expect.arrayContaining(['ema9', 'ema21', 'ema50']));
    expect(keys([tile()])).not.toContain('ema_index');
    expect(keys([tile(), etf()])).toContain('ema_index');
    expect(keys([etf({ ema_overlay: null })])).not.toContain('ema_index');
    const none = keys([tile({ ema_overlay: undefined })]);
    for (const k of ['ema21', 'ema50', 'ema_index']) expect(none).not.toContain(k);
  });
});

describe('what a tile draws', () => {
  it('a browser that never touched them: a stock shows the 9 only, an index or sector ETF shows all three', () => {
    expect(LATE_DEFAULT_SHOWN).toBe(false);
    expect(tones(tile(), loadHidden())).toEqual(['ema9', ...SMAS]);
    expect(tones(etf(), loadHidden())).toEqual(['ema9', ...SMAS, 'ema21', 'ema50']);
    expect(tones(etf({ ema_context: 'sector' }), loadHidden())).toEqual(['ema9', ...SMAS, 'ema21', 'ema50']);
  });
  it('unticking the index box sends that tile back to the 21 and 50 boxes', () => {
    const h = new Set([...defaultHidden(), 'ema_index']);
    expect(tones(etf(), h)).toEqual(['ema9', ...SMAS]);
    expect(tones(etf(), minus(h, 'ema50'))).toEqual(['ema9', ...SMAS, 'ema50']);
  });
  it('the 9 follows its own box on every tile, index included', () => {
    const h = new Set([...defaultHidden(), 'ema9']);
    expect(tones(etf(), h)).toEqual([...SMAS, 'ema21', 'ema50']);
    expect(tones(tile(), h)).toEqual(SMAS);
  });
  it('one box moves one line: ticking the 50 leaves the 21 off', () => {
    expect(tones(tile(), minus(defaultHidden(), 'ema50'))).toEqual(['ema9', ...SMAS, 'ema50']);
  });
  it('NEGATIVE: no duplicate when the chart already has the tone, and the served key never leaves', () => {
    const t = tile({ curves: [curve('ema9', '9 EMA'), curve('ema21', '21 EMA')], ema_overlay: [curve('ema9', '9 EMA', 1), ...served()] });
    const out = filterTile(t, new Set());
    expect(out.curves!.map((c) => c.tone)).toEqual(['ema9', 'ema21', 'ema50']);
    expect('ema_overlay' in out).toBe(false);
    expect(t.ema_overlay).toHaveLength(3);
  });
  it('identity: nothing hidden and no served lines → the same object', () => {
    const t = tile();
    delete t.ema_overlay;
    expect(filterTile(t, new Set())).toBe(t);
    expect(filterTile(tile(), new Set()).curves).toHaveLength(5);
  });
  it('SMA 50 and EMA 50 together are two lines, two labels, two colours; hiding one keeps the other', () => {
    const t = tile({ curves: [curve('sma50', '50 SMA')] });
    const h = minus(defaultHidden(), 'ema50');
    const out = filterTile(t, h);
    expect(out.curves!.map((c) => c.tone)).toEqual(['sma50', 'ema50']);
    expect(curveLabels(out.curves).map((l) => l.label)).toEqual(['50 SMA 10.00', '50 EMA 10.00']);
    expect(toneColor('sma50')).not.toBe(toneColor('ema50'));
    expect(tones(t, new Set([...h, 'sma50']))).toEqual(['ema50']);
  });
});

describe('the remembered boxes', () => {
  const save = (h: Set<string>) => { saveHidden(h); return loadHidden(); };
  it('ticking the 50 survives a reload; the 21 stays off; v2 never holds either', () => {
    const got = save(minus(loadHidden(), 'ema50'));
    expect(got.has('ema50')).toBe(false);
    expect(got.has('ema21')).toBe(true);
    expect(JSON.parse(window.localStorage.getItem(V2)!)).not.toEqual(expect.arrayContaining(['ema21']));
    expect(JSON.parse(window.localStorage.getItem('cm-ema-boxes-v1')!)).toEqual({ ema21: false, ema50: true });
  });
  it('a v2 set saved before today keeps every choice, and the index box is ticked', () => {
    window.localStorage.setItem(V2, JSON.stringify(['sma200', 'demand']));
    expect([...loadHidden()].sort()).toEqual(['demand', 'ema21', 'ema50', 'sma200']);
  });
  it.each(['junk', '[]', '{"ema50":"yes"}', '{"ema50":1}'])('NEGATIVE: a junk box store %s → both off, v2 untouched', (raw) => {
    window.localStorage.setItem(V2, '["fvg"]');
    window.localStorage.setItem('cm-ema-boxes-v1', raw);
    expect([...loadHidden()]).toEqual(['fvg', 'ema21', 'ema50']);
  });
  it('rollback replay: the older build ticks and saves in between; the 50 is still shown, the 21 still hidden', () => {
    save(minus(loadHidden(), 'ema50'));
    // The build of 0f75261f, copied: it drops names it does not know, and writes v2 whole.
    const oldKeys = new Set(OVERLAY_GROUPS.map((g) => g.key).filter((k) => !['ema21', 'ema50', 'ema_index'].includes(k)));
    const oldLoad = () => new Set((JSON.parse(window.localStorage.getItem(V2)!) as string[]).filter((k) => oldKeys.has(k)));
    const oldSave = (h: Set<string>) => window.localStorage.setItem(V2, JSON.stringify([...h]));
    const h = oldLoad();
    h.add('sma20');
    oldSave(h);
    const back = loadHidden();
    expect(back.has('sma20')).toBe(true);
    expect(back.has('ema50')).toBe(false);
    expect(back.has('ema21')).toBe(true);
  });
});
