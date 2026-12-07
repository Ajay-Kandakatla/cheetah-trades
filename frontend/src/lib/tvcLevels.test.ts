/* ⇄ TV-style chart — the served entry / trigger and stop lines as TV levels (tvdefault rev 2 §3.4 / §4.1, fe-lib,
 * 2026-12-07, [relayed]). Ajay 2026-12-07: "Can you default trading view on the top not the button on the chart itself the
 * house button but on the top. Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it".
 * Fixtures copied from the THREE builders (🚩 tab._tile_lines — FGL / REKR from the saved board read; 👀
 * gg_entry.lines_of; 🧨 divergence_tab `ENTRY x`). NEGATIVES: a last-session or non-ok row draws nothing [C1], a label is
 * never re-worded [C5], two pairs never merge [C9], pullback / other tones / junk prices never qualify, no margins key when
 * no bound moved [C2]. */
import { describe, expect, it } from 'vitest';
import { barDomain, toneColor, type CmLine, type CmLineTone, type CmTile } from './chartMaps';
import { BOX_H } from './labelLayout';
import { planLines } from './zoneChart';
import { ggcRow, type GgcPayload } from './gajjalaCardView';
import type { GgTile } from './gajjala';
import type { GgwFrame, GgwRow } from './gajjalaWatch';
import {
  TVC_LEVEL_DASH, TVC_LEVEL_GG_SRC, TVC_LEVEL_PRIORITY, tvcLevelAutoscale, tvcLevelScale, tvcLevelSideOf, tvcLevelsOf,
  tvcToneHex, type TvcAutoscale, type TvcLevel,
} from './tvcLevels';

/* ── fixtures, verbatim from the builders ─────────────────────────────── */
/** 🚩 card shape (tab._tile_lines), FGL from the saved board read. */
const FGL: CmLine[] = [
  { price: 1.7, label: 'TRIGGER 1.70', tone: 'buy', text: '1.70' },
  { price: 1.54, label: 'STOP 1.54', tone: 'stop', text: '1.54' },
];
/** 🚩 card shape, REKR — a sub-dollar stop with four decimals. */
const REKR: CmLine[] = [
  { price: 0.29, label: 'TRIGGER 0.29', tone: 'buy', text: '0.29' },
  { price: 0.2899, label: 'STOP 0.2899', tone: 'stop', text: '0.2899' },
];
/** 🚩 card shape, the NUAI half-cent trigger ("The entry getting changed.."). */
const NUAI: CmLine[] = [
  { price: 3.605, label: 'TRIGGER 3.61', tone: 'buy', text: '3.61' },
  { price: 3.4, label: 'STOP 3.40', tone: 'stop', text: '3.40' },
];
/** 👀 Watch shape (gg_entry.lines_of): gg_enter + stop, the second pick `ctx`. */
const WATCH: CmLine[] = [
  { price: 3.61, label: '🎾 GG entry 3.61', tone: 'gg_enter', text: '3.61', src: 'gg', setup: 'reversal_squeeze', kind: 'trigger' },
  { price: 3.4, label: '🎾 stop 3.40', tone: 'stop', text: '3.40', src: 'gg', setup: 'reversal_squeeze', kind: 'stop' },
  { price: 4.1, label: '🦋 GG trigger 4.10', tone: 'gg_level', text: '4.10', src: 'gg', setup: 'kiss_fly', kind: 'trigger', ctx: true },
  { price: 3.9, label: '🦋 stop 3.90', tone: 'stop', text: '3.90', src: 'gg', setup: 'kiss_fly', kind: 'stop', ctx: true },
];
/** 🧨 divergence card shape (divergence_tab.py:386) — no stop line. */
const BOOM: CmLine[] = [{ price: 2.31, label: 'ENTRY 2.31', tone: 'buy', text: '2.31' }];
/** 📍 pullback line (pb_lines) — never a level. */
const PB: CmLine = { price: 3.5, label: '📍 FVG 3.50', tone: 'alt_entry', text: '3.50', src: 'pb', kind: 'fvg', ctx: true };

