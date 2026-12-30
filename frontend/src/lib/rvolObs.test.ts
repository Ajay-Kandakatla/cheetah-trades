/* lib/rvolObs — reading the served relative-volume block (spec_rvol A3, 2026-12-30). NEGATIVES: junk never throws, a
 * missing value never becomes a zero, a name without a read is unavailable. */
import { describe, expect, it } from 'vitest';
import EX from '../components/__fixtures__/rvol_obs_example.json';
import {
  RVOL_NA, rvolBlock, rvolCellView, rvolCrossed, rvolDelta, rvolFault, rvolRead, rvolTimes,
} from './rvolObs';

const block = () => rvolBlock(JSON.parse(JSON.stringify(EX.block)))!;
const view = (sym: string) => rvolCellView(rvolRead(block(), sym));

describe('rvolBlock / rvolFault', () => {
  it('reads the served words, unchanged', () => {
    const b = block();
    expect(b.columns).toEqual(EX.block.columns);
    expect(b.crossedText).toBe(EX.block.crossed_text);
    expect(b.settleText).toBe(EX.block.settle_text);
    expect(b.intradayText).toBe(EX.block.intraday.text);
    expect(b.lines).toEqual(EX.block.lines);
    expect(b.crossed).toEqual(EX.block.crossed);
  });

  it('NEGATIVE: junk, a missing block, a block not ready → null; nothing throws', () => {
    for (const v of [undefined, null, 0, 'x', [], {}, { status: 'ready' }, { status: 'ready', reads: [] },
      { status: 'warming', reads: {} }, { status: 'error', reads: {}, text: 't' }]) expect(rvolBlock(v)).toBeNull();
    const b = rvolBlock({ status: 'ready', reads: { A: 3, B: null, C: 'x' }, columns: 4, crossed: [null, { section: 'all' },
      { section: 'all', groups: [{ label: 'x', symbols: [] }, { symbols: ['A'] }, 7] }], lines: [1, '', 'ok'], intraday: 'x' })!;
    expect(b.crossed).toEqual([]);
    expect(b.lines).toEqual(['ok']);
    expect(b.intradayText).toBeNull();
    for (const s of ['A', 'B', 'C', 'D', 'constructor', '__proto__']) expect(rvolRead(b, s)).toBeNull();
  });

  it('rvolFault: only an error block, its served text', () => {
    expect(rvolFault({ status: 'error', text: 'Served fault.' })).toBe('Served fault.');
    expect(rvolFault({ status: 'error' })).toBeTruthy();
    for (const v of [undefined, null, 'x', EX.block, {}]) expect(rvolFault(v)).toBeNull();
  });
});

describe('the first cell', () => {
  it('prior → now, the change, the mark, "not final" beside the mark', () => {
    expect(view('AAA')).toMatchObject({ ok: true, prior: '1.10×', now: '2.35×', delta: '+1.25', mark: 'crossed 2×',
      notFinal: 'as of 16:30, not final', half: null });
    expect(view('BBB')).toMatchObject({ mark: 'crossed 2×', notFinal: null });
  });

  it('a missing prior session is unavailable; the current number stays', () => {
    expect(view('DDD')).toMatchObject({ ok: true, prior: RVOL_NA, priorMissing: true, now: '2.40×', delta: null, mark: '2× or more' });
  });

  it('an unreadable row prints its served words', () => {
    expect(view('EEE')).toMatchObject({ ok: false, naText: 'unavailable · bar saved 12-29 10:26', mark: null, notFinal: null });
    const b = rvolBlock({ status: 'ready', reads: EX.unread })!;
    expect(['SHRT', 'NOBR', 'OLDB'].map((s) => rvolCellView(rvolRead(b, s)).naText)).toEqual(
      ['unavailable · 18 of 21 bars', 'unavailable · 0 of 21 bars', 'unavailable · last bar 12-04']);
  });

  it('NEGATIVE: "bar saved" gets a date only from this read\'s own written_at; anything else stays as served', () => {
    const na = (extra: object) => rvolCellView(rvolRead(rvolBlock({ status: 'ready', reads: { A: { ...EX.block.reads.EEE,
      ...extra } } })!, 'A')).naText;
    expect(na({ written_at: '2026-12-28T10:26' })).toBe('unavailable · bar saved 12-28 10:26');
    for (const bad of [undefined, null, '', 7, '10:26', '2026-12-29', '2026-12-29T11:00', 'x2026-12-29T10:26']) {
      expect(na({ written_at: bad })).toBe('unavailable · bar saved 10:26');
    }
    expect(na({ reason: 'stale_bars', text: 'unavailable · last bar 12-04' })).toBe('unavailable · last bar 12-04');
    expect(na({ text: null })).toBe(RVOL_NA);
  });

  it('half day and "not final": beside a mark, else only in the hover', () => {
    const one = (extra: object) => rvolCellView(rvolRead(rvolBlock({ status: 'ready', reads: { A: { ...EX.block.reads.AAA,
      half_text: '12-24 was a half day', ...extra } } })!, 'A'));
    expect(one({}).half).toBe('12-24 was a half day');
    const plain = one({ mark_text: null });
    expect(plain.half).toBeNull();
    expect(plain.notFinal).toBeNull();
    expect(plain.hover).toContain('12-24 was a half day');
    expect(one({ mark_text: null, title: 'T. 12-24 was a half day.' }).hover).toBe('T. 12-24 was a half day.');
  });

  it('NEGATIVE: null, NaN, Infinity, text and a state that is not ok are never a number', () => {
    expect(rvolTimes(null)).toBe(RVOL_NA);
    expect(rvolDelta(null)).toBeNull();
    for (const bad of [null, undefined, NaN, Infinity, '2.4']) {
      const v = rvolCellView(rvolRead(rvolBlock({ status: 'ready', reads: { A: { state: 'ok', rvol: bad } } })!, 'A'));
      expect(v).toMatchObject({ ok: false, prior: RVOL_NA, now: RVOL_NA, naText: RVOL_NA });
    }
    expect(rvolCellView(null)).toMatchObject({ ok: false, naText: RVOL_NA, hover: null });
    const odd = rvolCellView(rvolRead(rvolBlock({ status: 'ready', reads: { A: { ...EX.block.reads.AAA, state: 'unavailable' } } })!, 'A'));
    expect(odd).toMatchObject({ ok: false, mark: null, delta: null });
  });

  it('the change keeps its sign', () => {
    expect([1.25, 0.01, -0.3, 0].map(rvolDelta)).toEqual(['+1.25', '+0.01', '-0.30', '0.00']);
  });
});

describe('rvolCrossed', () => {
  it('one section only, cut to the names shown; empty groups dropped', () => {
    const b = block();
    expect(rvolCrossed(b, 'signal', ['AAA', 'BBB']).map((g) => g.symbols)).toEqual([['AAA']]);
    expect(rvolCrossed(b, 'signal', ['BBB'])).toEqual([]);
    expect(rvolCrossed(b, 'all', ['AAA'])).toEqual([]);
  });
});
