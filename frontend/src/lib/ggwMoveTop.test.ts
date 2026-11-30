/* ⬆ lib/ggwMoveTop — the pure helpers of Move to top on 👀 Gajjala's Watch (2026-11-29, spec ggwup §3.2 / §4 WP fe).
 * Ajay 2026-11-29: "Also in the watch list I want to have a custom sort like a Move Up button to move something to top".
 * Positives and NEGATIVES for: who gets ⬆ (his SHOWN non-first rows only), the optimistic move, the snap-back order, the
 * route (built on ggwSymbolPath), the answer parser. Variant B (his pick 2026-11-29, "Separate 'moved' mark"): the server
 * keeps the ⬆ as its own mark, so this module keeps NO ⬆ time in the browser — the 11-29 `ggw.moved` key, its undating
 * and the slid-in helper are gone (asserted below). UNMEASURED — display only. */
import { describe, expect, it } from 'vitest';
import { GGW_PATH, ggwSymbolPath, type GgwBoard, type GgwRow, type GgwRowAuto } from './gajjalaWatch';
import * as LIB from './ggwMoveTop';
import {
  GGW_MOVE_STATES, GGW_MOVE_TOP, ggwCanMoveTop, ggwMoveTop, ggwMoveTopLabel, ggwMoveTopPath, ggwOrderLike, parseGgwMoveAnswer,
} from './ggwMoveTop';
import libSrc from './ggwMoveTop.ts?raw';

const AUTO = (why: string): GgwRowAuto => ({ why } as unknown as GgwRowAuto);
const row = (symbol: string, extra: Partial<GgwRow> = {}): GgwRow => ({
  symbol, state: 'ok', text: null, from_session: null, as_of_et: null, stale: false, frames: [], rang: [],
  auto: null, added_at: null, ...extra,
});
const board = (rows: GgwRow[]): GgwBoard => ({ state: 'ok', rows, symbols: rows.filter((r) => r.auto == null).map((r) => r.symbol) } as unknown as GgwBoard);
const syms = (b: GgwBoard) => b.rows.map((r) => r.symbol);
describe('ggwCanMoveTop — his SHOWN non-first rows only', () => {
  const A = row('A'); const B = row('B'); const C = row('C');
  const seat = row('S', { auto: AUTO('aplus') });
  const pot = row('P', { auto: AUTO('potential') });
  const rules = row('R', { auto: AUTO('rules') });
  const sissr = row('X', { auto: AUTO('sissr') });
  it('true on a his non-first shown row', () => {
    expect(ggwCanMoveTop(B, [A, B, C])).toBe(true);
    expect(ggwCanMoveTop(C, [A, B, C, seat])).toBe(true);
  });
  it('NEGATIVE: false on the first shown his row', () => { expect(ggwCanMoveTop(A, [A, B, C])).toBe(false); });
  it('NEGATIVE: false on 🎯 seat / 🤖 / ✅ / ⛔🩳🔒 rows (all carry auto), even late in the list', () => {
    for (const m of [seat, pot, rules, sissr]) expect(ggwCanMoveTop(m, [A, B, seat, pot, rules, sissr]), m.symbol).toBe(false);
  });
  it('NEGATIVE: false on a row not in shown, and on an empty shown', () => {
    expect(ggwCanMoveTop(C, [A, B])).toBe(false);
    expect(ggwCanMoveTop(B, [])).toBe(false);
  });
  it('NEGATIVE [C6]: rows [A,B,C] shown [B,C] → B false, C true', () => {
    expect(ggwCanMoveTop(B, [B, C])).toBe(false);
    expect(ggwCanMoveTop(C, [B, C])).toBe(true);
  });
  it('the first of his is found past a leading machine row (defensive)', () => {
    expect(ggwCanMoveTop(A, [pot, A, B])).toBe(false);
    expect(ggwCanMoveTop(B, [pot, A, B])).toBe(true);
  });
});

