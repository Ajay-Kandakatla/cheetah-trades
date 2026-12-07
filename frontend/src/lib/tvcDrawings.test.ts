/* ⇄ TV-style chart — his drawings (tvchart rev 2 §3.4, fe-lib, 2026-12-06). Ajay 2026-12-06: horizontal line / trend
 * line / delete / clear, picks remembered. NEGATIVES [C1, P3]: an unknown basis on either side, the same split, or an
 * OLDER served split never hides a line; a line left of the loaded bars waits (null); junk JSON → an empty set. */
import { describe, expect, it } from 'vitest';
import type { TvcBar } from './tvcBars';
import {
  TVC_DRAW_COLOR, TVC_DRAW_PER_SYM_MAX, TVC_HIT_PX, tvcAddDrawing, tvcCleanDrawSet, tvcClearDrawings, tvcDrawShown,
  tvcDrawStale, tvcHit, tvcLogicalOf, tvcRemoveDrawing, tvcTimeOfLogical, type TvcDrawSet, type TvcDrawing,
} from './tvcDrawings';

const T0 = Date.parse('2026-12-07T14:30:00Z') / 1000;      // 09:30 ET
const mk = (step: number, n: number): TvcBar[] =>
  Array.from({ length: n }, (_, i) => ({ t: T0 + i * step, x: T0 - 5 * 3600 + i * step, o: 1, h: 1, l: 1, c: 1, v: 1, s: null }));

describe('anchors on the t scale', () => {
  const b5 = mk(300, 10);
  it('tvcLogicalOf: exact / between / right of the last bar / left of the first (null)', () => {
    expect(tvcLogicalOf(b5, T0 + 600, 300)).toBe(2);
    expect(tvcLogicalOf(b5, T0 + 750, 300)).toBe(2.5);
    expect(tvcLogicalOf(b5, T0 + 9 * 300 + 600, 300)).toBe(11);
    expect(tvcLogicalOf(b5, T0 - 1, 300)).toBeNull();
    expect(tvcLogicalOf([], T0, 300)).toBeNull();
  });
  it('a gap between bars is linear between the neighbours', () => {
    const gap = [...mk(300, 2), { ...mk(300, 1)[0], t: T0 + 3000, x: T0 + 3000 - 5 * 3600 }];
    expect(tvcLogicalOf(gap, T0 + 300 + 1350, 300)).toBe(1.5);
  });
  it('tvcTimeOfLogical inverts it', () => {
    for (const L of [0, 2, 2.5, 9, 11.5]) expect(tvcLogicalOf(b5, tvcTimeOfLogical(b5, L, 300)!, 300)).toBeCloseTo(L, 10);
    expect(tvcTimeOfLogical(b5, -0.5, 300)).toBeNull();
    expect(tvcTimeOfLogical([], 1, 300)).toBeNull();
  });
  it('the same trend line maps onto 1m, 5m and 1h bars', () => {
    const a = T0 + 600, b = T0 + 3000;                       // 09:40 → 10:20
    const m1 = mk(60, 120), m5 = mk(300, 24), h1 = mk(3600, 3);
    expect([tvcLogicalOf(m1, a, 60), tvcLogicalOf(m1, b, 60)]).toEqual([10, 50]);
    expect([tvcLogicalOf(m5, a, 300), tvcLogicalOf(m5, b, 300)]).toEqual([2, 10]);
    expect(tvcLogicalOf(h1, a, 3600)).toBeCloseTo(600 / 3600, 10);
    expect(tvcLogicalOf(h1, b, 3600)).toBeCloseTo(3000 / 3600, 10);
  });
});

describe('tvcHit', () => {
  const toX = (t: number) => t - T0;
  const toY = (p: number) => 100 - p;
  it('trend: 5 px true, 7 px false; an hline anywhere along x', () => {
    const tr: TvcDrawing = { id: 'a', kind: 'trend', a: { t: T0, p: 0 }, b: { t: T0 + 100, p: 0 }, color: TVC_DRAW_COLOR };
    expect(tvcHit(tr, 50, 100 + 5, toX, toY)).toBe(true);
    expect(tvcHit(tr, 50, 100 + 7, toX, toY)).toBe(false);
    expect(tvcHit(tr, 100 + 7, 100, toX, toY)).toBe(false);   // past the end of the segment
    const hl: TvcDrawing = { id: 'h', kind: 'hline', p: 40, color: TVC_DRAW_COLOR };
    expect(tvcHit(hl, -5000, 60 + TVC_HIT_PX, toX, toY)).toBe(true);
    expect(tvcHit(hl, 99999, 60 + TVC_HIT_PX + 1, toX, toY)).toBe(false);
  });
  it('NEGATIVE: an anchor off the scale (null) → false', () => {
    const tr: TvcDrawing = { id: 'a', kind: 'trend', a: { t: T0, p: 0 }, b: { t: T0 + 100, p: 0 }, color: TVC_DRAW_COLOR };
    expect(tvcHit(tr, 50, 100, () => null, toY)).toBe(false);
    expect(tvcHit({ id: 'h', kind: 'hline', p: 1, color: TVC_DRAW_COLOR }, 1, 1, toX, () => null)).toBe(false);
  });
});

