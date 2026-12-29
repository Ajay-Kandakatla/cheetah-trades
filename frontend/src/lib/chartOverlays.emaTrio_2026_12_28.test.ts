/* The ledger's 21 EMA and 50 EMA boxes (2026-12-28; on by default since 21:03 CT, spec all-charts rev 2 §3.1). NEGATIVES: a
 * box he unticked stays unticked; a rollback to the older build and back never moves his choice; SMA 50 is not EMA 50. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { curveLabels, toneColor, type CmCurve, type CmTile } from './chartMaps';
import { defaultHidden, emaShown, filterTile, LATE_DEFAULT_SHOWN, loadHidden, OVERLAY_GROUPS, presentGroups, saveHidden } from './chartOverlays';

const V2 = 'cm-hidden-overlays-v2';
const curve = (tone: string, label: string, v = 10): CmCurve => ({ tone, label, values: [v, v, v] } as CmCurve);
const served = () => [curve('ema21', '21 EMA'), curve('ema50', '50 EMA')];
const tile = (over: Partial<CmTile> = {}): CmTile => ({
  symbol: 'X', href: '/x', markers: [], stats: [], why: '', bands: [], lines: [],
  bars: ['a', 'b', 'c'].map((t) => ({ t, o: 10, h: 11, l: 9, c: 10, v: 1 })),
  curves: [curve('ema9', '9 EMA'), curve('sma20', '20 SMA'), curve('sma200', '200 SMA')], ema_overlay: served(), ...over,
});
const tones = (t: CmTile, hidden: Set<string>) => (filterTile(t, hidden).curves || []).map((c) => c.tone);
const plus = (s: Set<string>, ...k: string[]) => new Set([...s, ...k]);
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
    const got = OVERLAY_GROUPS.slice(at, at + 3);
    expect(got.map((g) => [g.key, g.label])).toEqual([
      ['ema9', '9 EMA'], ['ema21', '21 EMA'], ['ema50', '50 EMA']]);
    for (const g of got) expect(g.swatch).toBe(toneColor(g.key as 'ema9'));
    for (const g of got.slice(1)) { expect(g.hint).toContain('own bars'); expect(g.hint).toContain('a drawing, not a signal'); }
  });
  it('appear only where a tile carries the lines; NEGATIVE: no box for an empty `ema_overlay`, and no index / sector box', () => {
    expect(keys([tile()])).toEqual(expect.arrayContaining(['ema9', 'ema21', 'ema50']));
    for (const ema_overlay of [undefined, null, []]) {
      for (const k of ['ema21', 'ema50']) expect(keys([tile({ ema_overlay })])).not.toContain(k);
    }
    expect(OVERLAY_GROUPS.some((g) => /index|sector/i.test(g.key + g.label))).toBe(false);
  });
});

describe('what a tile draws', () => {
  it('a browser that never touched them shows all three', () => {
    expect(LATE_DEFAULT_SHOWN).toBe(true);
    expect(tones(tile(), loadHidden())).toEqual(['ema9', ...SMAS, 'ema21', 'ema50']);
    expect([...emaShown(loadHidden())]).toEqual([9, 21, 50]);
  });
  it('one box moves one line, the 9 included', () => {
    expect(tones(tile(), plus(defaultHidden(), 'ema9'))).toEqual([...SMAS, 'ema21', 'ema50']);
    expect(tones(tile(), plus(defaultHidden(), 'ema21'))).toEqual(['ema9', ...SMAS, 'ema50']);
    expect(tones(tile(), plus(defaultHidden(), 'ema21', 'ema50'))).toEqual(['ema9', ...SMAS]);
    expect([...emaShown(plus(defaultHidden(), 'ema50'))]).toEqual([9, 21]);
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
    const h = plus(defaultHidden(), 'ema21');
    const out = filterTile(t, h);
    expect(out.curves!.map((c) => c.tone)).toEqual(['sma50', 'ema50']);
    expect(curveLabels(out.curves).map((l) => l.label)).toEqual(['50 SMA 10.00', '50 EMA 10.00']);
    expect(toneColor('sma50')).not.toBe(toneColor('ema50'));
    expect(tones(t, new Set([...h, 'sma50']))).toEqual(['ema50']);
  });
});

describe('the remembered boxes', () => {
  const save = (h: Set<string>) => { saveHidden(h); return loadHidden(); };
  it('NEGATIVE: unticking the 21 survives a reload; the 50 stays on; v2 never holds either', () => {
    const got = save(plus(loadHidden(), 'ema21'));
    expect(got.has('ema21')).toBe(true);
    expect(got.has('ema50')).toBe(false);
    const v2 = JSON.parse(window.localStorage.getItem(V2)!) as string[];
    for (const k of ['ema21', 'ema50']) expect(v2).not.toContain(k);
    expect(JSON.parse(window.localStorage.getItem('cm-ema-boxes-v1')!)).toEqual({ ema21: false, ema50: true });
    expect([...save(new Set(['ema21', 'ema50']))]).toEqual(['ema21', 'ema50']);
  });
  it('a v2 set saved before today keeps every choice; NEGATIVE: a 9 he hid stays hidden beside the new 21 and 50', () => {
    window.localStorage.setItem(V2, JSON.stringify(['sma200', 'demand', 'ema9']));
    expect([...loadHidden()].sort()).toEqual(['demand', 'ema9', 'sma200']);
    expect(tones(tile(), loadHidden())).toEqual(['sma20', 'ema21', 'ema50']);
  });
  it.each(['junk', '[]', '{"ema50":"yes"}', '{"ema50":1}', '{"ema50":null}'])('a junk box store %s → both on, v2 untouched', (raw) => {
    window.localStorage.setItem(V2, '["fvg"]');
    window.localStorage.setItem('cm-ema-boxes-v1', raw);
    expect([...loadHidden()]).toEqual(['fvg']);
  });
  it('rollback replay: the older build ticks and saves in between; the 50 is still shown, the 21 still hidden', () => {
    save(plus(loadHidden(), 'ema21'));
    // The build of 0f75261f, copied: it drops names it does not know, and writes v2 whole.
    const oldKeys = new Set(OVERLAY_GROUPS.map((g) => g.key).filter((k) => !['ema21', 'ema50'].includes(k)));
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
