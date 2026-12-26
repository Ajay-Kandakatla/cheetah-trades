/* Breakout Breadth strip helpers — pure-logic tests incl. negatives. */
import { describe, expect, it } from 'vitest';
import { countLine, ftSplit, readColor } from './breakoutBreadth';

/** An ET wall time in December (EST) as epoch ms. */
const at = (wall: string) => Date.parse(`${wall}:00-05:00`);

describe('readColor', () => {
  it('green when expanding/healthy, red when hostile, amber otherwise', () => {
    expect(readColor('EXPANDING')).toBe('#10b981');
    expect(readColor('HEALTHY')).toBe('#10b981');
    expect(readColor('HOSTILE')).toBe('#ef4444');
    expect(readColor('MIXED')).toBe('#d97706');
    expect(readColor(undefined)).toBe('#d97706');
  });
});

describe('countLine', () => {
  it('labels expansion, contraction and steady honestly', () => {
    expect(countLine(60, 40)).toContain('expanding');
    expect(countLine(36, 121)).toContain('contracting');   // the live 7/09 read
    expect(countLine(40, 42)).toContain('steady');
  });
  it('degrades without data', () => {
    expect(countLine(undefined, 40)).toBe('—');
    expect(countLine(25, 0, '2026-12-23', '2026-12-23', at('2026-12-23T17:15'))).toBe('25 breakouts today');
    expect(countLine(25, 0, '2026-12-24', '2026-12-24', at('2026-12-26T12:00'))).toBe('25 breakouts in the last session');
  });
  it('weekday: "today" only when the counted session is today in ET', () => {
    expect(countLine(1, 19.9, '2026-12-23', '2026-12-23', at('2026-12-23T17:15'))).toBe('1 today vs 20 avg — contracting');
    // 23:30 ET is already the next day in UTC
    expect(countLine(1, 19.9, '2026-12-23', '2026-12-23', at('2026-12-23T23:30'))).toContain('1 today vs');
    // the next morning, before that day's own count
    expect(countLine(1, 19.9, '2026-12-23', '2026-12-23', at('2026-12-24T09:00'))).toBe('1 in the last session vs 20 avg — contracting');
  });
  it('weekend and holiday: the last session, never today', () => {
    for (const day of ['2026-12-25', '2026-12-26', '2026-12-27']) {
      expect(countLine(1, 19.9, '2026-12-24', '2026-12-24', at(`${day}T12:00`))).toBe('1 in the last session vs 20 avg — contracting');
    }
  });
  it('a later session closed with no count, or the calendar is unknown: not called the last session', () => {
    for (const expected of ['2026-12-28', null, undefined]) {
      expect(countLine(1, 19.9, '2026-12-24', expected, at('2026-12-28T18:00'))).toBe('1 in the last counted session vs 20 avg — contracting');
    }
  });
  it('no session served: claims no day', () => {
    expect(countLine(1, 19.9)).toBe('1 vs 20 avg — contracting');
    expect(countLine(25, 0)).toBe('25 breakouts');
  });
});

describe('ftSplit', () => {
  it('fractions sum to ~1', () => {
    const s = ftSplit({ n: 100, followed_through: 55, failed: 40, stalled: 5,
                        failure_rate: 0.4, window_bars: 5 })!;
    expect(s.ft + s.fail + s.stall).toBeCloseTo(1, 6);
    expect(s.fail).toBeCloseTo(0.4, 6);
  });
  it('null when nothing graded yet', () => {
    expect(ftSplit(undefined)).toBeNull();
    expect(ftSplit({ n: 0, followed_through: 0, failed: 0, stalled: 0,
                     failure_rate: null, window_bars: 5 })).toBeNull();
  });
});