describe('the one-basis rule [C1, P3]', () => {
  const SPLIT = '2026-12-07:22:1';
  const hl = (id: string, p = 1): TvcDrawing => ({ id, kind: 'hline', p, color: TVC_DRAW_COLOR });
  it('stored "" + served a split → stale: nothing drawn; an add starts a NEW set on the served basis', () => {
    const s: TvcDrawSet = { basis: '', items: [hl('a'), hl('b')] };
    expect(tvcDrawStale('', SPLIT)).toBe(true);
    expect(tvcDrawShown(s, SPLIT)).toEqual([]);
    expect(tvcAddDrawing(s, hl('c'), SPLIT)).toEqual({ basis: SPLIT, items: [hl('c')] });
  });
  it('an older stored split + a newer served one → stale', () => {
    expect(tvcDrawStale('2025-01-02:2:1', SPLIT)).toBe(true);
  });
  it('NEGATIVE — never stale: equal strings; served null; stored null; served "" with a stored split; served OLDER', () => {
    expect(tvcDrawStale(SPLIT, SPLIT)).toBe(false);
    expect(tvcDrawStale('', '')).toBe(false);
    expect(tvcDrawStale(SPLIT, null)).toBe(false);
    expect(tvcDrawStale('', null)).toBe(false);
    expect(tvcDrawStale(null, SPLIT)).toBe(false);
    expect(tvcDrawStale(null, null)).toBe(false);
    expect(tvcDrawStale(SPLIT, '')).toBe(false);
    expect(tvcDrawStale(SPLIT, '2025-01-02:2:1')).toBe(false);
    expect(tvcDrawStale('', 'junk')).toBe(false);
  });
  it('NEGATIVE: a set drawn on "" stays shown and is NOT replaced by an add while the served basis is null', () => {
    const s: TvcDrawSet = { basis: '', items: [hl('a')] };
    expect(tvcDrawShown(s, null)).toEqual([hl('a')]);
    expect(tvcAddDrawing(s, hl('b'), null)).toEqual({ basis: '', items: [hl('a'), hl('b')] });
  });
  it('the later KNOWN basis is the one kept', () => {
    expect(tvcAddDrawing({ basis: null, items: [hl('a')] }, hl('b'), SPLIT).basis).toBe(SPLIT);
    expect(tvcAddDrawing({ basis: SPLIT, items: [hl('a')] }, hl('b'), '').basis).toBe(SPLIT);
    expect(tvcAddDrawing({ basis: SPLIT, items: [hl('a')] }, hl('b'), '2025-01-02:2:1').basis).toBe(SPLIT);
    expect(tvcAddDrawing({ basis: '', items: [] }, hl('b'), '').basis).toBe('');
  });
  it('remove, clear, and the per-symbol cap (the newest kept)', () => {
    const s: TvcDrawSet = { basis: '', items: [hl('a'), hl('b')] };
    expect(tvcRemoveDrawing(s, 'a').items).toEqual([hl('b')]);
    expect(tvcRemoveDrawing(s, 'zz').items).toHaveLength(2);
    expect(tvcClearDrawings(SPLIT)).toEqual({ basis: SPLIT, items: [] });
    let big: TvcDrawSet = { basis: '', items: [] };
    for (let i = 0; i < TVC_DRAW_PER_SYM_MAX + 3; i++) big = tvcAddDrawing(big, hl(`d${i}`, i + 1), '');
    expect(big.items).toHaveLength(TVC_DRAW_PER_SYM_MAX);
    expect(big.items[big.items.length - 1].id).toBe(`d${TVC_DRAW_PER_SYM_MAX + 2}`);
    expect(big.items[0].id).toBe('d3');
  });
});

describe('tvcCleanDrawSet', () => {
  it('NEGATIVE: junk JSON → an empty set', () => {
    for (const j of [null, undefined, 'x', 3, [], { items: 'x' }]) expect(tvcCleanDrawSet(j)).toEqual({ basis: null, items: [] });
  });
  it('bad items dropped, a bad colour → the default, ids unique; a good set round-trips', () => {
    const good: TvcDrawSet = { basis: '2026-12-07:22:1', items: [
      { id: 'h', kind: 'hline', p: 1.5, color: '#ff0000' },
      { id: 't', kind: 'trend', a: { t: T0, p: 1 }, b: { t: T0 + 300, p: 2 }, color: TVC_DRAW_COLOR },
    ] };
    expect(tvcCleanDrawSet(JSON.parse(JSON.stringify(good)))).toEqual(good);
    const c = tvcCleanDrawSet({ basis: 5, items: [{ id: 'h', kind: 'hline', p: 'x' }, { id: 'h2', kind: 'hline', p: 2, color: 'red' },
      { id: 'h2', kind: 'hline', p: 3 }, { kind: 'hline', p: 1 }, { id: 't', kind: 'trend', a: { t: 1 }, b: { t: 2, p: 2 } },
      { id: 'z', kind: 'circle' }] });
    expect(c).toEqual({ basis: null, items: [{ id: 'h2', kind: 'hline', p: 2, color: TVC_DRAW_COLOR }] });
  });
});