const tile = (lines: CmLine[]): CmTile => ({
  symbol: 'X', href: '', bars: [], bands: [], lines, markers: [], stats: [], why: '',
});
const frame = (tf: string, lines: CmLine[]): GgwFrame => ({
  tf, label: tf, tile: tile(lines), axis: null, ema_tail: null, ema_cross: null, uptrend: null, held: null, run_bases: null,
  ema_blink: null,
} as GgwFrame);
type R = Pick<GgwRow, 'frames' | 'from_session' | 'state'>;
const row = (lines: CmLine[][], over: Partial<R> = {}): R => ({
  state: 'ok', from_session: null, frames: lines.map((l, i) => frame(['15m', '5m', '1m'][i] ?? `f${i}`, l)), ...over,
});
const hexOf = (t: CmLineTone) => /#[0-9a-f]{3,8}/i.exec(toneColor(t))![0];

describe('tvcLevelsOf — the three builders', () => {
  it('🚩 card shape → entry (solid, the buy hex) + stop (dashed, the stop hex), labels verbatim, price untouched', () => {
    const lv = tvcLevelsOf(row([FGL]));
    expect(lv).toEqual([
      { side: 'entry', price: 1.7, label: 'TRIGGER 1.70', color: hexOf('buy'), dashed: false, ctx: false },
      { side: 'stop', price: 1.54, label: 'STOP 1.54', color: hexOf('stop'), dashed: true, ctx: false },
    ]);
    expect(tvcLevelsOf(row([REKR])).map((l) => [l.price, l.label])).toEqual([[0.29, 'TRIGGER 0.29'], [0.2899, 'STOP 0.2899']]);
    expect(tvcLevelsOf(row([NUAI]))[0]).toMatchObject({ price: 3.605, label: 'TRIGGER 3.61' });
  });
  it('👀 Watch shape → gg_enter / gg_level entries + stops, ctx carried, dashed (not buy)', () => {
    const lv = tvcLevelsOf(row([WATCH]));
    expect(lv.map((l) => [l.side, l.price, l.label, l.ctx, l.dashed])).toEqual([
      ['entry', 3.61, '🎾 GG entry 3.61', false, true],
      ['stop', 3.4, '🎾 stop 3.40', false, true],
      ['entry', 4.1, '🦋 GG trigger 4.10', true, true],
      ['stop', 3.9, '🦋 stop 3.90', true, true],
    ]);
    expect(lv[0].color).toBe(hexOf('gg_enter'));
    expect(lv[2].color).toBe(hexOf('gg_level'));
  });
  it('[C5] 🧨 card → ONE level, side entry, label exactly "ENTRY 2.31"', () => {
    expect(tvcLevelsOf(row([BOOM]))).toEqual([
      { side: 'entry', price: 2.31, label: 'ENTRY 2.31', color: hexOf('buy'), dashed: false, ctx: false },
    ]);
  });
  it('NEGATIVE [C5]: across every fixture no label is changed, prefixed or re-worded', () => {
    for (const fx of [FGL, REKR, NUAI, WATCH, BOOM]) {
      const served = new Set(fx.map((l) => l.label));
      for (const l of tvcLevelsOf(row([fx]))) expect(served.has(l.label)).toBe(true);
    }
    const boom = tvcLevelsOf(row([BOOM]))[0].label;
    for (const w of ['TRIGGER', 'GG', 'Gajjala']) expect(boom).not.toContain(w);
  });
  it('NEGATIVE: a High SI / diverging card (lines: []) → []', () => {
    expect(tvcLevelsOf(row([[], [], []]))).toEqual([]);
  });
});