describe('ggwMoveTop — the optimistic move', () => {
  const b = board([row('A', { added_at: '2026-11-20T10:00:00.000+00:00' }), row('B'),
    row('C', { org: { group: 'yours' } as any, added_at: '2026-11-21T10:00:00.000+00:00' }), row('M', { auto: AUTO('potential') })]);
  it('moves to the first-his index, keeps every field, never mutates', () => {
    const before = JSON.stringify(b);
    const n = ggwMoveTop(b, ['C']);
    expect(syms(n)).toEqual(['C', 'A', 'B', 'M']);
    expect(n.rows[0]).toBe(b.rows[2]);
    expect(n.rows[0].org).toEqual({ group: 'yours' });
    expect(n.rows[0].added_at).toBe('2026-11-21T10:00:00.000+00:00');
    expect(n.symbols).toEqual(b.symbols);
    expect(JSON.stringify(b)).toBe(before);
  });
  it('two syms → the last ends first', () => { expect(syms(ggwMoveTop(b, ['B', 'C']))).toEqual(['C', 'B', 'A', 'M']); });
  it('the first-his index sits past a leading machine row (defensive)', () => {
    const odd = board([row('M', { auto: AUTO('potential') }), row('A'), row('B')]);
    expect(syms(ggwMoveTop(odd, ['B']))).toEqual(['M', 'B', 'A']);
  });
  it('NEGATIVE: unknown / machine / already-first / no syms → the SAME object', () => {
    expect(ggwMoveTop(b, ['ZZZ'])).toBe(b);
    expect(ggwMoveTop(b, ['M'])).toBe(b);
    expect(ggwMoveTop(b, ['A'])).toBe(b);
    expect(ggwMoveTop(b, [])).toBe(b);
  });
});

describe('ggwOrderLike — the snap-back', () => {
  const b = board([row('A'), row('B'), row('C'), row('M', { auto: AUTO('potential') })]);
  it('round-trips a moved board to the served order; the same order → SAME object', () => {
    const moved = ggwMoveTop(b, ['C', 'B']);
    const back = ggwOrderLike(moved, syms(b));
    expect(syms(back)).toEqual(['A', 'B', 'C', 'M']);
    expect(ggwOrderLike(b, syms(b))).toBe(b);
  });
  it('NEGATIVE: names not in the order keep their relative place after', () => {
    const moved = ggwMoveTop(b, ['C']);
    expect(syms(ggwOrderLike(moved, ['A', 'B']))).toEqual(['A', 'B', 'C', 'M']);
  });
});

describe('ggwMoveTopPath [C8] + the control words + the answer', () => {
  it('== `${ggwSymbolPath(x)}/top` (one template), and GGW_PATH + "/symbols/OMH/top" for " omh "', () => {
    for (const x of ['BRK.B', ' omh ', 'AMD']) expect(ggwMoveTopPath(x)).toBe(`${ggwSymbolPath(x)}/top`);
    expect(ggwMoveTopPath(' OMH ')).toBe(`${GGW_PATH}/symbols/OMH/top`);
    expect(ggwMoveTopPath(' omh ')).toBe(`${GGW_PATH}/symbols/omh/top`);
  });
  it('GGW_MOVE_TOP glyph ⬆, title "Move to top"; the aria-label; the served states', () => {
    expect(GGW_MOVE_TOP).toEqual({ glyph: '⬆', title: 'Move to top' });
    expect(ggwMoveTopLabel('OMH')).toBe('Move OMH to top');
    expect([...GGW_MOVE_STATES]).toEqual(['moved', 'absent', 'error']);
  });
  it('parseGgwMoveAnswer: a served answer (state + text only — the served moved_at is not kept); NEGATIVE junk → null; blank text → null', () => {
    expect(parseGgwMoveAnswer({ state: 'moved', symbols: ['A'], symbol: 'A', text: 'w', moved_at: '2026-11-29T15:02:01.123+00:00' }))
      .toEqual({ state: 'moved', text: 'w' });
    for (const j of [null, undefined, 'moved', 3, [], ['moved'], {}, { state: '' }, { state: 5 }]) expect(parseGgwMoveAnswer(j)).toBeNull();
    expect(parseGgwMoveAnswer({ state: 'absent', text: '  ' })).toEqual({ state: 'absent', text: null });
    expect(parseGgwMoveAnswer({ state: 'error', text: 7 })).toEqual({ state: 'error', text: null });
  });
});

describe('Variant B — no ⬆ time kept in the browser (his pick 2026-11-29)', () => {
  it('NEGATIVE: the 11-29 ggw.moved helpers are gone; the lib never touches localStorage', () => {
    for (const k of ['GGW_MOVED_KEY', 'readGgwMoved', 'saveGgwMoved', 'ggwMovedPrune', 'ggwUndatedMoves', 'ggwSlidIn']) {
      expect(k in LIB, k).toBe(false);
    }
    const code = libSrc.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/[^\n]*/g, '$1');
    expect(code).not.toMatch(/localStorage|ggw\.moved|ggw\.pickAt|added_at/);
  });
});
