/* 🧾 newsOvernightTrack helpers (2026-12-20, spec §3.5 / fe-track 1). Negative cases marked N. */
import { describe, expect, it } from 'vitest';
import {
  NTR_BLANK, NTR_KINDS, NTR_PATH, NTR_TITLE, ntrBase, ntrBlocks, ntrCount, ntrLines, ntrPct, ntrRate, ntrRows,
  ntrScoredWord, ntrSession, ntrStateWord,
} from './newsOvernightTrack';
import { NO_PATH, noFmtPct } from './newsOvernight';

describe('constants', () => {
  it('path under the overnight route, title, blank, kinds in render order', () => {
    expect(NTR_PATH).toBe(`${NO_PATH}/track`);
    expect(NTR_TITLE).toBe('\u{1F9FE} Track record');
    expect(NTR_BLANK).toBe('\u2014');
    expect([...NTR_KINDS]).toEqual(['live', 'late']);
  });
});

describe('ntrRate', () => {
  it('served percent with its served counts', () => {
    expect(ntrRate(56, 14, 25)).toBe('56% (14/25)');
    expect(ntrRate(61.1, 11, 18)).toBe('61.1% (11/18)');
  });
  it('a REAL 0% with names prints 0%', () => {
    expect(ntrRate(0, 0, 4)).toBe('0% (0/4)');
  });
  it('N: an empty side is a dash, never 0%', () => {
    for (const v of [ntrRate(null, 0, 0), ntrRate(0, 0, 0), ntrRate(NaN, 0, 4), ntrRate(Infinity, 1, 2),
      ntrRate(50, 1, null), ntrRate('50', 1, 2), ntrRate({}, 1, 2), ntrRate(50, 1, 2.5), ntrRate(50, -1, 2),
      ntrRate(50, 3, 2), ntrRate(50, '1', 2), ntrRate(50, 1, -2)]) {
      expect(v).toBe(NTR_BLANK);
      expect(v).not.toContain('0%');
    }
  });
});

describe('ntrPct', () => {
  it('signed through noFmtPct', () => {
    expect(ntrPct(1.44)).toBe(noFmtPct(1.44));
    expect(ntrPct(1.44)).toBe('+1.44%');
    expect(ntrPct(-0.4)).toBe('\u22120.40%');
  });
  it('N: null / NaN / string / object → blank', () => {
    for (const v of [null, undefined, NaN, '1.2', {}, [], true]) expect(ntrPct(v)).toBe(NTR_BLANK);
  });
});

describe('ntrRows / ntrBlocks / ntrLines', () => {
  it('rows: objects only, served order', () => {
    const a = { session: '2026-12-18' };
    const b = { session: '2026-12-21' };
    expect(ntrRows([a, 'x', [1], null, b])).toEqual([a, b]);
  });
  it('N: rows of a non-list → []', () => {
    expect(ntrRows('rows')).toEqual([]);
    expect(ntrRows({ 0: {} })).toEqual([]);
    expect(ntrRows(null)).toEqual([]);
  });
  it('blocks: live then late; a null block dropped', () => {
    const late = { kind: 'late' };
    const live = { kind: 'live' };
    expect(ntrBlocks({ live: null, late })).toEqual([late]);
    expect(ntrBlocks({ late, live })).toEqual([live, late]);
  });
  it('N: blocks of a string / a list / null → []; a non-object block dropped', () => {
    expect(ntrBlocks('cum')).toEqual([]);
    expect(ntrBlocks([{ kind: 'live' }])).toEqual([]);
    expect(ntrBlocks(null)).toEqual([]);
    expect(ntrBlocks({ live: [1], late: 'x' })).toEqual([]);
  });
  it('lines: non-blank strings in served order', () => {
    expect(ntrLines(['a', '', '  ', 3, null, { t: 1 }, 'b'])).toEqual(['a', 'b']);
  });
  it('N: lines of a string → []', () => {
    expect(ntrLines('a line')).toEqual([]);
  });
});

describe('ntrStateWord / ntrScoredWord', () => {
  it('state words', () => {
    expect(ntrStateWord('final')).toBe('');
    expect(ntrStateWord('partial')).toBe('part settled');
    expect(ntrStateWord('pending')).toBe('pending');
    expect(ntrStateWord('open')).toBe('open');
    expect(ntrStateWord('no_bars')).toBe('no bars');
  });
  it('N: unknown state → ""', () => {
    for (const v of ['toString', 'x', null, 3, {}]) expect(ntrStateWord(v)).toBe('');
  });
  it('scored words', () => {
    expect(ntrScoredWord('after_open', 38, 0)).toBe('scored after the open');
    expect(ntrScoredWord('mixed', 10, 6)).toBe('4 of 10 scored after the open');
  });
  it('N: before_open / null / bad counts → ""', () => {
    expect(ntrScoredWord('before_open', 10, 10)).toBe('');
    expect(ntrScoredWord(null, 10, 6)).toBe('');
    expect(ntrScoredWord('mixed', 10, 11)).toBe('');
    expect(ntrScoredWord('mixed', '10', 6)).toBe('');
    expect(ntrScoredWord('mixed', 0, 0)).toBe('');
    expect(ntrScoredWord('mixed', 10, NaN)).toBe('');
  });
});

describe('ntrBase / ntrCount / ntrSession', () => {
  it('base cell', () => {
    expect(ntrBase({ final: 38, up_rate_pct: 63.2, down_rate_pct: 36.8 })).toBe('\u2191 63.2% \u2193 36.8%');
    expect(ntrBase({ final: 2, up_rate_pct: 100, down_rate_pct: 0 })).toBe('\u2191 100% \u2193 0%');
  });
  it('N: no final name → blank, never 0%', () => {
    expect(ntrBase({ final: 0, up_rate_pct: 0, down_rate_pct: 0 })).toBe(NTR_BLANK);
    expect(ntrBase({ up_rate_pct: 50, down_rate_pct: 50 })).toBe(NTR_BLANK);
    expect(ntrBase('base')).toBe(NTR_BLANK);
    expect(ntrBase({ final: 3, up_rate_pct: null, down_rate_pct: {} })).toBe(NTR_BLANK);
  });
  it('counts and sessions', () => {
    expect(ntrCount(5)).toBe(5);
    expect(ntrSession('2026-12-18')).toBe('2026-12-18');
  });
  it('N: bad counts → 0; bad session → ""', () => {
    for (const v of [-1, 1.5, '3', NaN, {}, null]) expect(ntrCount(v)).toBe(0);
    for (const v of ['', '   ', 20261218, {}, null]) expect(ntrSession(v)).toBe('');
  });
});