describe('tvcLevelsOf — the row rule [C1]', () => {
  it('NEGATIVE: a row from another session with served lines → []', () => {
    expect(tvcLevelsOf(row([FGL], { from_session: '2026-12-04' }))).toEqual([]);
  });
  it('NEGATIVE: a row not ok (no_bars, pending, failed) with served lines → []', () => {
    for (const st of ['no_bars', 'pending', 'failed', 'no_prints', 'over_budget', '', undefined]) {
      expect(tvcLevelsOf(row([FGL], { state: st as GgwRow['state'] }))).toEqual([]);
    }
  });
  it('through the real builder: ggcRow of a last-session payload → []; the same payload today → both levels', () => {
    const card = { ...tile(FGL), symbol: 'FGL', tf: '5m' } as GgTile;
    const pay: GgcPayload = {
      state: 'ok', symbol: 'FGL', session: '2026-12-04', is_today: false, in_window: true, as_of_et: null, stale: false,
      text: null, frames: [frame('15m', []), frame('5m', [])],
    };
    expect(tvcLevelsOf(ggcRow(card, pay))).toEqual([]);
    const today = tvcLevelsOf(ggcRow(card, { ...pay, is_today: true }));
    expect(today.map((l) => [l.side, l.label])).toEqual([['entry', 'TRIGGER 1.70'], ['stop', 'STOP 1.54']]);
    expect(tvcLevelsOf(ggcRow(card, { ...pay, is_today: true, text: 'no bars yet' }))).toEqual([]);
  });
  it('NEGATIVE: null / undefined / frames [] / no lines → []', () => {
    expect(tvcLevelsOf(null)).toEqual([]);
    expect(tvcLevelsOf(undefined)).toEqual([]);
    expect(tvcLevelsOf(row([]))).toEqual([]);
    expect(tvcLevelsOf({ state: 'ok', from_session: null, frames: undefined as unknown as GgwFrame[] })).toEqual([]);
  });
});

describe('tvcLevelsOf — which lines', () => {
  it('[C9] two pairs one tick apart → FOUR levels in served order, none merged', () => {
    const two: CmLine[] = [
      { price: 1.7, label: 'TRIGGER 1.70', tone: 'buy', text: '1.70' },
      { price: 1.54, label: 'STOP 1.54', tone: 'stop', text: '1.54' },
      { price: 1.71, label: 'TRIGGER 1.71', tone: 'buy', text: '1.71' },
      { price: 1.55, label: 'STOP 1.55', tone: 'stop', text: '1.55' },
    ];
    expect(tvcLevelsOf(row([two])).map((l) => l.label)).toEqual(['TRIGGER 1.70', 'STOP 1.54', 'TRIGGER 1.71', 'STOP 1.55']);
  });
  it('the same pair on three frames → one level per (side, price); a repeated pair on one frame → once', () => {
    expect(tvcLevelsOf(row([FGL, FGL, FGL]))).toHaveLength(2);
    expect(tvcLevelsOf(row([[...FGL, ...FGL]]))).toHaveLength(2);
  });
  it('first frame without a qualifying line, second with → taken from the second; the row is not mutated', () => {
    const r = row([[PB], REKR, FGL]);
    const snap = JSON.stringify(r);
    expect(tvcLevelsOf(r).map((l) => l.label)).toEqual(['TRIGGER 0.29', 'STOP 0.2899']);
    expect(JSON.stringify(r)).toBe(snap);
  });
  it('NEGATIVE: stop absent → the entry only; entry absent → the stop only', () => {
    expect(tvcLevelsOf(row([[FGL[0]]])).map((l) => l.side)).toEqual(['entry']);
    expect(tvcLevelsOf(row([[FGL[1]]])).map((l) => l.side)).toEqual(['stop']);
  });
  it('NEGATIVE: a pullback line, other tones, a gg line of another kind, a no-src buy line WITH a kind → never', () => {
    const never: CmLine[] = [
      PB,
      ...(['now', 'ownstop', 'target', 'key', 'key_broken', 'alt_entry', 'poc', 'va', 'neutral'] as CmLineTone[])
        .map((tone) => ({ price: 2, label: `X ${tone}`, tone })),
      { price: 2, label: 'GG x', tone: 'gg_enter', src: 'gg', kind: 'target' },
      { price: 2, label: 'GG y', tone: 'stop', src: 'gg' },
      { price: 2, label: 'BUY 2', tone: 'buy', kind: 'trigger' },
      { price: 2, label: 'STOP 2', tone: 'stop', src: 'pb' },
    ];
    expect(tvcLevelsOf(row([never]))).toEqual([]);
    for (const l of never) expect(tvcLevelSideOf(l)).toBeNull();
    expect(tvcLevelSideOf({ ...WATCH[0], src: TVC_LEVEL_GG_SRC })).toBe('entry');
  });
  it('NEGATIVE: price 0, negative, NaN, Infinity, a string, true → never; label "" / missing → never', () => {
    for (const price of [0, -1.5, NaN, Infinity, -Infinity, '3.61', true, null]) {
      expect(tvcLevelsOf(row([[{ ...FGL[0], price: price as number }]]))).toEqual([]);
    }
    expect(tvcLevelsOf(row([[{ ...FGL[0], label: '' }]]))).toEqual([]);
    expect(tvcLevelsOf(row([[{ ...FGL[0], label: undefined as unknown as string }]]))).toEqual([]);
  });
});

describe('constants pinned to their sources', () => {
  it('tvcToneHex of buy, stop, gg_enter, gg_level is a hex that toneColor(tone) contains', () => {
    for (const t of ['buy', 'stop', 'gg_enter', 'gg_level'] as CmLineTone[]) {
      const h = tvcToneHex(t)!;
      expect(h).toMatch(/^#[0-9a-f]{3,8}$/i);
      expect(toneColor(t)).toContain(h);
    }
  });
  it('TVC_LEVEL_DASH == PatternChart.lineDash default, and that source still makes buy solid', async () => {
    const src = (await import('../components/PatternChart.tsx?raw')).default as string;
    const fn = src.slice(src.indexOf('const lineDash'), src.indexOf('const lineDash') + 400);
    expect(fn).toContain(`'${TVC_LEVEL_DASH.join(',')}'`);
    expect(fn).toMatch(/tone === 'buy'[^?]*\? undefined/);
  });
  it('TVC_LEVEL_PRIORITY equals planLines\' own stop / buy priorities; NEG the stop is the lower number', () => {
    const specs = planLines({
      plan: { stop: 9, target: null }, entry_zone: { lo: 10, hi: 10.5 }, last_price: null, zone_broken: false,
    } as unknown as Parameters<typeof planLines>[0]);
    const pri = (k: string) => specs.find((s) => (s as { kind?: string }).kind === k)!.priority;
    expect(TVC_LEVEL_PRIORITY.stop).toBe(pri('stop'));
    expect(TVC_LEVEL_PRIORITY.entry).toBe(pri('buy'));
    expect(TVC_LEVEL_PRIORITY.stop).toBeLessThan(TVC_LEVEL_PRIORITY.entry);
  });
});

/* ── the price scale ──────────────────────────────────────────────────── */
const lv = (price: number, side: TvcLevel['side'] = 'entry', ctx = false): TvcLevel =>
  ({ side, price, label: `L ${price}`, color: '#000000', dashed: side !== 'entry', ctx });

describe('tvcLevelScale — the House rule (barDomain, no pad)', () => {
  const base = { minValue: 10, maxValue: 12 };
  it('base null → null; no level / all ctx / every level inside → the SAME object', () => {
    expect(tvcLevelScale(null, [lv(11)])).toBeNull();
    expect(tvcLevelScale(base, [])).toBe(base);
    expect(tvcLevelScale(base, [lv(13, 'entry', true), lv(9, 'stop', true)])).toBe(base);
    expect(tvcLevelScale(base, [lv(11), lv(10.5, 'stop')])).toBe(base);
  });
  it('a level within one height above → maxValue = the level; below → minValue = the level', () => {
    expect(tvcLevelScale(base, [lv(13)])).toEqual({ minValue: 10, maxValue: 13 });
    expect(tvcLevelScale(base, [lv(9, 'stop')])).toEqual({ minValue: 9, maxValue: 12 });
  });
  it('NEGATIVE: a level more than one height away → the same object', () => {
    expect(tvcLevelScale(base, [lv(14.5)])).toBe(base);
    expect(tvcLevelScale(base, [lv(7.5, 'stop')])).toBe(base);
  });
  it('NEGATIVE: a base bound NaN / Infinity → the SAME object, never barDomain\'s no-bars {0, 1}', () => {
    for (const b of [{ minValue: NaN, maxValue: NaN }, { minValue: NaN, maxValue: 12 }, { minValue: 10, maxValue: NaN },
      { minValue: -Infinity, maxValue: 12 }, { minValue: 10, maxValue: Infinity }]) {
      expect(tvcLevelScale(b, [lv(13), lv(9, 'stop')])).toBe(b);
    }
  });
  it('equal to barDomain for the same inputs', () => {
    const levels = [lv(13.2), lv(8.4, 'stop'), lv(20)];
    const d = barDomain([{ t: '', o: 12, h: 12, l: 10, c: 10, v: 0 }], [],
      levels.map((l) => ({ price: l.price, label: l.label, tone: 'buy' as const })), 0);
    expect(tvcLevelScale(base, levels)).toEqual({ minValue: d.lo, maxValue: d.hi });
  });
});

describe('tvcLevelAutoscale [C2]', () => {
  const info = (over: Partial<TvcAutoscale> = {}): TvcAutoscale => ({ priceRange: { minValue: 10, maxValue: 12 }, ...over });
  it('base null → null; priceRange null → the same object', () => {
    expect(tvcLevelAutoscale(null, [lv(13)])).toBeNull();
    const nil: TvcAutoscale = { priceRange: null };
    expect(tvcLevelAutoscale(nil, [lv(13)])).toBe(nil);
  });
  it('NEGATIVE: no bound moved → the SAME object and no margins key added', () => {
    const b = info();
    const got = tvcLevelAutoscale(b, [lv(11), lv(10.5, 'stop')])!;
    expect(got).toBe(b);
    expect('margins' in got).toBe(false);
    expect(tvcLevelAutoscale(b, [])).toBe(b);
  });
  it('a level above → maxValue = the level, margins { above: BOX_H, below: 0 }', () => {
    expect(tvcLevelAutoscale(info(), [lv(13)])).toEqual({ priceRange: { minValue: 10, maxValue: 13 }, margins: { above: BOX_H, below: 0 } });
  });
  it('a level below → minValue = the level, margins { above: 0, below: BOX_H }', () => {
    expect(tvcLevelAutoscale(info(), [lv(9, 'stop')])).toEqual({ priceRange: { minValue: 9, maxValue: 12 }, margins: { above: 0, below: BOX_H } });
  });
  it('one above and one below → both BOX_H', () => {
    expect(tvcLevelAutoscale(info(), [lv(13), lv(9, 'stop')])!.margins).toEqual({ above: BOX_H, below: BOX_H });
  });
  it('base margins { above: 30, below: 4 } with a level below → above stays 30, below becomes BOX_H', () => {
    expect(tvcLevelAutoscale(info({ margins: { above: 30, below: 4 } }), [lv(9, 'stop')])!.margins).toEqual({ above: 30, below: BOX_H });
    expect(tvcLevelAutoscale(info({ margins: { above: 30, below: 40 } }), [lv(9, 'stop')])!.margins).toEqual({ above: 30, below: 40 });
  });
  it('NEGATIVE: priceRange NaN (critic probe: entry 0.29, stop 0.2899) → the SAME object, no {0, 1} range, no margins', () => {
    const b: TvcAutoscale = { priceRange: { minValue: NaN, maxValue: NaN } };
    const got = tvcLevelAutoscale(b, [lv(0.29), lv(0.2899, 'stop')])!;
    expect(got).toBe(b);
    expect(got.priceRange).toBe(b.priceRange);
    expect('margins' in got).toBe(false);
  });
  it('NEGATIVE: a ctx level above → the same object', () => {
    const b = info();
    expect(tvcLevelAutoscale(b, [lv(13, 'entry', true)])).toBe(b);
  });
  it('BOX_H is imported from lib/labelLayout, never typed in tvcLevels.ts', async () => {
    const src = (await import('./tvcLevels.ts?raw')).default as string;
    expect(src).toMatch(/import \{ BOX_H \} from '\.\/labelLayout';/);
    expect(src).not.toMatch(/\b16\b/);
    expect(src).not.toMatch(/#[0-9a-f]{6}/i);
  });
});
